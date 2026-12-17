"""Prevent short-lived inventory surprises from outweighing both price models."""
import numpy as np
from moteur import adjust

def predict(x,y,bank):
    # Fast impulse known at today's open; keep the two slow signals continuous.
    # Limit Wednesday conviction halfway between S00 and its Mon/Thu variant.
    impulse=x.core.to_numpy()*(1-.5*x.Wed.to_numpy())
    price=.5*x.z.clip(-2,2).to_numpy()+.5*x.robust.to_numpy()
    # Volatility scaling with a square root of inverse variance.
    scale=np.clip(120/x.vol.to_numpy(),.6,1.25)
    return adjust((impulse+price)*scale)
