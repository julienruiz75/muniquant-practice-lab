"""Candidats de recherche. Les colonnes de cibles sont indexées par barre détenue."""
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from moteur import Forecast,ridge,target,LENGTH,LOT,CAPITAL
from recherche import practice_targets

def adaptive(events,day,returns):
    """Experts par jour de semaine. Régression univariée pondérée, oubli des
    log-vraisemblances et expert nul. La prévision précède toujours la mise à jour."""
    n,m=events.shape
    # Une régression par thème, signe, fenêtre et représentation.
    a,b,c,e=[np.zeros((5,m)) for _ in range(4)]
    weight=np.zeros(5)
    scores=np.zeros((5,m+2))
    variance=np.full(5,140.**2)
    pred=np.zeros(n)
    risk=np.zeros(n)
    concentration=np.zeros(n)
    for i,x in enumerate(events):
        j=day[i,:5].argmax()
        mu=a[j]/max(1.,weight[j])
        cov=e[j]-mu*c[j]
        slope=cov/(np.maximum(0,b[j]-a[j]*mu)+6.)
        reversion=-13*day[i,-6:-3].mean()
        views=np.r_[0.,reversion,np.clip((x-mu)*slope,-140,140)]
        logp=.975*scores[j]
        probs=np.exp(logp-logp.max())
        # 25 % de masse a priori chacun pour abstention et retour à la moyenne.
        probs[:2]*=m/2
        probs/=probs.sum()
        pred[i]=views@probs
        risk[i]=variance[j]**.5
        concentration[i]=probs.max()
        # Le prix de clôture i n'entre que dans l'état destiné aux jours futurs.
        y=np.clip(returns[i],-450.,450.)
        scores[j]=logp+(y*views-.5*views**2)/max(80**2,variance[j])
        variance[j]=.94*variance[j]+.06*y*y
        weight[j]=.985*weight[j]+1
        for mat,add in ((a,x),(b,x*x),(c,y),(e,x*y)):
            mat[j]=.985*mat[j]+add
    return pred,risk,concentration

def hourly(X,h,start,stop):
    # Horizon de trois barres entièrement passé avant la première décision.
    y=np.log(h.close.to_numpy()[2:start]/h.open.to_numpy()[:start-2])*1e4
    mu,beta=ridge(X[:start-2],np.clip(y,-220,220),7000,4200)
    return (X[start:stop]-mu)@beta

def policy(forecast,risk,ratio,pulse,prices,*,intraday=True,manage=True):
    """Approximation discrète à horizon glissant. Gain espéré moins pénalité
    quadratique de risque et coût linéaire de variation. Une décision par tick."""
    out=np.zeros(len(prices),int)
    grid=np.arange(-2,3)
    for k in range(1,len(out)):
        hour=k%12
        if not intraday and hour:
            out[k]=out[k-1]
            continue
        remaining=12-hour if intraday else 12
        frac=remaining/12
        alpha=forecast[k//12]*frac
        if intraday:
            alpha+=pulse[k]*min(remaining/3,1)
        vol=risk[k//12]**2/(140.**2) if manage else 1.
        if manage and intraday:
            vol*=np.clip(ratio[k]**2,.65,2.4)
        limit=min(2,int(.20*CAPITAL/(LOT*prices[k]*1.00025)))
        prev=out[k-1]
        # Le coût de transfert est majoré pour limiter les allers-retours.
        score=grid*alpha-6*max(.35,vol)*frac*grid**2-4*np.abs(grid-prev)
        if k==len(out)-1:
            score-=2.5*np.abs(grid)
        score[np.abs(grid)>limit]=-np.inf
        out[k]=grid[score.argmax()]
    return out

def prepare(h,batches,features,inputs,practice):
    events,day,_,_=inputs
    dr=1e4*np.log(h.close.to_numpy()[11::12]/h.open.to_numpy()[::12])
    dma,risk,weight=adaptive(events,day,dr)
    base=np.array(practice_targets(h,batches)) if practice else None
    return dr,dma,risk,weight,base

def candidates(h,features,inputs,prior,start):
    stop=start+LENGTH
    dr,dma,risk,weight,base=prior
    _,day,hour,full=inputs
    a,z=start//12,stop//12
    prices=h.open.to_numpy()[start:stop]
    sub=tuple(x[start:stop] for x in features)
    pred=Forecast(features,h,start).predict(sub)
    targets={"cash":np.zeros(LENGTH,int),"long1":np.ones(LENGTH,int)}
    targets["long1"][0]=0
    for name in ("jour","reactif"):
        seq=[0]
        for k,r in enumerate(zip(*pred)):
            if not k:
                continue
            if name=="jour" and k%12:
                seq.append(seq[-1])
            else:
                seq.append(target(r,seq[-1],prices[k],CAPITAL,name)[0])
        targets[name]=np.array(seq)
    tree=ExtraTreesRegressor(n_estimators=160,max_features=.65,min_samples_leaf=15,
                             max_depth=7,n_jobs=1,random_state=20261218)
    tree.fit(day[:a],np.clip(dr[:a],-400,400),sample_weight=np.exp2(np.arange(1-a,1)/460))
    forest=tree.predict(day[a:z])
    pulse=hourly(hour,h,start,stop)
    extra=hourly(full,h,start,stop)
    ratio=features[2][start:stop]
    mix=.6*dma[a:z]+.4*forest
    for name,signal,alpha,intra,managed in [
            ("dma_fixe",dma[a:z],pulse,False,False),
            ("dma_vol",dma[a:z],pulse,False,True),
            ("arbres",forest,pulse,False,True),
            ("mix_jour",mix,pulse,False,True),
            ("mix_intra",mix,pulse,True,True),
            ("mix_ohlc",mix,extra,True,True)]:
        targets[name]=policy(signal,risk[a:z],ratio,alpha,prices,intraday=intra,manage=managed)
    if base is not None:
        original=base[start:stop].copy()
        original[:12]=0
        targets["s17"]=original
        targets["s17_vol"]=np.clip(np.rint(original*np.repeat(np.clip((130/risk[a:z])**2,.4,1.3),12)),-3,2).astype(int)
        # Composante spécifique Practice plus experts adaptatifs et prévision 3h.
        joint=original[::12]*15.+.45*mix
        targets["s17_adapt"]=policy(joint,risk[a:z],ratio,pulse,prices)
    info=dict(dma_bp=np.repeat(dma[a:z],12),sigma_bp=np.repeat(risk[a:z],12),
              poids_max=np.repeat(weight[a:z],12),arbres_bp=np.repeat(forest,12),
              pulse_bp=pulse,ohlc_bp=extra,ratio_vol=ratio)
    return targets,info
