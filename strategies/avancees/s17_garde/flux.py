"""Stateful S15 and S17. Only local observations. No HTTP or order calls.
Call decide(opening, news) once per simulated day, followed by close(price).
opening format YYYY-MM-DD 08:00, news is the batch tradable from that opening.
"""
import math
from datetime import date
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/"muniquant_qualifier_history"))
from strategy import daily_target, DAYS, sized

def cap(raw):
    return min(2,max(-3,round(float(raw))))

class DailySignal:
    def __init__(self,first_open):
        self.price=float(first_open)
        self.closes=[]
        self.buckets={k:[] for k in (-2,-1,1,2)}
        self.p=.5
        self.enabled=False
        self.pending=None
        self.last=""
        self.weight=self.weight2=self.total=self.square=0.

    def sigma(self):
        if len(self.closes)<6:
            return 125.
        var=(self.square-self.total**2/self.weight)/(self.weight-self.weight2/self.weight)
        return min(300,max(70,math.sqrt(max(0,var))))

    def decide(self,opening,news):
        if self.pending is not None or opening<=self.last or not opening.endswith(" 08:00"):
            raise ValueError("Ordre temporel invalide")
        day=("Mon","Tue","Wed","Thu","Fri")[date.fromisoformat(opening[:10]).weekday()]
        batch=[n for n in news if n.get("tradable_from_bar")==opening and n.get("timestamp","")<opening]
        events={(n.get("category"),n.get("window"),n.get("sentiment")) for n in batch}
        event=0
        if day=="Thu":
            event=-1 if ("SUPPLY_DISRUPTION","after_close","positive") in events else 1
        elif day=="Fri":
            event=2 if ("ENERGY_COSTS","pre_open","positive") in events else -2
        sigma=self.sigma()
        self.pending=(event,sigma)
        self.last=opening
        if len(self.closes)<206:
            return 0,0
        self.p=.995*self.p+.002*(1-self.p)
        if self.p>=.90:
            self.enabled=True
        elif self.p<.55:
            self.enabled=False
        if not batch or not any(n.get("window")=="pre_open" for n in batch):
            self.pending=(0,sigma)
            return 0,0
        base=daily_target(day,opening,batch,self.closes)
        if not base and day in DAYS and any(not n.get("category") or
            n.get("sentiment") not in {"positive","negative"} for n in batch):
            return 0,0
        deviations=[]
        for n in (40,80,160):
            v=np.log(self.closes[-n:])
            low,centre,high=np.quantile(v,[.25,.5,.75])
            if high>low:
                deviations.append(np.clip(1.349*(centre-v[-1])/(high-low),-3,3))
        score=np.median(deviations) if deviations else 0
        robust=cap(26*math.tanh(score)*np.clip(120/sigma,.45,1.25)/15)
        primary=cap((.8*base+.2*robust)*np.clip((120/sigma)**2,.45,1.35))
        guarded=primary
        if self.enabled and event:
            scale=min(1.,(self.p-.55)/.35)
            impulse=self.means[event]*min(1.,(self.p-.25)/.65)
            guarded=cap((1-scale)*primary+scale*impulse/60)
        return primary,guarded

    def close(self,price):
        if self.pending is None or not 0<price<math.inf:
            raise ValueError("Clôture invalide")
        event,sigma=self.pending
        self.pending=None
        ret=10000*(price/self.price-1)
        if len(self.closes)<206:
            if event:
                self.buckets[event].append(ret)
            if len(self.closes)==205:
                self.means={k:np.clip(np.mean(v),-300,300) if v else 0 for k,v in self.buckets.items()}
        elif event:
            shift=self.means[event]
            llr=(2*shift*ret-shift**2)/(2*max(sigma,100)**2)
            odds=self.p/(1-self.p)*math.exp(np.clip(llr,-5,5))
            self.p=odds/(1+odds)
        if self.closes:
            decay=.5**(1/12)
            self.weight=self.weight*decay+1
            self.weight2=self.weight2*decay**2+1
            self.total=self.total*decay+ret
            self.square=self.square*decay+ret**2
        self.closes.append(float(price))
        self.price=price
