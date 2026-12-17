"""Mean reversion estimated on rolling log prices, with a stabilising prior."""
import numpy as np
from moteur import switch

def predict(x,y,bank):
    z=x.log
    estimates=[]
    for n in (60,120,180):
        # AR(1) fit on the previous n changes, shrink speed towards 0.02/day.
        past=z.shift()
        var=past.rolling(n).var()
        cov=past.rolling(n).cov(z.diff())
        k=(.65*(-cov/var)+.35*.02).clip(0,.08)
        mu=10000*k*(z.rolling(n).mean()-z)
        estimates.append(mu.fillna(0))
    forecast=np.median(estimates,axis=0).clip(-32,32)
    return switch(x,(forecast+x.news.to_numpy())/12)
