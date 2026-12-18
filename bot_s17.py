"""Practice S01. No arguments = offline playback, --observe = paper, --live = bot key."""
from pathlib import Path
import argparse
import csv
from collections import defaultdict
from datetime import date
import sys
import numpy as np

ROOT=Path(__file__).resolve().parent
DATA=ROOT/"muniquant_qualifier_history"
sys.path.insert(0,str(DATA))
from bot import Engine, Paper, connected
from strategy import START,BARS,INITIAL
from strategies.avancees.s17_garde.flux import DailySignal

def read(name):
    with (DATA/name).open(encoding="utf-8-sig",newline="") as src:
        return list(csv.DictReader(src))

def batches():
    groups=defaultdict(list)
    for n in read("news.csv"):
        if n["window"]!="intraday":
            groups[n["tradable_from_bar"]].append(n)
    return groups

class S17(Engine):
    def __init__(self,closes,start=START,signal=None):
        super().__init__(closes,start)
        if start.weekday()!=2:
            raise ValueError("Début attendu le mercredi.")
        if signal is None:
            rows=read("prices_daily.csv")
            if len(rows)!=1566 or rows[-1]["date"]!="2026-12-15":
                raise ValueError("Historique différent du Practice.")
            news=batches()
            signal=DailySignal(float(rows[0]["open"]))
            for row in rows:
                opening=row["date"]+" 08:00"
                signal.decide(opening,news[opening])
                signal.close(float(row["close"]))
        self.signal=signal
        # First Wednesday is flat and cannot update a Thu/Fri regime.
        signal.decide(self.days[0]+" 08:00",[])

    def tick(self,msg):
        previous=self.last
        fallback=super().tick(msg)
        if self.last==previous or self.last%12!=11:
            return fallback
        self.signal.close(float(msg["mid"]))
        if self.last==BARS-1:
            return None
        opening=self.days[self.last//12+1]+" 08:00"
        missed=msg.get("recovered")
        news=[] if missed else (msg.get("news") or [])
        _,position=self.signal.decide(opening,news)
        return None if missed else position


def playback():
    import pandas as pd
    from research import sharpe
    days=read("prices_daily.csv")
    news=batches()
    hourly=read("prices_hourly.csv")
    signal=DailySignal(float(days[0]["open"]))
    for row in days[:206]:
        stamp=row["date"]+" 08:00"
        signal.decide(stamp,news[stamp])
        signal.close(float(row["close"]))
    stats=[]
    for start in range(206,len(days),170):
        e=S17(signal.closes,date.fromisoformat(days[start]["date"]),signal)
        sim=Paper()
        equity=[INITIAL]
        for k,row in enumerate(hourly[12*start:12*(start+170)]):
            q={"session":1,"bar":row["timestamp"]}
            if k<BARS-1:
                nxt=hourly[12*start+k+1]
                q.update(next_bar=nxt["timestamp"],next_weekday=nxt["weekday"])
            mid=float(row["close"])
            want=e.tick(dict(step=k,mid=mid,qualifier=q,news=news.get(q.get("next_bar"),[])))
            if k==BARS-1:
                want=0
            if want is not None:
                sim.change(mid,e.limit(want,mid,sim.mark(mid)))
            equity.append(sim.mark(mid))
        stats.append(dict(start=days[start]["date"],equity=sim.cash,trades=sim.trades,
                          sr=sharpe(np.diff(equity)/equity[:-1])))
    result=pd.DataFrame(stats)
    expected=ROOT/"strategies/avancees/s17_garde/backtests.csv"
    if expected.exists():
        ref=pd.read_csv(expected).query("scenario=='base'")
        np.testing.assert_allclose(result.sr,ref.sr,atol=1e-7)
        np.testing.assert_array_equal(result.trades,ref.completed)
        np.testing.assert_allclose(result.equity,INITIAL*(1+ref.return_pct/100),rtol=0,atol=.001)
    print("S17 | Rejeu historique intégral | aucun ordre envoyé")
    print(result.round(3).to_string(index=False))

if __name__=="__main__":
    cli=argparse.ArgumentParser()
    mode=cli.add_mutually_exclusive_group()
    mode.add_argument("--observe",action="store_true")
    mode.add_argument("--live",action="store_true")
    args=cli.parse_args()
    if args.observe or args.live:
        print("S17 | Practice uniquement |","ORDRES SIMULÉS AUTORISÉS" if args.live else "OBSERVATION")
        try:
            from tkinter import Tk, simpledialog
            root=Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            key=""
            while not key:
                raw=simpledialog.askstring("S17 - Practice S01",
                    "Clé dédiée de My bots pour cette simulation.",
                    show="*",parent=root)
                if raw is None:
                    raise SystemExit(0)
                candidate=raw.strip()
                if 16<=len(candidate)<=128 and candidate.isascii() and all(
                        ch.isalnum() or ch in "_-" for ch in candidate):
                    key=candidate
            root.destroy()
            print("Vérification de la connexion...",flush=True)
            connected(args.live,S17,key)
        except (KeyboardInterrupt,Exception) as exc:
            if hasattr(exc,"status"):
                print("HTTP",exc.status,getattr(exc,"method",""),getattr(exc,"path",""))
            if type(exc) in (ValueError,RuntimeError) and str(exc).startswith(
                ("Démarrage","Clé dédiée","Bot inactif","Position","Flux","Horloge","Variation")):
                print(str(exc))
            print("Arrêt",type(exc).__name__,"— vérifier connexion, statut et position dans My bots.")
            raise SystemExit(1)
    else:
        playback()
