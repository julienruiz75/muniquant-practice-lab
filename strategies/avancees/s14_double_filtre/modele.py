"""Weight the inventory effect by its observed stability on that weekday."""
import numpy as np
from moteur import WARM, switch

def predict(x,y,bank):
    # Discounted ridge per weekday around a pooled prior. Remove the estimated
    # calendar effect and slow drift before measuring the inventory surprise.
    num=np.zeros(5)
    den=np.zeros(5)
    day=x[["Mon","Tue","Wed","Thu","Fri"]].to_numpy().argmax(axis=1)
    sign=x.inv.to_numpy()-.63
    out=np.zeros(len(y))
    for i,k in enumerate(day):
        beta=(num[k]+14*50)/(den[k]+14)
        event=sign[i]*np.clip(beta,0,85) if x.core.iat[i] else 0
        out[i]=(event+x.slow.iat[i])/12
        residual=np.clip(y[i]-x.regime.iat[i]-x.slow.iat[i],-240,240)
        num*=.5**(1/220)
        den*=.5**(1/220)
        num[k]+=sign[i]*residual
        den[k]+=sign[i]**2
    return switch(x,out)
