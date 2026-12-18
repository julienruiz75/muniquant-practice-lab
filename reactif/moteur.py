"""Moteur horaire commun au rejeu et au flux. Aucune dépendance réseau."""
from collections import defaultdict, deque
from datetime import datetime, timedelta
from pathlib import Path
import math
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
PRACTICE = ROOT.parent / "muniquant_qualifier_history"
CATS = ("PRODUCTION", "TRADE_POLICY", "SUPPLY_DISRUPTION", "PHYSICAL_DEMAND",
        "INVENTORIES", "GEOPOLITICS", "ENERGY_COSTS", "ANALYST_RESEARCH", "MACRO")
SLOTS = {(c, s): 2*i+j for i,c in enumerate(CATS) for j,s in enumerate(("negative","positive"))}
N = len(SLOTS)
CAPITAL, LOT, FRACTION, MAXLOTS = 1_000_000., 25, .20, 2
LENGTH = 170*12

def following(stamp):
    d = datetime.fromisoformat(stamp)
    d += timedelta(hours=1 if d.hour < 19 else 13)
    while d.weekday() > 4:
        d += timedelta(days=1)
    return d.strftime("%Y-%m-%d %H:00")

def load(folder):
    h = pd.read_csv(folder/"prices_hourly.csv")
    news = pd.read_csv(folder/"news.csv")
    if len(h)%12 or len(h) < 120*12 or not h.timestamp[0].endswith(" 08:00"):
        raise ValueError("Il faut au moins 120 journées complètes de 12 heures")
    if (not np.isfinite(h[["open","close","volume_lots"]]).all().all() or
        min(h.open.min(),h.close.min())<=0 or h.volume_lots.min()<0 or
        not np.allclose(h.open.values[1:],h.close.values[:-1],rtol=0,atol=1e-7) or
        any(following(a)!=b for a,b in zip(h.timestamp,h.timestamp[1:]))):
        raise ValueError("Prix non continus ou calendrier incompatible avec le moteur")
    if news.news_id.duplicated().any() or news.isna().any().any():
        raise ValueError("Identifiants dupliqués ou annonce incomplète")
    batches=defaultdict(list)
    for n in news.to_dict("records"):
        batches[n["tradable_from_bar"]].append(n)
    return h,batches

def events(stamp, batch):
    """1 vecteur par bougie. Pas de nouvelle du futur, même si le lot est mal trié."""
    vals=np.zeros((3,N))
    for n in batch:
        if n.get("tradable_from_bar")!=stamp or not n.get("timestamp") or n["timestamp"]>=stamp:
            continue
        key=(n["category"],n["sentiment"])
        strength=float(n["strength"])
        if key not in SLOTS or not 0<=strength<=1:
            raise ValueError("Annonce non reconnue")
        k=SLOTS[key]
        vals[0,k]+=strength
        if n["window"] in ("pre_open","after_close"):
            vals[1+(n["window"]=="after_close"),k]=1
    return vals

class State:
    def __init__(self):
        self.last=None
        self.closes=deque(maxlen=180)
        self.r=deque(maxlen=60)
        self.volumes=defaultdict(lambda:deque(maxlen=40))
        self.fast=self.slow=40.**2
        self.surprise=0.
        self.pulse=np.zeros(N)
        self.day=None

    def close(self,stamp,mid,volume):
        """Actualise uniquement après clôture effective de la bougie."""
        if not math.isfinite(mid) or mid<=0:
            raise ValueError("Cours invalide")
        ret=0. if self.last is None else 10000*math.log(mid/self.last)
        self.last=mid
        self.r.append(ret)
        for key,alpha in (("fast",.20),("slow",.012)):
            setattr(self,key,(1-alpha)*getattr(self,key)+alpha*ret**2)
        buf=self.volumes[stamp[11:13]]
        self.surprise=0.
        if volume is not None and np.isfinite(float(volume)) and float(volume)>=0:
            value=math.log1p(float(volume))
            if len(buf)>=8:
                self.surprise=float(np.clip((value-np.mean(buf))/max(.25,np.std(buf)),-3,3))
            buf.append(value)
        if stamp.endswith(" 19:00"):
            self.closes.append(mid)

    def inputs(self,stamp,batch):
        k=int(stamp[11:13])-8
        dow=datetime.fromisoformat(stamp).weekday()
        v=events(stamp,batch)
        ratio=math.sqrt(max(1.,self.fast)/max(1.,self.slow))
        sigma=max(5.,math.sqrt(self.slow))
        if k==0:
            # L'absence d'une nouvelle et son existence sont distinctes.
            self.pulse.fill(0)
            a=np.asarray(self.closes)
            z=[]
            for w in [20,60,120,180]:
                p=a[-w:]
                z.append(np.clip((p[-1]-p.mean())/max(p.std(),.01),-3,3) if len(p)>=10 else 0.)
            calendar=np.eye(5)[dow]
            flags=v[1:].reshape(-1)
            self.day=np.concatenate((calendar,flags,np.outer(calendar,flags).ravel(),z))
        if self.day is None:
            raise ValueError("Contexte du jour manquant")
        # La valeur courante et les chocs antérieurs ont des coefficients distincts.
        news_now=v[0] if k else np.zeros(N)
        r=list(self.r)
        move=[sum(r[-w:])/(sigma*math.sqrt(w)) for w in (1,3,6,12,36)]
        other=move+[ratio-1,self.surprise,move[0]*self.surprise,move[0]*(ratio-1)]
        x=np.concatenate((news_now,self.pulse,other,np.eye(12)[k]))
        self.pulse=.60*self.pulse+news_now
        return self.day,x,ratio,self.surprise,sigma

