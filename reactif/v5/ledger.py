"""Calcul groupé des ordres nets et simulation des émetteurs concurrents."""
import numpy as np
from moteur import CAPITAL, LOT
from competition import Exchange, evaluate, sharpe


def matrix(x,y,targets,fee=2.5,lag=0,skip=None):
    """Les coûts à la frontière i sont imputés au rendement i-1, liquidation incluse."""
    t = np.asarray(targets)
    if (t.ndim != 2 or t.shape[1]!=len(x) or not np.issubdtype(t.dtype,np.integer)
        or np.any(t[:,0]) or np.max(abs(t))>2 or lag < 0 or lag>=len(x)
        or not np.isfinite(x).all() or not np.isfinite(y).all() or min(x.min(),y.min())<=0
        or not np.allclose(x[1:],y[:-1],rtol=0,atol=1e-8)):
        raise ValueError("Grille ou prix incompatibles")
    q = np.zeros_like(t)
    q[:,lag:] = t[:,:len(x)-lag]
    if skip is not None:
        idx = np.maximum.accumulate(np.where(skip,0,np.arange(len(x))))
        q = q[:,idx]
    change = np.diff(q,axis=1,append=0)
    cost = abs(change)*y*LOT*fee/1e4
    equity = CAPITAL + np.cumsum(q*(y-x)*LOT-cost,axis=1)
    before = np.column_stack([np.full(len(q),CAPITAL),equity[:,:-1]])
    halt = ((equity<=.96*CAPITAL)|(equity+cost<=.96*CAPITAL)).any(axis=1)
    replay = halt | (np.max(x)*LOT*2*1.01>=.96*CAPITAL)
    ret = (equity-before)/before
    peak = np.maximum.accumulate(np.maximum(CAPITAL,equity),axis=1)
    sums = dict(sr=sharpe(ret),net_pct=100*(equity[:,-1]/CAPITAL-1),
                dd_pct=100*(1-equity/peak).max(axis=1),fees=cost.sum(axis=1),
                fills=(change!=0).sum(axis=1),trades=((q!=0)&(q*(q+change)<=0)).sum(axis=1),
                long_pct=100*(q>0).mean(axis=1),short_pct=100*(q<0).mean(axis=1),
                arret=halt,rejets=np.zeros(len(q),dtype=int))
    # Aucune approximation du registre près de la limite ou en cas d'arrêt.
    for i in np.flatnonzero(replay):
        stats,ret[i],_,q[i],_,_ = evaluate(x,y,q[i].copy(),fee)
        for k in sums:
            sums[k][i] = stats[k]
    return sums,ret,q


def independent(x,y,arms,reverse=False,stagger=False,fee=2.5):
    """Une seule caisse, 2 ou 3 émetteurs. Contrôle du débit au niveau de l'équipe."""
    n,m = arms.shape
    if m not in (2,3) or abs(arms).max()>1 or arms[0].any():
        raise ValueError("Taille des avis invalide")
    order = tuple(reversed(range(m))) if reverse else tuple(range(m))
    market = Exchange(fee)
    net = np.zeros(n,dtype=int)
    stop = False
    desired = arms.copy()
    if stagger:
        for j in range(1,m):
            desired[:j,j] = 0
            desired[j:,j] = arms[:-j,j]
    for k in range(1,n):
        px = float(x[k])
        stop |= market.value(px) <= .96*CAPITAL
        for j in order:
            want = 0 if stop else int(desired[k,j])
            delta = want-market.owner[j]
            if delta:
                market.order(k,px,delta,j)
        net[k] = market.pos
        stop |= market.value(px) <= .96*CAPITAL
    if market.pos:
        market.order(n,float(y[-1]),-market.pos,"liquidation",True)
    costs = np.zeros(n)
    for k,*_,usd in market.fills:
        costs[k-1] += usd
    equity = np.r_[CAPITAL,CAPITAL+np.cumsum(net*(y-x)*LOT-costs)]
    if not np.isclose(equity[-1], market.cash, rtol=0,atol=1e-5):
        raise AssertionError("Écart de caisse")
    ret = np.diff(equity)/equity[:-1]
    return dict(sr=float(sharpe(ret)),net_pct=100*(market.cash/CAPITAL-1),
                dd_pct=100*(1-equity/np.maximum.accumulate(equity)).max(),arret=stop,
                fees=market.fees,fills=len(market.fills),trades=market.trades,
                rejets=len(market.rejects),peak_lots=int(np.max(abs(net))),
                above_two=int(np.sum(abs(net)>2))),net
