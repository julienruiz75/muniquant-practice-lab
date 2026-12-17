"""Long-only risk-adjusted allocation between virtual strategies."""
import numpy as np
from scipy.optimize import minimize
from marche import lots, WARM, net_proxy

def predict(x, y, previous):
    names=("s00","s01","s02","s03","s04","s05")
    votes=np.column_stack([previous[k] for k in names])
    pnl=np.column_stack([net_proxy(v,y) for v in votes.T])/250
    w=np.ones(len(names))/len(names)
    result=np.zeros(len(y))
    for i in range(WARM,len(y)):
        if i>=WARM+80 and (i-WARM)%20==0:
            past=np.clip(pnl[max(WARM,i-170):i],-3,3)
            cov=np.cov(past.T)
            cov=.75*cov+.25*np.diag(cov.diagonal())
            mu=.6*past.mean(axis=0)
            old=w.copy()
            fit=minimize(lambda a: .22*a@cov@a-mu@a+.06*np.sum((a-old)**2),
                         w,method="SLSQP",bounds=[(0,.55)]*len(w),
                         constraints={"type":"eq","fun":lambda a:a.sum()-1})
            if fit.success:
                w=fit.x
        result[i]=votes[i]@w
    return lots(result)
