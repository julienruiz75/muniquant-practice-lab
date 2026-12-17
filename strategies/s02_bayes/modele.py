import numpy as np
from marche import DAYS, dynamic_size

def predict(x, y, previous):
    # Exponentially weighted Gaussian means. A day-specific cell borrows
    # a shared prior from days with the same inventory indicator.
    w = np.zeros(2)
    s = np.zeros(2)
    dw = np.zeros((5,2))
    ds = np.zeros((5,2))
    pred = np.zeros(len(x))
    days = x[list(DAYS)].to_numpy().argmax(axis=1)
    decay = .5**(1/240)
    for i,(day,flag) in enumerate(zip(days,x.inv)):
        parent = s[flag]/(w[flag]+45)
        pred[i] = (ds[day,flag]+35*parent)/(dw[day,flag]+35)
        for v in (w,s,dw,ds):
            v *= decay
        obs = np.clip(y[i],-300,300)
        w[flag] += 1
        dw[day,flag] += 1
        s[flag] += obs
        ds[day,flag] += obs
    return dynamic_size(x,pred)