def design(h,batches):
    state=State()
    xs=[]
    for row in h.itertuples(index=False):
        stamp=row.timestamp
        xs.append(state.inputs(stamp,batches.get(stamp,[])))
        state.close(stamp,row.close,row.volume_lots)
    return tuple(np.asarray(z) for z in zip(*xs)),state

def ridge(X,y,penalty,half_life):
    """Régression régularisée, pondération exponentielle et centrage sur le passé."""
    w=np.exp2(np.arange(1-len(X),1)/half_life)
    mu=np.average(X,axis=0,weights=w)
    # Plancher pour ne pas amplifier les thèmes rares.
    scale=np.maximum(.35,np.sqrt(np.average((X-mu)**2,axis=0,weights=w)))
    A=(X-mu)/scale
    B=A.T*w
    coef=np.linalg.solve(B@A+np.eye(A.shape[1])*penalty,B@y)/scale
    return mu,coef

class Forecast:
    def __init__(self,features,h,stop):
        if stop%12 or stop<100*12 or stop>len(h):
            raise ValueError("Entraînement incomplet")
        daily,hourly=features[:2]
        p=h.close.to_numpy()[:stop]
        op=h.open.to_numpy()[:stop]
        # Dernière cible horaire observée à stop-1. Aucun rendement du test.
        d=10000*np.log(p[11::12]/op[::12])
        self.daily=ridge(daily[:stop:12],np.clip(d,-450,450),500,400)
        # Pour chaque jour de semaine, ne conserver qu'un effet stable dans
        # les deux moitiés de l'entraînement. Aucun seuil de significativité
        # revendiqué après examen de plusieurs catégories.
        self.effects=[]
        train=daily[:stop:12]
        for dow in range(5):
            mask=train[:,dow]==1
            flags=train[mask,5:5+2*N]
            ret=np.clip(d[mask],-400,400)
            best=2.5
            effect=None
            for idx,f in enumerate(flags.T):
                yes=ret[f==1]
                no=ret[f==0]
                if min(len(yes),len(no))<20:
                    continue
                diff=yes.mean()-no.mean()
                error=math.sqrt(yes.var(ddof=1)/len(yes)+no.var(ddof=1)/len(no))
                score=abs(diff)/max(1.,error)
                if score<=best:
                    continue
                half=len(ret)//2
                stable=True
                for a,b in [(0,half),(half,len(ret))]:
                    pos,neg=ret[a:b][f[a:b]==1],ret[a:b][f[a:b]==0]
                    if min(len(pos),len(neg))<6 or (pos.mean()-neg.mean())*diff<=0:
                        stable=False
                if stable:
                    best=score
                    effect=(idx+5,f.mean(),diff*min(.85,1-2/score**2))
            self.effects.append(effect)
        y=10000*np.log(p[2:]/op[:-2])
        self.hourly=ridge(hourly[:stop-2],np.clip(y,-220,220),8500,4800)

    def predict(self,features):
        d,h,ratio,volume,sigma=features
        md,bd=self.daily
        mh,bh=self.hourly
        day=(d-md)@bd
        a=h-mh
        news=a[...,:2*N]@bh[:2*N]
        price=a[...,2*N:]@bh[2*N:]
        focus=day*.45
        for dow,e in enumerate(self.effects):
            if e is not None:
                idx,base,diff=e
                focus=focus+d[...,dow]*(d[...,idx]-base)*diff*.70
        # Retour à la moyenne sur les distances aux moyennes de clôture.
        focus=focus-9*np.mean(d[...,-3:],axis=-1)
        return day,news,price,ratio,volume,sigma,focus

def target(signal,old,mid,equity,mode="reactif"):
    """Cible fictive, coût aller-retour 5 pb. Pas d'ordre ni d'accès compte."""
    day,news,price,ratio,volume,sigma,focus=signal
    if mode in ("selectif","socle"):
        day=focus
        if mode=="socle":
            news=price=0.
            ratio=1.
        else:
            # Atténuer les petites fluctuations, conserver les chocs.
            price=.30*price if abs(price)<4 else price
            ratio=max(1.,ratio-.18)
    elif mode=="jour":
        news=price=0.
        ratio=1.
    elif mode=="sans_news_intra":
        news=0.
    elif mode=="sans_risque_intra":
        ratio=1.
    elif mode!="reactif":
        raise ValueError(mode)
    # Le rendement du jour est réparti sur quatre tranches de trois heures.
    edge=day/4+news+price
    limit=min(MAXLOTS,int(FRACTION*max(0,equity)/(mid*LOT*1.00025)))
    if equity<=.96*CAPITAL or ratio>=2.1:
        return 0,"pause"
    if ratio>1.35:
        limit=min(1,limit)
    entry=5*max(1.,ratio)
    if abs(edge)>entry:
        lots=2 if abs(edge)>1.65*entry else 1
        return int(math.copysign(min(limit,lots),edge)),"signal"
    if old*edge>0 and abs(edge)>1.:
        return int(math.copysign(min(abs(old),limit),old)),"maintien"
    return 0,"neutre"

class Book:
    def __init__(self,fee=2.5):
        self.pos=0
        self.fee=fee
        self.cash=CAPITAL
        self.fees=0.
        self.trades=0
        self.halt=False

    def mark(self,mid):
        return self.cash+self.pos*mid*LOT

    def change(self,mid,want):
        delta=want-self.pos
        if abs(delta)>5:
            raise ValueError("Plus de cinq lots")
        if self.pos and want*self.pos<=0:
            self.trades+=1
        cost=abs(delta)*mid*LOT*self.fee/10000
        self.cash-=delta*mid*LOT+cost
        self.fees+=cost
        self.pos=want
        self.halt |= self.mark(mid)<=.96*CAPITAL
