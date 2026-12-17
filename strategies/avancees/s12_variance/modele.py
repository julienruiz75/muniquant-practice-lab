"""Risk targeting with a blended range and close estimator."""
import numpy as np
from moteur import switch
def predict(x,y,bank):
    scale=np.clip((120/x.risk)**2,.45,1.35)
    target=(.8*x.ref+.2*x.robust)*scale
    return switch(x,target.to_numpy())
