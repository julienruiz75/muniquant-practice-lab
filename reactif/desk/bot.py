"""V4 • un seul émetteur. Rejeu sans réseau par défaut."""
import argparse
from contextlib import contextmanager
from datetime import datetime
import getpass
import json
import math
import sys
import time
import numpy as np
from pathlib import Path
from .allocation import POLICIES,ELIGIBLE,decide,PAIRS,sleeves
from .experts import fit_live
from .study import hashes,PATH
from donnees import audit
from moteur import CAPITAL,PRACTICE,ROOT,Book,LENGTH,following
from pilote_v3 import Client,SERVER,Runner,Broker,run,log,sample

def verify(meta,results,mode):
    config=json.loads((results/"selection.json").read_text(encoding="utf-8"))
    if meta['hashes']!=config['hashes'] or config["code"]!=hashes():
        raise ValueError("CSV ou code modifiés. Recalculer l’étude V4")
    policy=config["mode"] if mode=="auto" else mode
    if policy not in ELIGIBLE+("cash",):
        raise ValueError("Mode inconnu")
    return policy

class Desk(Runner):
    """Chaque agent possède un portefeuille papier et aucune clé de trading."""
    def __init__(self,model,mode,session):
        super().__init__(model,mode,session,policy=decide)
        self.shadow={name:Book() for name in ELIGIBLE}
        self.timing=[]

    def on_tick(self,msg):
        now=time.perf_counter()
        row=super().on_tick(msg)
        if row is None:
            return
        k=self.k
        p=row["mid"]
        if k<LENGTH-1:
            row["intentions"]=dict(zip(("annonces","prix"),sleeves(row,"duo")))
        decisions={}
        for name,b in self.shadow.items():
            b.halt|=b.mark(p)<=.96*CAPITAL
            if k==LENGTH-1:
                want=0
            elif row["recovered"]:
                want=b.pos
            elif b.halt:
                want=0
            else:
                want=decide(row,b.pos,name,LENGTH-k-1)[0]
            b.change(p,want)
            decisions[name]=[int(want),round(b.mark(p),4),int(b.trades)]
        row["temoins"]=decisions
        row["compute_ms"]=(time.perf_counter()-now)*1000
        self.timing.append(row["compute_ms"])
        return row

def playback(h,batches,mode):
    model=fit_live(h.iloc[:-LENGTH],batches)
    market=Desk(model,mode,"local")
    market.init(dict(step=-1,state="ready",news=batches.get(model.expected,[])))
    out=[]
    for i,r in enumerate(h.tail(LENGTH).itertuples(index=False)):
        nxt=following(r.timestamp)
        out.append(market.on_tick(dict(type="tick",step=i,mid=r.close,volume=r.volume_lots,
            qualifier=dict(bar=r.timestamp,next_bar=nxt,session="local"),news=batches.get(nxt,[]))))
    return out,market

@contextmanager
def local_lock(folder):
    """Verrou local libéré automatiquement à la fin du processus."""
    with (folder/"emetteur.lock").open("a+b") as f:
        if f.tell()==0:
            f.write(b"0")
            f.flush()
        f.seek(0)
        try:
            if sys.platform=="win32":
                import msvcrt
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            raise ValueError("Un pilote V4 local utilise déjà le compte") from None
        yield

def connected(h,batches,meta,mode,send):
    from pilote_v3 import require_client
    require_client()
    from contextlib import nullcontext
    if send and mode=="cash":
        raise ValueError("Sélection à plat. Pas d'ordre autorisé")
    model=fit_live(h,batches)
    folder=ROOT/"prive"
    folder.mkdir(exist_ok=True)
    file=folder/("desk_"+datetime.now().strftime("%Y%m%d_%H%M%S_%f")+".jsonl")
    print("Ordres du jeu autorisés" if send else "Observation sans ordre",mode,model.expected)
    with (local_lock(folder) if send else nullcontext()):
        key=getpass.getpass("Clé dédiée de My bots (masquée) > ").strip()
        if not key:
            raise ValueError("Clé vide")
        with Client(SERVER,key,retries=0,timeout=2) as c:
            m=c.market()
            q=m.get("qualifier") or {}
            if (m.get("state")!="ready" or m.get("step")!=-1 or m.get("total_steps")!=LENGTH or
                m.get("seconds_per_step")!=.5 or q.get("next_bar")!=model.expected or q.get("session") is None):
                raise ValueError("Marché non prêt ou calendrier incompatible")
            agent=Desk(model,mode,q["session"])
            broker=Broker(c,agent.session) if send else None
            print("Marché prêt, attente du premier tick. Journal privé",file,flush=True)
            with file.open("x",encoding="utf-8") as f, Client(SERVER,key,retries=0,timeout=2) as monitor:
                def emit(record):
                    log(f,record)
                emit(dict(type="config",mode=mode,session=agent.session,ordres=send,hashes=meta["hashes"]))
                try:
                    run(c,agent,emit,broker,monitor=monitor)
                finally:
                    emit(dict(sample(monitor,agent.k),type="compte_final"))

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data",type=Path)
    cli.add_argument("--validation",type=Path)
    cli.add_argument("--mode",choices=("auto",)+ELIGIBLE,default="auto")
    group=cli.add_mutually_exclusive_group()
    group.add_argument("--observer",action="store_true")
    group.add_argument("--ordres-simules",action="store_true",help="Transmet au compte partagé de la compétition")
    args=cli.parse_args()
    if args.ordres_simules and (args.data is None or args.validation is None):
        cli.error("Préciser --data et --validation du round pour les ordres du jeu")
    results=args.validation or PATH
    h,b,meta=audit(args.data or PRACTICE)
    mode=verify(meta,results,args.mode)
    if args.ordres_simules or args.observer:
        connected(h,b,meta,mode,args.ordres_simules)
        return
    records,desk=playback(h,b,mode)
    from competition import sharpe
    eq=np.array([CAPITAL]+[r["equity"] for r in records])
    sr=sharpe(np.diff(eq)/eq[:-1])
    print("V4 | mode local | aucune connexion |",mode)
    print(f"Dernière période historique, modèle choisi a posteriori | {eq[-1]:,.2f} USD | "
          f"Sharpe {float(sr):.3f} | {desk.paper.trades} trades")
    print(f"Calcul par tick hors réseau, centile 99 = {np.percentile(desk.timing,99):.2f} ms")

if __name__=="__main__":
    try:
        main()
    except (Exception,KeyboardInterrupt) as exc:
        print("Arrêt",type(exc).__name__,str(exc) if type(exc) is ValueError else "",
              "En mode connecté, vérifier My bots. Quitter ne ferme pas une position.",file=sys.stderr)
        sys.exit(1)
