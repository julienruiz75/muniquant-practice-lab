import os
os.environ.setdefault("LOKY_MAX_CPU_COUNT","1")
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits
from marche import WARM, dynamic_size

def predict(x, y, previous):
    # Shallow nonlinear trees. No random validation split or future preprocessing.
    X = x.to_numpy(dtype=float)
    out = np.zeros(len(y))
    with threadpool_limits(limits=1):
        for i in range(WARM,len(y),20):
            start = max(0,i-500)
            model = HistGradientBoostingRegressor(max_iter=45,max_leaf_nodes=5,
                        learning_rate=.055,l2_regularization=25,min_samples_leaf=15,
                        early_stopping=False,random_state=17)
            weights = .5**(np.arange(i-1,start-1,-1)/180)
            model.fit(X[start:i], np.clip(y[start:i],-350,350),sample_weight=weights)
            out[i:i+20] = model.predict(X[i:i+20])
    return dynamic_size(x,out)
