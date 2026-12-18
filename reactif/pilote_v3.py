"""Client V3 muniQuant. Par défaut, rejeu entièrement local. Jamais de Start."""
import argparse
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
import getpass
import hashlib
import json
import math
from pathlib import Path
import sys
import time
from uuid import uuid4

from moteur import CAPITAL,LOT,Book,ROOT,PRACTICE,LENGTH,following
from donnees import audit
from v3 import learn,decision,VARIANTS
from observer import clean_news,log,selected,capture,sample

sys.path.append(str(PRACTICE))
try:
    from muniquant_client import Client,APIError,Rejected,RateLimited
except ModuleNotFoundError as e:
    if e.name != "muniquant_client":
        raise
    Client = None
    class APIError(Exception):
        pass
    Rejected = RateLimited = APIError

def require_client():
    if Client is None:
        raise ValueError("Placer le client officiel muniquant_client.py dans muniquant_qualifier_history pour la connexion")

SERVER="https://qualifier.muniquant.org"

def checked_mode(meta,path,requested):
    manifest=json.loads((path/"selection.json").read_text(encoding="utf-8"))
    if meta["hashes"]!=manifest["hashes"]:
        raise ValueError("CSV différents de ceux validés")
    for name in ("v3.py","competition.py","validation_v3.py","moteur.py","donnees.py"):
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=manifest["hashes_code"].get(name):
            raise ValueError("Modèle modifié depuis validation")
    mode=manifest["mode"] if requested=="auto" else requested
    if mode=="cash":
        raise ValueError("Aucun candidat retenu. Rester à plat.")
    if mode not in VARIANTS:
        raise ValueError("Variante inconnue")
    return mode

class Broker:
    """Une seule tentative par bougie. Le bot n'agit jamais au nom du manuel."""
    def __init__(self,client,session):
        self.c=client
        self.session=session
        first=client.account()
        bot=first.get("bot") or {}
        self.bot_id=bot.get("id")
        if (self.bot_id is None or not bot.get("active") or bot.get("position")!=0
            or first.get("position")!=0 or first.get("open_orders")):
            raise ValueError("Clé dédiée active, compte et bot à plat requis au départ")
        self.actual=0
        self.stopped=False
        self.frozen=False
        self.last=-1
        self.poll=-100
        self.reject_until=-1
        self.last_account=None
        self.last_detail=None

    def apply(self,msg,target,emit):
        k=msg["step"]
        if self.frozen or k<=self.last or msg.get("recovered"):
            return "suspendu"
        self.last=k
        if not -2<=target<=2 or not isinstance(target,int):
            raise ValueError("Cible hors limites")
        if k<self.reject_until:
            return "temporisation"
        if target==self.actual and k-self.poll<8 and not self.stopped:
            return "inchangé"
        try:
            a=self.c.account()
        except APIError as exc:
            return "lecture impossible "+str(exc.status)
        self.poll=k
        self.last_account=capture(a)
        bot=a.get("bot") or {}
        risk=a.get("risk") or {}
        if bot.get("id")!=self.bot_id or not bot.get("active") or bot.get("position")!=self.actual:
            self.frozen=True
            return "écart bot, vérification nécessaire"
        own=self.actual
        pos=a.get("position")
        equity=a.get("equity")
        if not isinstance(pos,int) or not isinstance(equity,(int,float)) or not math.isfinite(equity):
            return "compte incomplet"
        self.stopped |= equity<=.96*CAPITAL
        if risk.get("risk_locked") or a.get("open_orders"):
            return "compte indisponible"
        p=float(msg["mid"])
        cap=max(0,min(2,int(.20*min(CAPITAL,equity)/(LOT*p*1.00025))))
        # Le manuel garde la priorité. Une autre position nette suspend les
        # nouvelles entrées. Seuls les propres lots du bot peuvent être fermés.
        external=pos-own
        want=0 if external or self.stopped else max(-cap,min(cap,target))
        delta=want-own
        if not delta:
            return "priorité équipe" if external else "inchangé"
        side="buy" if delta>0 else "sell"
        room=risk.get("room_"+side)
        after=pos+delta
        if (not isinstance(room,(int,float)) or not math.isfinite(room) or abs(delta)>room
            or abs(after)>min(20,a.get("position_limit",20))
            or abs(delta)>min(5,a.get("max_clip",5))):
            return "capacité insuffisante"
        if abs(after)>abs(pos):
            gross=abs(after)*LOT*p*1.00025
            available=min(equity,risk.get("gross_limit_value") or equity)
            if gross>available-abs(delta)*LOT*p*.00025:
                return "capital insuffisant"
        try:
            market=self.c.market()
        except APIError:
            return "horloge indisponible"
        clock=market.get("qualifier") or {}
        if (market.get("state")!="running" or market.get("step")!=k or market.get("mid")!=p
            or clock.get("session")!=self.session or not clock.get("bar")
            or clock.get("bar")!=(msg.get("qualifier") or {}).get("bar")):
            return "signal expiré"
        ident=str(uuid4())
        emit(dict(type="intention",step=k,side=side,qty=abs(delta),before=own,team=pos,
                  target=want,request_id=ident,utc=time.time()))
        try:
            receipt=self.c.order(side,abs(delta),request_id=ident)
        except (Rejected,RateLimited) as exc:
            self.reject_until=k+max(2,math.ceil(2*(getattr(exc,"retry_after",None) or 0)))
            emit(dict(type="refus",step=k,status=exc.status,request_id=ident))
            return "refus "+str(exc.status)
        except Exception as exc:
            # Un time-out ne prouve pas l'absence de fill. Ne jamais doubler l'ordre.
            self.frozen=True
            emit(dict(type="incertain",step=k,error=type(exc).__name__,request_id=ident))
            return "issue inconnue, vérifier My bots"
        emit(dict(type="réponse",step=k,request_id=ident,**selected(receipt,"filled resting order_id"),
                  fills=[selected(f,"side qty price step position") for f in receipt.get("fills",[])]))
        try:
            a=self.c.account()
            obs=a.get("bot") or {}
            self.last_account=capture(a)
            if (receipt.get("filled")!=abs(delta) or receipt.get("resting") or
                obs.get("id")!=self.bot_id or obs.get("position")!=want):
                self.frozen=True
        except Exception:
            self.frozen=True
        if self.frozen:
            return "remplissage à vérifier"
        self.actual=want
        return "exécuté"

