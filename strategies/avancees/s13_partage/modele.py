"""Fixed-share expert tracking, using clipped virtual net returns."""
import numpy as np
from moteur import WARM, adjust

def predict(x,y,bank):
    votes=np.column_stack(list(bank.values()))
    costs=2.5*abs(np.diff(votes,axis=0,prepend=np.zeros((1,votes.shape[1]))))
    w=np.ones(votes.shape[1])/votes.shape[1]
    result=np.zeros(len(x))
    for i in range(WARM,len(y)):
        result[i]=w@votes[i]
        realized=(votes[i]*y[i]-costs[i])/(2*x.risk.iat[i])
        reward=realized.clip(-2,2)-.08*(votes[i]/2)**2
        w=w*np.exp(.16*reward)
        w=.98*w/w.sum()+.02/len(w)
    return adjust(result)
