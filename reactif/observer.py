"""Assistant en lecture seule. Pas d'ordre, pas d'activation, pas de démarrage de round."""
import argparse
import getpass
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from moteur import (ROOT,PRACTICE,Path,Forecast,Book,design,load,following,
                    target,LENGTH,CAPITAL)

def selected(obj,keys):
    return {k:obj[k] for k in keys.split() if k in obj}

def clean_news(items):
    return [selected(n,"timestamp category sentiment strength window tradable_from_bar headline news_id")
            for n in items]

class Observer:
    def __init__(self,state,model,start,mode="reactif",length=LENGTH):
        self.state,self.model,self.start,self.mode=state,model,start,mode
        self.length=length
        self.book=Book()
        self.step=-1
        self.stamp=start
        self.initialized=False
        self.complete=False

    def initialize(self,batch):
        if self.initialized:
            raise ValueError("Initialisation répétée")
        self.state.inputs(self.start,batch)
        self.initialized=True

    def tick(self,msg):
        if not self.initialized:
            raise ValueError("Snapshot initial manquant")
        k=int(msg["step"])
        if k<=self.step:
            return None
        if k!=self.step+1 or k>=self.length:
            raise ValueError("Trou dans le flux ou changement de round")
        stamp=self.stamp
        q=msg.get("qualifier") or {}
        if q.get("bar",stamp)!=stamp:
            raise ValueError("Bougie inattendue")
        nxt=following(stamp)
        if k<self.length-1 and q.get("next_bar",nxt)!=nxt:
            raise ValueError("Horloge incompatible")
        p=float(msg["mid"])
        self.state.close(stamp,p,msg.get("volume"))
        self.step,self.stamp=k,nxt
        b=self.book
        b.halt |= b.mark(p)<=.96*CAPITAL
        previous=b.pos
        headlines=clean_news(msg.get("news") or [])
        row=dict(step=k,bar=stamp,mid=p,volume=msg.get("volume"),news=headlines,
                 recovered=bool(msg.get("recovered")),before=previous)
        if k==self.length-1:
            want,reason=0,"fin"
            self.complete=True
        else:
            features=self.state.inputs(nxt,headlines)
            signal=self.model.predict(features)
            row.update(dict(zip(("day_bp","news_bp","market_bp","vol_ratio",
                                "volume_z","slow_vol_bp","focus_bp"),map(float,signal))))
            row["next_bar"]=nxt
            row["score_bp"]=float(signal[0]/4+signal[1]+signal[2])
            want,reason=target(signal,b.pos,p,b.mark(p),self.mode)
            if row["recovered"]:
                # Pas de remplissage rétrospectif pendant une coupure.
                want,reason=previous,"rattrapage"
            elif b.halt:
                want,reason=0,"pause"
        b.change(p,want)
        row.update(paper_lots=b.pos,paper_equity=b.mark(p),fees=b.fees,completed=b.trades,reason=reason)
        return row

def capture(account):
    data=selected(account,"position equity pnl completed_trades trades")
    data["risk"]=selected(account.get("risk") or {},"room_buy room_sell risk_locked gross_value")
    data["fills"]=[selected(f,"step kind side qty price position bot_id bot_name")
                   for f in account.get("history",[])]
    return data

def log(f,obj):
    f.write(json.dumps(obj,ensure_ascii=False,allow_nan=False)+"\n")
    f.flush()

def sample(c,step):
    row=dict(type="account",after_step=step,utc_epoch=time.time())
    try:
        row.update(capture(c.account()))
    except Exception as exc:
        row["error"]=type(exc).__name__
    try:
        parts=c.request("GET","/bots",retry=False)
        row["manual"]=selected(parts.get("manual") or {},"pnl pnl_pct")
        row["bots"]=[selected(x,"id name position trades pnl pnl_pct online active")
                     for x in parts["bots"]]
    except Exception as exc:
        row["split_error"]=type(exc).__name__
    return row

def stream(c,agent,f,with_account=True):
    with ThreadPoolExecutor(max_workers=1) as pool:
        _stream(c,agent,f,with_account,pool)

def _stream(c,agent,f,with_account,pool):
    """Le client officiel recolle les ticks récupérables. Les relevés du compte
    sont périodiques et leur historique peut se recouper. Jamais d'ordre."""
    last_poll=-1e9
    pending=None
    for msg in c.stream(until_done=True):
        kind=msg["type"]
        if kind=="snapshot":
            if agent.initialized:
                if msg.get("step",-1)>agent.step:
                    raise ValueError("Resynchronisation sans bougies intermédiaires")
                continue
            if msg.get("state")!="ready" or msg.get("step",-1)!=-1:
                raise ValueError("Démarrer l'observation avant le premier tick")
            first=clean_news([n for n in msg.get("news",[]) if n.get("tradable_from_bar")==agent.start])
            agent.initialize(first)
            log(f,dict(type="initial",first_bar=agent.start,news=first,mode=agent.mode))
            print("Observation prête. Aucune transmission d’ordre.",flush=True)
        if kind=="finished":
            break
        if kind!="tick":
            continue
        row=agent.tick(msg)
        if row is None:
            continue
        log(f,row)
        if not row["recovered"]:
            print(f"{row['bar']} | {row['reason']:9} | news {row.get('news_bp',0):+.2f} pb | "
                  f"vol x{row.get('vol_ratio',1):.2f} | volume z {row.get('volume_z',0):+.1f} | "
                  f"papier {row['paper_lots']:+d} lot(s) | {row['paper_equity']:,.0f} USD",flush=True)
            if pending is not None and (pending.done() or agent.complete):
                log(f,pending.result())
                pending=None
            if with_account and pending is None and (time.monotonic()-last_poll>=4 or agent.complete):
                last_poll=time.monotonic()
                pending=pool.submit(sample,c,agent.step)
        if agent.complete:
            break
    if pending is not None:
        log(f,pending.result())
    log(f,dict(type="end",complete=agent.complete,last_step=agent.step))
    if not agent.complete:
        raise ValueError("Flux interrompu. Journal partiel conservé.")

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data",type=Path,required=True,help="Dossier CSV du round en analyse")
    cli.add_argument("--sans-compte",action="store_true",help="Uniquement le marché et le portefeuille papier")
    a=cli.parse_args()
    h,batches=load(a.data)
    X,state=design(h,batches)
    start=following(h.timestamp.iloc[-1])
    agent=Observer(state,Forecast(X,h,len(h)),start)
    sys.path.insert(0,str(PRACTICE))
    from muniquant_client import Client
    folder=ROOT/"prive"
    folder.mkdir(exist_ok=True)
    path=folder/(datetime.now().strftime("%Y%m%d_%H%M%S")+".jsonl")
    key=getpass.getpass("Clé dédiée (masquée) > ").strip()
    if not key:
        raise ValueError("Clé vide")
    with Client("https://qualifier.muniquant.org",key,retries=0,timeout=2) as c:
        m=c.market()
        if (m.get("state")!="ready" or m.get("step")!=-1 or m.get("total_steps")!=agent.length
            or (m.get("qualifier") or {}).get("next_bar")!=start):
            raise ValueError("Marché non prêt ou historique incompatible. Aucun ordre.")
        with path.open("x",encoding="utf-8") as f:
            print("Journal privé",path)
            stream(c,agent,f,not a.sans_compte)

if __name__=="__main__":
    try:
        main()
    except Exception as e:
        print("Observation arrêtée.",str(e) if type(e) is ValueError else type(e).__name__)
        sys.exit(1)