class Runner:
    """Mêmes indicateurs et même règle que dans validation_v3.py."""
    def __init__(self,model,mode,session,policy=decision):
        self.mode=mode
        self.policy=policy
        self.session=session
        self.model=model
        self.start=model.expected
        self.k=-1
        self.paper=Book()
        self.ready=False

    def init(self,snapshot):
        if self.ready:
            if snapshot.get("step",-1)>self.k:
                raise ValueError("Rattrapage incomplet")
            return
        if snapshot.get("state")!="ready" or snapshot.get("step",-1)!=-1:
            raise ValueError("Connexion trop tardive pour initialiser le round")
        first=clean_news([n for n in snapshot.get("news",[]) if n.get("tradable_from_bar")==self.start])
        self.model.open(self.start,self.model.prev,first)
        self.ready=True
        return first

    def on_tick(self,msg):
        if not self.ready:
            raise ValueError("Snapshot manquant")
        k=int(msg["step"])
        if k<=self.k:
            return
        if k>=LENGTH or k!=self.k+1:
            raise ValueError("Discontinuité non récupérable")
        q=msg.get("qualifier") or {}
        stamp=self.model.current[0]
        if (q.get("bar",stamp)!=stamp or q.get("session",self.session)!=self.session or
            not msg.get("recovered") and not q.get("bar")):
            raise ValueError("Session ou bougie différente")
        p=float(msg["mid"])
        vol=msg.get("volume")
        self.model.close(p,vol)
        b=self.paper
        b.halt |= b.mark(p)<=.96*CAPITAL
        batch=clean_news(msg.get("news") or [])
        row=dict(type="tick",step=k,bar=stamp,mid=p,volume=vol,news=batch,
                 recovered=bool(msg.get("recovered")),before=b.pos)
        if k==LENGTH-1:
            want,reason=0,"fin"
        else:
            nxt=following(stamp)
            if q.get("next_bar",nxt)!=nxt:
                raise ValueError("Bougie suivante incohérente")
            signals=self.model.open(nxt,p,batch)
            row.update(signals)
            want,reason=self.policy(signals,b.pos,self.mode,LENGTH-k-1)
            if msg.get("recovered"):
                want,reason=b.pos,"rattrapage"
            elif b.halt:
                want,reason=0,"arrêt papier"
        b.change(p,want)
        self.k=k
        row.update(target=want,reason=reason,equity=b.mark(p),trades=b.trades,fees=b.fees)
        return row

def run(c,runner,emit,broker=None,quiet=False,monitor=None):
    with ThreadPoolExecutor(max_workers=1) as pool:
        _consume(c,runner,emit,broker,quiet,monitor,pool)

