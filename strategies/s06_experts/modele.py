import numpy as np
from marche import lots, net_proxy, WARM

def predict(x, y, previous):
    # Exponentially weighted relative performance of five virtual portfolios.
    names = ("s00","s01","s02","s03","s05")
    votes = np.column_stack([previous[k] for k in names])
    pnl = np.column_stack([net_proxy(v,y) for v in votes.T])
    quality = np.zeros(len(names))
    out = np.zeros(len(y))
    for i in range(WARM,len(y)):
        weights = np.exp(quality-quality.max())
        weights = .85*weights/weights.sum()+.15/len(weights)
        out[i] = votes[i]@weights
        obs = np.clip(pnl[i]/(2*x.vol.iat[i]),-2,2)
        quality = quality*.5**(1/55) + .105*(obs-obs.mean())
    return lots(out)
