"""Practice S01. Historical study only. No API, secrets or orders."""
import json
from importlib import import_module
import numpy as np
import pandas as pd
from marche import HOME, WARM, BLOCKS, LENGTH, FEE, load, features, replay
from s04_regimes.modele import probabilities

FOLDERS = sorted(d.name for d in HOME.glob("s[0-9][0-9]_*") if d.is_dir() and (d/"modele.py").exists())
OUT = HOME/"resultats"
RECENT = 3
SETTINGS = {"normal":(FEE,0), "retard":(FEE,1), "double":(2*FEE,0), "severe":(2*FEE,1)}


def fit(x,y):
    preds = {}
    for folder in FOLDERS:
        module = import_module(folder+".modele")
        pos = np.asarray(module.predict(x,y,preds))
        assert pos.shape==(len(x),) and np.isfinite(pos).all()
        assert np.all(pos==pos.round()) and pos.min()>=-3 and pos.max()<=2
        preds[folder[:3]] = pos.astype(int)
    return preds


def paired_boot(returns):
    """Within each recent block resample 34 weeks together for all strategies."""
    rng = np.random.default_rng(20261217)
    samples = []
    for frame in returns[-RECENT:]:
        data = frame.to_numpy().reshape(34,60,-1)
        draws = rng.integers(0,34,size=(4000,34))
        total = data.sum(axis=1)[draws].sum(axis=1)
        sq = (data**2).sum(axis=1)[draws].sum(axis=1)
        sd = np.sqrt(np.maximum(0,(sq-total**2/2040)/2039))
        samples.append(np.divide(total/2040*np.sqrt(3024),sd,out=np.zeros_like(total),where=sd>0))
    sr = np.mean(samples,axis=0)
    delta = sr-sr[:,[0]]
    return pd.DataFrame(np.quantile(delta,[.025,.5,.975],axis=0).T,
                        index=frame.columns,columns=["d025","d50","d975"])


def compare():
    OUT.mkdir(exist_ok=True)
    px,d,f,core = load()
    x,y = features(d,f,core)
    preds = fit(x,y)
    pd.DataFrame(preds,index=d.date).iloc[WARM:].to_csv(OUT/"cibles.csv")
    prob,impulse = probabilities(x,y)
    pd.DataFrame(dict(date=d.date,probability_before_open=prob,active_scenario_bps=impulse)
                 ).iloc[WARM:].to_csv(OUT/"regimes.csv",index=False)
    rows,returns,curves = [],[],[]
    for block,start in enumerate(range(WARM,len(y),LENGTH),1):
        block_returns={}
        for name,(fee,delay) in SETTINGS.items():
            for code,target in preds.items():
                stats,eq,ret,lots = replay(px[start*12:(start+LENGTH)*12],
                                            target[start:start+LENGTH],fee,delay)
                assert abs(np.diff(lots)).max()<=5 and lots[-1]==0
                rows.append(dict(code=code,scenario=name,block=block,start=d.date[start],
                                 end=d.date[start+LENGTH-1],**stats))
                if name=="normal":
                    block_returns[code]=ret
                    if block==BLOCKS:
                        curves.append(pd.DataFrame(dict(code=code,equity=eq[1:],next_lots=lots,
                            hour=np.arange(1,len(ret)+1),hourly_return=ret)))
        returns.append(pd.DataFrame(block_returns))
    df=pd.DataFrame(rows)
    df.to_csv(OUT/"blocs.csv",index=False)
    pd.concat(curves).to_csv(OUT/"dernier_bloc.csv",index=False)
    corr=pd.concat(returns[-RECENT:]).corr()
    corr.to_csv(OUT/"correlation.csv")
    boot=paired_boot(returns)
    boot.to_csv(OUT/"ecart_reference.csv")
    # Ordinary windows and rolling Wednesday starts. Every run restarts flat.
    regular=df[df.scenario=="normal"]
    comparison=regular.groupby("code").agg(median=("sr","median"),average=("sr","mean"),
        recent=("sr",lambda v:v.tail(RECENT).mean()),last=("sr","last"),
        positive=("return_pct",lambda v:(v>0).sum()),min_trades=("completed","min"),
        worst_dd=("drawdown_pct","max"),mean_pct=("return_pct","mean"))
    severe=df[(df.scenario=="severe") & (df.block>BLOCKS-RECENT)]
    comparison["stress"]=severe.groupby("code").sr.mean()
    comparison["eligible"]=(comparison.min_trades>=8)&(comparison.stress>0)
    comparison=comparison.sort_values(["eligible","median","recent"],ascending=False)
    print(comparison.round(3).to_string(),flush=True)
    print(boot.round(2).to_string(),flush=True)
    rolling=[]
    for start in range(WARM,len(y)-LENGTH+1,5):
        for code,target in preds.items():
            res,*_=replay(px[start*12:(start+LENGTH)*12],target[start:start+LENGTH])
            rolling.append(dict(code=code,start=d.date[start],end=d.date[start+LENGTH-1],**res))
    roll=pd.DataFrame(rolling)
    roll.to_csv(OUT/"glissant.csv",index=False)
    comparison["rolling_negative"]=roll.groupby("code").return_pct.apply(lambda v:(v<0).sum())
    comparison["rolling_q05"]=roll.groupby("code").sr.quantile(.05)
    comparison["recent_roll"]=roll[roll.start>=d.date.iloc[-LENGTH*RECENT]].groupby("code").sr.median()
    comparison.to_csv(OUT/"classement.csv")
    for folder in FOLDERS:
        key=folder[:3]
        df[df.code==key].to_csv(HOME/folder/"backtests.csv",index=False)
        pd.concat(curves).query("code==@key").to_csv(HOME/folder/"rejeu.csv",index=False)
    print(comparison.iloc[:,-3:].round(3).to_string())
    return comparison


if __name__=="__main__":
    compare()
