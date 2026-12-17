"""Three-day receding horizon, linear costs, discrete actions."""
import numpy as np
from moteur import WARM,LENGTH

def policies(x):
    grid=np.arange(-3,3)
    cost=2.5*np.abs(grid[:,None]-grid[None,:])
    out=np.zeros((len(x),6),dtype=int)
    slow=x.slow.to_numpy()
    one_day=(x.news+x.regime).to_numpy()
    risk=12*np.clip((x.risk.to_numpy()/120)**2,.55,2)
    for i in range(WARM,len(x)):
        # Evaluate the finite-horizon objective backward over each feasible lot.
        # The slow price component decays. No unobserved news is assumed.
        value=-2.5*abs(grid)
        for h in (2,1,0):
            mu=slow[i]*(.92**h)+(one_day[i] if h==0 else 0)
            reward=mu*grid-.5*risk[i]*grid**2
            q=reward[None,:]+value[None,:]-cost
            value=q.max(axis=1)
        out[i]=grid[np.argmax(q,axis=1)]
    return out

def path(policy):
    out=np.zeros(len(policy),dtype=int)
    for i in range(1,len(out)):
        out[i]=policy[i,out[i-1]+3]
    return out

def predict(x,y,bank):
    # Continuous virtual expert for S13. Separate simulations start flat.
    return path(policies(x))
