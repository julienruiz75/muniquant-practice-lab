import numpy as np
from marche import lots, WARM
from s04_regimes.modele import probabilities

def predict(x, y, previous):
    # Continuous inventory and price forecast. Remove the estimated Thursday /
    # Friday impulse before tracking residual risk, then size by that risk.
    p,impact = probabilities(x,y)
    residual = y-p*impact
    risk = 120.**2
    raw = np.zeros(len(x))
    baseline = 11*x.core.to_numpy()+12*np.clip(x.z.to_numpy(),-2,2)
    for i in range(WARM,len(y)):
        event = p[i]*impact[i] if p[i]>.5 else 0
        mu = baseline[i]+event
        raw[i] = mu/14 * np.clip(120**2/risk,.35,1.3)
        risk = .96*risk+.04*min(residual[i]**2,9*risk)
    return lots(raw)
