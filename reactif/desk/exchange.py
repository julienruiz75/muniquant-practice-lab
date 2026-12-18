"""Comparaison de deux émetteurs d'ordres sur le même compte et de leur somme nette."""
import math
import numpy as np
from moteur import CAPITAL,LOT
from competition import Exchange,evaluate,sharpe,points

def separate(x,y,signals,fee=2.5,lag=0,reverse=False):
    """Les livres ont chacun un lot maximum. Liquidation finale sur le solde net."""
    signals=np.asarray(signals)
    n=len(x)
    if signals.shape!=(n,2) or np.any(abs(signals)>1) or not np.issubdtype(signals.dtype,np.integer):
        raise ValueError("Deux budgets de 1 lot requis")
    if len(y)!=n or not np.isfinite(x).all() or not np.isfinite(y).all() or not np.allclose(x[1:],y[:-1],rtol=0,atol=1.e-8):
        raise ValueError("Série discontinue")
    market=Exchange(fee)
    idx=(1,0) if reverse else (0,1)
    eq=np.empty(n+1)
    eq[0]=CAPITAL
    q=np.zeros(n,dtype=int)
    stop=False
    for i in range(1,n):
        p=float(x[i])
        stop|=market.value(p)<=.96*CAPITAL
        for j in idx:
            want=int(signals[i-lag,j]) if i>lag and not stop else 0
            name="AB"[j]
            delta=want-market.owner[name]
            if delta:
                market.order(i,p,delta,name)
        eq[i]=market.value(p)
        stop|=eq[i]<=.96*CAPITAL
        q[i]=market.pos
    if market.pos:
        market.order(n,float(y[-1]),-market.pos,"liquidation",True)
    eq[-1]=market.cash
    fees=np.zeros(n+1)
    for k,*_,usd in market.fills:
        fees[k]+=usd
    np.testing.assert_allclose(CAPITAL+np.cumsum(q*LOT*(y-x)-fees[1:]),eq[1:],rtol=0,atol=1e-5)
    r=np.diff(eq)/eq[:-1]
    sr=float(sharpe(r))
    stats=dict(sr=sr,sr_borne=min(10,max(-10,sr)),net_pct=100*(market.cash/CAPITAL-1),
               dd_pct=100*(1-eq/np.maximum.accumulate(eq)).max(),
               trades=market.trades,factor=min(1.,market.trades/8),fees=market.fees,
               fills=len(market.fills),rejets=len(market.rejects),arret=stop,
               long_pct=100*(q>0).mean(),short_pct=100*(q<0).mean(),
               mean_abs_lots=np.abs(q).mean(),intraday=int(np.sum((np.diff(q)!=0)&(np.arange(1,n)%12!=0))),
               pts_exemple=points(sr,market.trades,-2,3))
    return stats,r,eq,q,market

def compare(x,y,pair,fee,lag,unified):
    separate_run=separate(x,y,pair,fee,lag)
    s,r,eq,q,market=separate_run
    a,_,e,net,_,book=unified
    diff=q!=net
    report=dict(same_hours=int((~diff).sum()),opposite=int((pair[:,0]*pair[:,1]<0).sum()),
                crossing=int((np.prod(np.diff(pair,axis=0),axis=1)<0).sum()),
                delta_sr=a['sr']-s['sr'],saved_fees=s['fees']-a['fees'],saved_fills=s['fills']-a['fills'],
                extra_trades=s['trades']-a['trades'],gain_usd=e[-1]-eq[-1])
    if not diff.any():
        np.testing.assert_allclose(report["saved_fees"],report["gain_usd"],atol=.00001,rtol=0)
        if report["saved_fees"]<-.00001:
            raise AssertionError("Frais de compensation incohérents")
    if fee==2.5 and lag==0:
        report["trades_b_first"]=separate(x,y,pair,fee,lag,True)[0]["trades"]
    return s,r,report

def jitter(x,y,t,mask,fee):
    """Rejeu vectorisé des cibles manquées. Les prix et cibles restent inchangés.
    Retour au moteur ordre par ordre si le risque d'arrêt est atteint."""
    rows,n=mask.shape
    last=np.maximum.accumulate(np.where(mask,0,np.arange(n)),axis=1)
    q=t[last]
    changes=np.diff(q,axis=1,prepend=0,append=0)
    cost=abs(changes[:,1:])*y*LOT*fee[:,None]/10000.
    eq=np.column_stack([np.full(rows,CAPITAL),CAPITAL+np.cumsum(q*(y-x)*LOT-cost,axis=1)])
    risky=(eq[:,1:]<=.96*CAPITAL).any(axis=1)|((eq[:,1:]+cost)<=.96*CAPITAL).any(axis=1)
    # Vérifier les contraintes si le marché sort des limites habituelles.
    if 2*LOT*max(x)*1.01>=.96*CAPITAL:
        risky[:]=True
    for i in np.flatnonzero(risky):
        eq[i]=evaluate(x,y,q[i],float(fee[i]))[2]
    r=np.diff(eq,axis=1)/eq[:,:-1]
    return sharpe(r),100*(eq[:,-1]/CAPITAL-1),100*(1-eq/np.maximum.accumulate(eq,axis=1)).max(axis=1)
