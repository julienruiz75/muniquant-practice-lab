"""Audit, sensitivity and inference. All inputs are historical Practice S01 files."""
import json
import numpy as np
import pandas as pd
from research import data, candidates, replay, OUT, ROOT, LENGTH
from strategy import DAYS

def validate(p, d, n):
    for frame in [p,d,n]:
        assert not frame.isna().any().any()
    assert n.timestamp.is_monotonic_increasing and n.strength.between(0,1).all()
    assert d.date.is_unique and d.date.is_monotonic_increasing
    assert (p.low<=p[["open","close"]].min(axis=1)).all()
    assert (p.high>=p[["open","close"]].max(axis=1)).all()
    assert (p.volume_lots>=0).all() and (p.avg_spread_usd>=0).all()
    assert np.array_equal(pd.bdate_range(d.date.iloc[0],d.date.iloc[-1]).strftime("%Y-%m-%d"), d.date)
    for col,func in [("high","max"),("low","min"),("volume_lots","sum")]:
        values=p.groupby(p.index//12)[col].agg(func)
        assert np.array_equal(values,d[col]),col
    unavailable=n[~n.tradable_from_bar.isin(p.timestamp)]
    assert (unavailable.tradable_from_bar>p.timestamp.iloc[-1]).all()
    return dict(hourly=len(p),days=len(d),news=len(n),missing_cells=0,
                outside_history=len(unavailable),first=d.date.iloc[0],last=d.date.iloc[-1])

def diagnostics():
    OUT.mkdir(exist_ok=True)
    p,d,f,base=data()
    n=pd.read_csv(ROOT/"news.csv")
    summary=validate(p,d,n)
    models=candidates(d,f,base)
    px=p[["open","close"]].to_numpy()
    # Rolling historical starts preserve the weekday of the live start.
    rows=[]
    for i in range(len(d)-8*LENGTH,len(d)-LENGTH+1,5):
        stats,*_=replay(px[12*i:12*(i+LENGTH)],models["hybrid"][i:i+LENGTH])
        rows.append(dict(start=d.date[i],end=d.date[i+LENGTH-1],**stats))
    roll=pd.DataFrame(rows)
    roll.to_csv(OUT/"rolling.csv",index=False)
    summary.update(rolling=len(rows),min_sr=roll.sr.min(),negative=int((roll.sr<0).sum()),
                   p05=roll.sr.quantile(.05),worst_dd=roll.drawdown_pct.max())
    # Compare day returns when negative inventory news is present vs absent.
    y=(d.close/d.open-1)*10000
    event=f["INVENTORIES.pre_open.negative"]
    g=y.groupby([d.weekday,event.rename("event")]).agg(["mean","std","count"])
    g.to_csv(OUT/"inventory.csv")
    # Randomly permute 5-day event vectors in each 170-day block. Keep price,
    # weekdays and regime fixed. This is a conditional, post-selection diagnostic.
    rng=np.random.default_rng(20261217)
    sims=np.zeros(10000)
    observed=0.
    for i in range(len(d)-8*LENGTH,len(d),LENGTH):
        sl=slice(i,i+LENGTH)
        mask=d.weekday.iloc[sl].isin(DAYS).to_numpy().reshape(-1,5)
        ret=y.iloc[sl].to_numpy().reshape(-1,5)
        flag=event.iloc[sl].to_numpy().astype(float).reshape(-1,5)
        ret=(ret-ret.mean(axis=0))*mask
        observed+=(ret*flag).sum()
        idx=rng.random((len(sims),34)).argsort(axis=1)
        sims+=np.einsum("ijk,jk->i",flag[idx],ret)
    summary["permutation_exceedances"]=int((abs(sims)>=abs(observed)).sum())
    summary["permutation_p"]=(summary["permutation_exceedances"]+1)/(len(sims)+1)
    # Bootstrap the observed net hourly returns in weekly blocks. Do not mix
    # scenarios or claim that this estimates the probability of winning live.
    series=[]
    for i in range(len(d)-3*LENGTH,len(d),LENGTH):
        series.append(replay(px[12*i:12*(i+LENGTH)],models["hybrid"][i:i+LENGTH])[2])
    weeks=np.concatenate(series).reshape(-1,60)
    indices=rng.integers(0,len(weeks),(10000,34))
    sums=weeks.sum(axis=1)[indices].sum(axis=1)
    squares=(weeks**2).sum(axis=1)[indices].sum(axis=1)
    srs=(sums/2040)/np.sqrt((squares-sums**2/2040)/2039)*np.sqrt(3024)
    summary["bootstrap_sr_percentiles_5_50_95"]=np.quantile(srs,[.05,.50,.95]).tolist()
    summary["bootstrap_fraction_negative"]=float(np.mean(srs<0))
    results=pd.read_csv(OUT/"windows.csv")
    results.groupby("model").agg(mean_sr=("sr","mean"),min_sr=("sr","min"),
        recent_sr=("sr",lambda x:x.iloc[-3:].mean()),positive=("sr",lambda x:(x>0).sum()),
        worst_drawdown_pct=("drawdown_pct","max"),min_trades=("completed","min"),
        mean_return_pct=("return_pct","mean")).to_csv(OUT/"comparison.csv")
    # Forward response of intraday headlines. Descriptive only, overlaps possible.
    news=n.loc[n.window=="intraday"].copy()
    for k in (1,3,6,12):
        movement=(p.close.shift(1-k)/p.open-1)*10000
        news[f"bps_{k}h"]=news.tradable_from_bar.map(pd.Series(movement.values,index=p.timestamp))
    news.groupby(
        ["category","sentiment"])[["bps_1h","bps_3h","bps_6h","bps_12h"]].agg(
            ["mean","std","count"]).to_csv(OUT/"intraday.csv")
    print(json.dumps(summary,indent=2))
    (OUT/"audit.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")

if __name__=="__main__":
    diagnostics()
