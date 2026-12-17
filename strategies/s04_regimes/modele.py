"""Two-state forward filter, no smoothing with future observations."""
import numpy as np
from marche import WARM, inventory, lots

def probabilities(x,y):
    # Freeze event templates at the end of the initialization period.
    # Days without the event get a zero shift under both hypotheses.
    event = (x.thu+2*x.fri).to_numpy()
    prior = event[:WARM]
    means = {k:np.clip(y[:WARM][prior==k].mean(),-300,300)
             for k in (-2,-1,1,2) if (prior==k).any()}
    impulse = np.array([means.get(k,0.) for k in event])
    p = .5
    probs = np.zeros(len(x))
    for i in range(WARM,len(x)):
        p = .995*p + .002*(1-p)
        probs[i] = p
        if impulse[i]:
            sigma = max(100., x.vol.iat[i])
            # Compare log likelihoods of active and inactive emissions.
            log_lr = (2*y[i]*impulse[i]-impulse[i]**2)/(2*sigma**2)
            odds = p/(1-p)*np.exp(np.clip(log_lr,-5,5))
            p = odds/(1+odds)
    return probs,impulse

def predict(x, y, previous):
    p,impact = probabilities(x,y)
    base = inventory(x)
    weight = np.where(impact!=0,np.clip((p-.20)/.65,0,1),0)
    return lots((1-weight)*base + weight*lots(impact/55))
