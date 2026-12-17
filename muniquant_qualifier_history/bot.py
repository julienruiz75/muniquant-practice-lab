"""Practice S01. Default = offline. No orders unless --live with a dedicated key."""
import argparse
import csv
from datetime import date, timedelta
from getpass import getpass
import math
from pathlib import Path
from strategy import BARS, INITIAL, LOSS_LIMIT, LOT, START, daily_target, sized

SERVER = "https://qualifier.muniquant.org"
HERE = Path(__file__).resolve().parent


def calendar(start=START):
    days = []
    while len(days) < BARS // 12:
        if start.weekday() < 5:
            days.append(start.isoformat())
        start += timedelta(days=1)
    return days


def check_market(m):
    q = m.get("qualifier") or {}
    if not (m.get("state") == "ready" and m.get("step") == -1 and
            m.get("total_steps") == BARS and m.get("seconds_per_step") == .5
            and q.get("session") == 1 and q.get("next_bar") == f"{START} 08:00"):
        raise ValueError("Démarrage autorisé uniquement avant le live Practice S01.")


class Engine:
    """One new decision per day at the preceding 19:00 candle's close."""
    def __init__(self, closes, start=START):
        self.days = calendar(start)
        self.closes = list(closes[-180:])
        self.last = -1
        self.halted = False
        self.pending_exit = False

    def tick(self, msg):
        k = msg["step"]
        if k <= self.last:
            return None
        if k != self.last + 1 or k >= BARS or not 0 < float(msg["mid"]) < math.inf:
            raise ValueError("Flux discontinu ou prix invalide")
        self.last = k
        if msg.get("recovered"):
            self.pending_exit = True
        if k == BARS-1:
            return None  # server liquidates automatically
        if k % 12 != 11:
            if self.pending_exit and not msg.get("recovered"):
                self.pending_exit = False
                return 0
            return None
        self.closes.append(float(msg["mid"]))
        if msg.get("recovered"):
            return None
        self.pending_exit = False
        q = msg.get("qualifier") or {}
        day = self.days[k//12+1]
        opening = day+" 08:00"
        wd = ("Mon","Tue","Wed","Thu","Fri")[date.fromisoformat(day).weekday()]
        if (q.get("session",1) != 1 or q.get("next_bar") != opening
                or q.get("bar") != self.days[k//12]+" 19:00" or q.get("next_weekday") != wd):
            raise ValueError("Horloge inattendue")
        return daily_target(wd, opening, msg.get("news") or [], self.closes)

    def limit(self, want, mid, equity):
        self.halted |= equity <= INITIAL * (1-LOSS_LIMIT)
        return 0 if self.halted else sized(want,mid,equity)


class Paper:
    def __init__(self):
        self.cash, self.pos = INITIAL, 0
        self.trades = 0

    def mark(self, price):
        return self.cash + self.pos * price * LOT

    def change(self, price, target):
        delta = target - self.pos
        self.cash -= (delta + abs(delta)*.00025)*price*LOT
        if self.pos and target*self.pos <= 0:
            self.trades += 1
        self.pos = target


def offline(verbose=True, offset=0, dataset=None):
    """Replay a block of 2,040 hourly closes through the actual tick handler."""
    import pandas as pd
    import numpy as np
    from research import data, sharpe
    p,d,_,_ = data() if dataset is None else dataset
    if offset:
        p,d=p.iloc[:-offset*12],d.iloc[:-offset]
    hist = d.close.iloc[:-170].tolist()
    engine = Engine(hist,date.fromisoformat(d.date.iloc[-170]))
    sim = Paper()
    news = pd.read_csv(HERE/"news.csv")
    news = news[(news.tradable_from_bar >= engine.days[0]) &
                (news.tradable_from_bar <= engine.days[-1]+" 19:00")]
    groups = {bar:g.to_dict("records") for bar,g in news.groupby("tradable_from_bar")}
    frame = p.tail(BARS).reset_index(drop=True)
    records = []
    equity = [INITIAL]
    for k,row in enumerate(frame.itertuples(index=False)):
        q = {"bar":row.timestamp}
        if k+1 < BARS:
            q.update(next_bar=frame.timestamp[k+1], next_weekday=frame.weekday[k+1])
        mid = row.close
        want = engine.tick(dict(step=k,mid=mid,qualifier=q,news=groups.get(q.get("next_bar"),[])))
        if k == BARS-1:
            want = 0
        if want is not None:
            pos = engine.limit(want,mid,sim.mark(mid))
            if pos != sim.pos:
                records.append([row.bar_end,mid,sim.pos,pos,pos-sim.pos,abs(pos-sim.pos)*mid*LOT*.00025])
                sim.change(mid,pos)
        equity.append(sim.mark(mid))
    if verbose:
        out = HERE.parent/"results"
        out.mkdir(exist_ok=True)
        pd.DataFrame(records,columns=["execution","mid","before","after","delta","fee_usd"]).to_csv(
            out/"orders_replay.csv",index=False)
        print(f"REPLAY LOCAL | {BARS} bougies | {sim.trades} trades | "
              f"Capital {sim.cash:,.2f} USD | Sharpe {sharpe(np.diff(equity)/equity[:-1]):.3f}")
    return np.array(equity),sim.trades


def bot_position(account):
    if not isinstance(account.get("bot"),dict):
        raise ValueError("Clé dédiée My bots obligatoire pour les ordres.")
    if account["bot"].get("active") is False:
        raise ValueError("Bot inactif.")
    return int(account["bot"]["position"])


def execute(client, engine, msg, want):
    acc = client.account()
    old = bot_position(acc)
    if not -3 <= old <= 2:
        raise ValueError("Position du bot inattendue")
    new = engine.limit(want,msg["mid"],acc["equity"])
    if old == new:
        return old
    market = client.market()
    if (market.get("qualifier",{}).get("session") != 1 or market.get("state") != "running"
            or market.get("qualifier",{}).get("bar") != msg.get("qualifier",{}).get("bar")
            or market["step"] != msg["step"] or market["mid"] != msg["mid"]):
        engine.pending_exit = True
        print("Signal expiré, retour à zéro demandé au prochain tick frais.")
        return old
    delta = new-old
    if abs(delta)>min(5,acc["max_clip"]):
        raise ValueError("Variation excessive")
    client.order("buy" if delta>0 else "sell",abs(delta))
    if bot_position(client.account()) != new:
        raise RuntimeError("Position à vérifier dans My bots.")
    return new


def connected(live):
    from muniquant_client import Client
    with (HERE/"prices_daily.csv").open(encoding="utf-8-sig") as src:
        closes = [float(r["close"]) for r in csv.DictReader(src)]
    sim,engine = Paper(),Engine(closes)
    with Client(SERVER,getpass("Clé masquée > ").strip(),timeout=3,retries=0) as c:
        check_market(c.market())
        acc=c.account()
        if live and bot_position(acc)!=0:
            raise ValueError("Position existante. Vérifier My bots.")
        print("PRACTICE S01", "ORDRES ACTIVÉS" if live else "OBSERVATION SEULE")
        for msg in c.stream(until_done=True):
            kind=msg["type"]
            if kind=="snapshot":
                check_market(msg)
                print("Connecté, en attente du premier tick.",flush=True)
            if kind=="finished":
                break
            if kind!="tick":
                continue
            mid_last=msg["mid"]
            want=engine.tick(msg)
            if want is None:
                continue
            if live:
                pos=execute(c,engine,msg,want)
            else:
                mid=msg["mid"]
                pos=engine.limit(want,mid,sim.mark(mid))
                sim.change(mid,pos)
            print(f"Étape {msg['step']} | lots {pos:+d}",flush=True)
        if live:
            print("Fin, lots restants du bot",c.position())
        elif engine.last==BARS-1:
            sim.change(mid_last,0)
            print(f"Capital fictif final {sim.cash:,.2f} USD")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument("--observe",action="store_true",help="Flux réel sans ordre")
    modes.add_argument("--live",action="store_true",help="Ordres Practice S01 avec clé de bot")
    args=parser.parse_args()
    if args.observe or args.live:
        try:
            connected(args.live)
        except (KeyboardInterrupt,Exception) as exc:
            if type(exc) in (ValueError,RuntimeError) and str(exc).startswith(
                ("Démarrage","Clé dédiée","Bot inactif","Position","Flux","Horloge","Variation")):
                print(str(exc))
            print(f"Arrêt ({type(exc).__name__}). Contrôler My bots et les positions. "
                  "L'arrêt du programme ne ferme pas la position.")
            raise SystemExit(1)
    else:
        offline()