def _consume(c,runner,emit,broker,quiet,monitor,pool):
    pending=None
    last_sample=-math.inf
    for msg in c.stream(until_done=True):
        kind=msg["type"]
        if kind=="snapshot":
            first=runner.init(msg)
            if first is not None:
                emit(dict(type="initial",mode=runner.mode,start=runner.start,news=first))
            continue
        if kind=="finished":
            break
        if kind!="tick":
            continue
        row=runner.on_tick(msg)
        if row is None:
            continue
        k=runner.k
        emit(row)
        if broker and k<LENGTH-1:
            action=broker.apply(msg,row["target"],emit)
            if action!="inchangé" or k%8==0:
                emit(dict(type="suivi",step=k,action=action,account=broker.last_account,
                          lots_confirmes=broker.actual,suspendu=broker.frozen))
        else:
            action="papier" if not broker else "liquidation serveur"
        if pending is not None and pending.done():
            emit(pending.result())
            pending=None
        if (monitor is not None and pending is None and not row["recovered"]
            and k<LENGTH-1 and time.monotonic()-last_sample>=4):
            last_sample=time.monotonic()
            pending=pool.submit(sample,monitor,k)
        if not quiet and (row["target"]!=row["before"] or k%12==11 or
                          action not in ("papier","inchangé","suspendu")):
            print(f"{row['bar']} | cible {row['target']:+d} | {action} | papier {row['equity']:,.0f}",flush=True)
        if k==LENGTH-1:
            break
    if pending is not None:
        emit(pending.result())
    emit(dict(type="fin",complete=runner.k==LENGTH-1,last_step=runner.k))
    if runner.k!=LENGTH-1:
        raise ValueError("Flux interrompu. Vérifier la position sur le site.")

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data",type=Path)
    cli.add_argument("--validation",type=Path)
    cli.add_argument("--mode",choices=("auto",)+VARIANTS,default="auto")
    group=cli.add_mutually_exclusive_group()
    group.add_argument("--observer",action="store_true")
    group.add_argument("--ordres-simules",action="store_true",help="Autorise les ordres du jeu sur le compte commun")
    args=cli.parse_args()
    if args.ordres_simules and (args.data is None or args.validation is None):
        cli.error("Préciser --data et --validation du round pour les ordres du jeu")
    args.data=args.data or PRACTICE
    args.validation=args.validation or ROOT/"resultats/v3"
    h,b,meta=audit(args.data)
    mode=checked_mode(meta,args.validation,args.mode)
    if not (args.observer or args.ordres_simules):
        from competition import evaluate
        from v3 import plan
        _,rows=learn(h,b)
        target=plan(rows[-LENGTH:],mode)
        st=evaluate(h.open.tail(LENGTH),h.close.tail(LENGTH),target)[0]
        print(mode,"| historique descriptif, dernier bloc déjà examiné | aucun ordre")
        print(json.dumps(st,indent=2,ensure_ascii=False))
        return
    require_client()
    model,_=learn(h,b,False)
    print("Ordres du jeu autorisés" if args.ordres_simules else "Observation seule",mode,model.expected)
    key=getpass.getpass("Clé du bot masquée > ").strip()
    if not key:
        raise ValueError("Clé vide")
    directory=ROOT/"prive"
    directory.mkdir(exist_ok=True)
    file=directory/("v3_"+datetime.now().strftime("%Y%m%d_%H%M%S")+".jsonl")
    with Client(SERVER,key,retries=0,timeout=2) as c:
        m=c.market()
        q=m.get("qualifier") or {}
        if (m.get("state")!="ready" or m.get("step")!=-1 or m.get("total_steps")!=LENGTH or
            m.get("seconds_per_step")!=.5 or q.get("next_bar")!=model.expected or q.get("session") is None):
            raise ValueError("Marché non prêt ou calendrier incompatible")
        agent=Runner(model,mode,q["session"])
        broker=Broker(c,agent.session) if args.ordres_simules else None
        with file.open("x",encoding="utf-8") as f, Client(SERVER,key,retries=0,timeout=2) as monitor:
            emit=lambda record: log(f,record)
            emit(dict(type="config",mode=mode,session=agent.session,ordres=bool(broker),hashes=meta["hashes"]))
            try:
                run(c,agent,emit,broker,monitor=monitor)
            finally:
                try:
                    emit(dict(sample(monitor,agent.k),type="compte_final"))
                except Exception:
                    print("Compte final inaccessible. Vérifier My bots.")
if __name__=="__main__":
    try:
        main()
    except (Exception,KeyboardInterrupt) as exc:
        print("Arrêt",type(exc).__name__,str(exc) if type(exc) is ValueError else "",
              "Vérifier My bots. Quitter ne ferme pas une position.",file=sys.stderr)
        sys.exit(1)
