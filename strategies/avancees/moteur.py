"""Daily research inputs, all known when trading the opening price."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from marche import load, features, WARM, LENGTH, BLOCKS, replay, FEE, lots, inventory
from s01_retour_robuste.modele import predict as robust
from s04_regimes.modele import probabilities

def prepare(d,f,core):
    x,y=features(d,f,core)
    x["ref"]=inventory(x)
    x["robust"]=robust(x,y,{})
    x["duo"]=lots((8*x.ref+2*x.robust)/10)
    p,amp=probabilities(x,y)
    x["proba"]=p
    x["regime"]=amp*np.clip((p-.25)/.65,0,1)
    # Parkinson range estimator, observed yesterday. Blended with daily close risk.
    rng=np.log(d.high/d.low).shift()*10000
    variance=(rng**2/(4*np.log(2))).ewm(halflife=12).mean()
    x["risk"]=(.5*(variance+x.vol**2)).pow(.5).fillna(125).clip(70,270)
    x["news"]=np.where(x.inv==1,20.,-32.)*(x.Mon+x.Wed+x.Thu)
    x["slow"]=12*x.z.clip(-2,2)
    x["log"]=np.log(d.close.shift()).fillna(np.log(d.open.iat[0]))
    return x,y

def adjust(raw):
    return lots(np.asarray(raw))

def switch(x, signal):
    # Old calendar anomaly is allowed to outweigh the modern signal only
    # once its filtered evidence is strong. Never infer regime from future dates.
    alpha=np.where(x.regime!=0,np.clip((x.proba-.25)/.65,0,1),0)
    return adjust((1-alpha)*signal+x.regime.to_numpy()/60)
