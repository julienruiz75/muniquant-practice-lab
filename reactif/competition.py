"""Simulateur indépendant muniQuant. Aucun accès réseau. Une étape = 0,5 s."""
from collections import defaultdict, deque
from decimal import Decimal, ROUND_HALF_UP
import math
import numpy as np
from moteur import CAPITAL, LOT, LENGTH

def sharpe(r,axis=-1):
    r=np.asarray(r,float)
    if r.shape[axis]<2 or not np.isfinite(r).all():
        raise ValueError("Série invalide")
    sd=r.std(axis=axis,ddof=1)
    return np.divide(r.mean(axis=axis)*math.sqrt(252*12),sd,
                     out=np.zeros_like(sd),where=sd>1e-14)

def points(sr,trades,low,high):
    if not all(map(math.isfinite,(sr,low,high))) or high<low or trades<0:
        raise ValueError("Bornes ou score invalides")
    sr,low,high=[max(-10,min(10,float(x))) for x in (sr,low,high)]
    raw=50 if high==low else max(1,min(100,1+99*(sr-low)/(high-low)))
    return float(Decimal(str(raw*min(1,trades/8))).quantize(Decimal(".01"),rounding=ROUND_HALF_UP))

def field_bounds(rows):
    # rows = (Sharpe, nombre de trades terminés, éligibilité aux bornes)
    active=[(max(-10,min(10,s)),t) for s,t,eligible in rows if eligible and t>0]
    pool=[s for s,t in active if t>=8] or [s for s,t in active]
    if not pool:
        raise ValueError("Bornes non observables")
    return min(pool),max(pool)

def qualifier(scores):
    """Un élément (points, rendement) par round. Round manqué = (0,0)."""
    if len(scores)!=14:
        raise ValueError("14 rounds requis")
    kept=sorted(scores,reverse=True)[:11]
    return round(sum(s for s,_ in kept),2),sum(r for _,r in kept)

class Exchange:
    """Registre au comptant, coût dans le prix du fill. Aucune relance implicite.
    Le taux est modélisé en fenêtre glissante de 1 seconde. Les rejets comptent.
    """
    def __init__(self,fee=2.5):
        self.rate=fee/10000
        self.cash=CAPITAL
        self.pos=0
        self.owner=defaultdict(int)
        self.opened=None
        self.trades=0
        self.fees=0.
        self.queue=deque()
        self.rejects=[]
        self.fills=[]
        self.last=-1

    def value(self,p):
        return self.cash+self.pos*p*LOT

    def order(self,k,p,q,who="bot",final=False):
        if (not isinstance(q,(int,np.integer)) or not q or not math.isfinite(p)
            or p<=0 or k<self.last):
            raise ValueError("Ordre ou horloge invalide")
        self.last=k
        q=int(q)
        old=self.pos
        new=old+q
        price=p*(1+math.copysign(self.rate,q))
        fee=abs(q)*p*LOT*self.rate
        if not final:
            while self.queue and k-self.queue[0]>=2:
                self.queue.popleft()
            self.queue.append(k)
            reason=None
            if len(self.queue)>5:
                reason="debit"
            elif abs(q)>5:
                reason="clip"
            elif abs(new)>20:
                reason="position"
            elif abs(new)>abs(old) and abs(new)*p*LOT*(1+np.sign(new)*self.rate)>self.value(p)-fee:
                reason="capital"
            if reason:
                self.rejects.append((k,who,q,reason))
                return False
        elif new or who!="liquidation":
            raise ValueError("Clôture forcée uniquement")
        if old and old*new<=0:
            self.trades+=int(k>self.opened)
            self.opened=None
        if new and old*new<=0:
            self.opened=k
        self.pos=new
        self.cash-=q*price*LOT
        self.fees+=fee
        self.owner[who]+=q
        self.fills.append((k,who,q,price,new,fee))
        return True

def evaluate(opening,closing,targets,fee=2.5,lag=0,manual=None,halt=.04):
    """targets[i] vise l'ouverture i, décidée à la clôture i-1. Première barre à plat.
    manual associe à k une liste de quantités signées ou une cible manuelle entière.
    Équité échantillonnée après frais des ordres au même prix de frontière.
    """
    x=np.asarray(opening,float)
    y=np.asarray(closing,float)
    t=np.asarray(targets)
    n=len(x)
    if (n<2 or x.shape!=(n,) or y.shape!=(n,) or t.shape!=(n,) or not np.issubdtype(t.dtype,np.integer)
        or not np.isfinite(x).all() or not np.isfinite(y).all() or min(x.min(),y.min())<=0
        or not np.allclose(x[1:],y[:-1],atol=1e-8,rtol=0) or not isinstance(lag,int) or lag<0 or fee<0):
        raise ValueError("Entrées incompatibles")
    exchange=Exchange(fee)
    values=[CAPITAL]
    net=np.zeros(n,dtype=int)
    bot=np.zeros(n,dtype=int)
    stopped=False
    for i in range(1,n):
        p=float(x[i])
        if manual:
            orders=manual.get(i,())
            if isinstance(orders,int):
                delta=orders-exchange.owner["manuel"]
                sign=1 if delta>=0 else -1
                orders=[sign*min(5,abs(delta)-v) for v in range(0,abs(delta),5)]
            for qty in orders:
                exchange.order(i,p,qty,"manuel")
        stopped |= exchange.value(p)<=CAPITAL*(1-halt)
        want=int(t[i-lag]) if i>lag and not stopped else 0
        delta=want-exchange.owner["bot"]
        if delta:
            exchange.order(i,p,delta)
        net[i]=exchange.pos
        bot[i]=exchange.owner["bot"]
        values.append(exchange.value(p))
        stopped |= values[-1]<=CAPITAL*(1-halt)
    if exchange.pos:
        exchange.order(n,float(y[-1]),-exchange.pos,"liquidation",True)
    eq=np.array(values+[exchange.cash])
    # Contrôle indépendant inventaire x variation du sous-jacent moins frais.
    # Plusieurs fills au même prix partagent la même frontière.
    costs=np.zeros(n+1)
    for k,_,qty,price,_,fee_usd in exchange.fills:
        costs[k]+=fee_usd
    reference=CAPITAL+np.cumsum(net*LOT*(y-x)-costs[1:])
    np.testing.assert_allclose(reference,eq[1:],rtol=0,atol=.00001)
    returns=np.diff(eq)/eq[:-1]
    sr=float(sharpe(returns))
    stats=dict(sr=sr,sr_borne=max(-10,min(10,sr)),net_pct=100*(eq[-1]/CAPITAL-1),
               dd_pct=100*(1-eq/np.maximum.accumulate(eq)).max(),
               trades=exchange.trades,factor=min(1.,exchange.trades/8),fees=exchange.fees,
               fills=len(exchange.fills),rejets=len(exchange.rejects),arret=stopped,
               long_pct=100*(net>0).mean(),short_pct=100*(net<0).mean(),
               mean_abs_lots=np.abs(net).mean(),intraday=int(np.sum((np.diff(net)!=0)&(np.arange(1,n)%12!=0))),
               pts_exemple=points(sr,exchange.trades,-2,3))
    return stats,returns,eq,net,bot,exchange
