"""Un seul pilote par compte. Les autres portefeuilles n'ont aucune clé."""
from contextlib import nullcontext
from datetime import datetime
import getpass
import time
import numpy as np
from moteur import CAPITAL, LENGTH, ROOT, Book, following
from competition import sharpe
from pilote_v3 import Client, SERVER, Broker, Runner, run, log, sample
from desk.bot import local_lock
from .plans import PLANS, order_policy, sleeves, target
from .signals import learn


class Pilot(Runner):
    def __init__(self, model, mode, session):
        super().__init__(model,mode,session,policy=order_policy)
        self.books = {key:Book() for key in PLANS}
        self.timing = []

    def on_tick(self,msg):
        start = time.perf_counter()
        row = super().on_tick(msg)
        if row is None:
            return
        remaining = LENGTH-self.k-1
        p = row["mid"]
        spec = PLANS.get(self.mode)
        if remaining and spec and spec.kind=="team":
            row["voix"] = dict(zip(spec.fields,sleeves(row,spec)))
        # Sauvegarder toutes les cibles, mais uniquement les bilans journaliers complets.
        targets = {}
        for key,b in self.books.items():
            b.halt |= b.mark(p) <= .96*CAPITAL
            if remaining == 0:
                want = 0
            elif row["recovered"]:
                want = b.pos
            elif b.halt:
                want = 0
            else:
                want = int(target(row,b.pos,PLANS[key],remaining))
            b.change(p,want)
            targets[key] = want
        row["temoins"] = targets
        if self.k%12 == 11:
            row["bilans"] = {key:[round(b.mark(p),4),int(b.trades)] for key,b in self.books.items()}
        self.timing.append(1000*(time.perf_counter()-start))
        return row


def messages(h,b,agent):
    yield dict(type="snapshot",state="ready",step=-1,news=b.get(agent.start,[]))
    for k,r in enumerate(h.tail(LENGTH).itertuples(index=False)):
        nxt = following(r.timestamp)
        yield dict(type="tick",step=k,mid=r.close,volume=r.volume_lots,news=b.get(nxt,[]),
                   qualifier=dict(bar=r.timestamp,next_bar=nxt,session=agent.session))


def replay(h,b,mode):
    model,_ = learn(h.iloc[:-LENGTH],b,False)
    agent = Pilot(model,mode,"local")
    stream = messages(h,b,agent)
    agent.init(next(stream))
    eq = np.array([CAPITAL]+[agent.on_tick(t)["equity"] for t in stream])
    print("V5 • rejeu historique après sélection • aucune connexion",mode)
    print(f"Capital {eq[-1]:,.2f} USD | Sharpe {float(sharpe(np.diff(eq)/eq[:-1])):.3f} | "
          f"{agent.paper.trades} trades | {len(agent.books)} témoins | p99 hors réseau "
          f"{np.percentile(agent.timing,99):.2f} ms")
    return agent,eq


def connected(h,b,mode,send,meta):
    if Client is None:
        raise ValueError("Le mode connecté exige le client officiel muniquant_client.py")
    if send and mode=="cash":
        raise ValueError("Aucune stratégie retenue. Rester à plat.")
    model,_ = learn(h,b,False)
    folder = ROOT/"prive"
    folder.mkdir(exist_ok=True)
    file = folder/("v5_"+datetime.now().strftime("%Y%m%d_%H%M%S_%f")+".jsonl")
    print("Ordres du jeu autorisés" if send else "Observation sans ordre",mode,model.expected)
    with (local_lock(folder) if send else nullcontext()):
        key = getpass.getpass("Clé dédiée de My bots (masquée) > ").strip()
        if not key:
            raise ValueError("Clé vide")
        with Client(SERVER,key,retries=0,timeout=2) as c:
            m = c.market()
            q = m.get("qualifier") or {}
            if (m.get("state")!="ready" or m.get("step")!=-1 or m.get("total_steps")!=LENGTH
                or m.get("seconds_per_step")!=.5 or q.get("next_bar")!=model.expected
                or q.get("session") is None):
                raise ValueError("Calendrier ou état du marché incompatible")
            agent = Pilot(model,mode,q["session"])
            broker = Broker(c,agent.session) if send else None
            with file.open("x",encoding="utf-8") as f, Client(SERVER,key,retries=0,timeout=2) as monitor:
                def emit(record):
                    log(f,record)
                emit(dict(type="config",mode=mode,session=agent.session,ordres=send,hashes=meta["hashes"]))
                try:
                    run(c,agent,emit,broker,monitor=monitor)
                finally:
                    emit(dict(sample(monitor,agent.k),type="compte_final"))
