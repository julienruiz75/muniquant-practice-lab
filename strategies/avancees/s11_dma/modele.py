"""Dynamic averaging by discounted predictive likelihood, Student residuals."""
import numpy as np
from moteur import WARM, adjust

def predict(x,y,bank):
    # Fixed forecasts in bp, including specialists that ignore one weekday.
    news=x.news.to_numpy()
    slow=x.slow.to_numpy()
    mu=np.column_stack([news+slow,news,slow,news*(1-x.Wed)+slow,
                        news*(1-x.Mon)+slow,news*(1-x.Thu)+slow,
                        0*news,x.robust*13])
    # Choose the specialist mixture using past forecast errors, not future PnL.
    log_weight=np.zeros(mu.shape[1])
    out=np.zeros(len(x))
    for i in range(WARM,len(x)):
        v=.991*log_weight
        w=np.exp(v-v.max())
        w=.95*w/w.sum()+.05/len(w)
        forecast=mu[i]+x.regime.iat[i]
        out[i]=w@forecast/11
        err=(y[i]-forecast)/max(80,x.risk.iat[i]*.80)
        log_weight=np.log(w)-3*np.log1p(err**2/5)
    return adjust(out)
