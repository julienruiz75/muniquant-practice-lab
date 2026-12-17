"""Neighbourhood of S17 parameters, for diagnostics only. No tuning."""
import numpy as np
import pandas as pd
from moteur import load, HERE, WARM, LENGTH, replay, FEE, prepare, adjust
from s17_garde.modele import gate

def evaluate():
    px,d,f,core=load()
    x,y=prepare(d,f,core)
    rows=[]
    for risk in (105,120,135):
        raw=(.8*x.ref+.2*x.robust)*np.clip((risk/x.vol)**2,.45,1.35)
        for entry in (.85,.90,.95):
            for exit_level in (.45,.55,.65):
                sig=gate(x,adjust(raw),entry,exit_level)
                stats=[]
                stress=[]
                for i in range(WARM,len(y),LENGTH):
                    sub=px[12*i:12*(i+LENGTH)]
                    signal=sig[i:i+LENGTH]
                    stats.append(replay(sub,signal)[0])
                    stress.append(replay(sub,signal,2*FEE,1)[0]["sr"])
                df=pd.DataFrame(stats)
                rows.append(dict(risk=risk,entry=entry,exit_level=exit_level,
                    median=df.sr.median(),recent=df.sr.tail(3).mean(),
                    stress=np.mean(stress[-3:]),min_trades=df.completed.min(),
                    worst_dd=df.drawdown_pct.max()))
    results=pd.DataFrame(rows)
    results.to_csv(HERE/"resultats"/"sensibilite.csv",index=False)
    print(results.agg(["min","max"]).round(3))
    print(results.groupby("risk")[["recent","stress"]].mean().round(3))

if __name__=="__main__":
    evaluate()
