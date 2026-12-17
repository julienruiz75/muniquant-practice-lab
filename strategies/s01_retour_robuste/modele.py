import numpy as np
import pandas as pd
from marche import dynamic_size

def predict(x, y, previous):
    # A robust centre and scale limit the effect of spikes.
    price = np.log1p(x.ret1/10000).cumsum()
    factors = []
    for k in (40, 80, 160):
        centre = price.rolling(k).median()
        iqr = price.rolling(k).quantile(.75)-price.rolling(k).quantile(.25)
        factors.append(((centre-price)/iqr.replace(0,np.nan)*1.349).clip(-3,3))
    deviation = pd.concat(factors,axis=1).median(axis=1).fillna(0)
    return dynamic_size(x, 26*np.tanh(deviation))
