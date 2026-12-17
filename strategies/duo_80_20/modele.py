"""Experimental signal only. Returns a target lot count, never sends orders."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"muniquant_qualifier_history"))
from strategy import daily_target, sized


def target(closes, weekday, opening, headlines, equity):
    """Pass all known daily closes, including yesterday, but not today's close."""
    if len(closes)<180 or not opening.endswith(" 08:00"):
        return 0
    base = daily_target(weekday, opening, headlines, closes)
    if base==0:
        return 0
    prices=np.asarray(closes,dtype=float)
    vol=pd.Series(np.diff(prices)/prices[:-1]*10000).ewm(halflife=12).std().iloc[-1]
    budget=np.clip(120/np.clip(vol,70,300),.45,1.25)
    z=[]
    for k in (40,80,160):
        values=np.log(prices[-k:])
        q1,med,q3=np.quantile(values,[.25,.5,.75])
        if q3>q1:
            z.append(np.clip(1.349*(med-values[-1])/(q3-q1),-3,3))
    raw=26*np.tanh(np.median(z))*budget/15 if z else 0
    robust=int(np.clip(np.rint(raw),-3,2))
    lots=round((8*base+2*robust)/10)
    return sized(lots,prices[-1],equity)
