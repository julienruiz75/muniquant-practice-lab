"""Close-only volatility target. No high, low, intraday data or old calendar effect."""
import numpy as np
from moteur import adjust

def predict(x,y,bank):
    scale=np.clip((120/x.vol)**2,.45,1.35)
    return adjust((.8*x.ref+.2*x.robust)*scale)
