"""Reproducible Practice S01 research. Run python research.py, no network."""
from pathlib import Path
import numpy as np
import pandas as pd
from strategy import signal, sized, INITIAL, LOT, LOSS_LIMIT, DAYS, HORIZONS

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent / "results"
LENGTH = 170
FEE = 0.00025


def data():
    p, daily, n = [pd.read_csv(ROOT / f"{name}.csv") for name in
                   ("prices_hourly", "prices_daily", "news")]
    assert p.timestamp.is_unique and p.timestamp.is_monotonic_increasing
    assert n.news_id.is_unique and (n.timestamp < n.tradable_from_bar).all()
    assert np.array_equal(p.open.values[1:], p.close.values[:-1])
    assert np.array_equal(p.timestamp.str[11:13].astype(int), np.tile(np.arange(8,20),len(daily)))
    assert np.array_equal(p.close.values[11::12], daily.close)
    assert np.array_equal(p.open.values[::12], daily.open)
    opening = daily.date + " 08:00"
    news = n[n.tradable_from_bar.isin(opening)].copy()
    news["event"] = news.category + "." + news.window + "." + news.sentiment
    flags = pd.crosstab(news.tradable_from_bar, news.event).reindex(opening,fill_value=0).gt(0)
    flags.index = daily.index
    groups = {bar:g.to_dict("records") for bar,g in news.groupby("tradable_from_bar")}
    base = np.array([signal(w,bar,groups.get(bar,[])) for w,bar in zip(daily.weekday,opening)])
    return p,daily,flags,base


def technical(d):
    # At today's opening the latest known closing price is yesterday's.
    z=d.close.shift()
    x={}
    for k in (3,5,10,14,20,40,60,120):
        x[f"momentum{k}"]=z.pct_change(k)
        x[f"ma{k}"]=z/z.rolling(k).mean()-1
        x[f"ema{k}"]=z/z.ewm(span=k,adjust=False).mean()-1
        x[f"rsi{k}"]=z.diff().ewm(alpha=1/k).mean()/z.diff().abs().ewm(alpha=1/k).mean()
        x[f"band{k}"]=(z-z.rolling(k).mean())/z.rolling(k).std()
    return pd.DataFrame(x).replace([np.inf,-np.inf],np.nan).fillna(0)


def ridge(x,y,lookback):
    # Refit every 20 days. Scaling, variance filter and labels use past rows only.
    v=x.to_numpy(dtype=float)
    pred=np.zeros(len(v))
    for i in range(206,len(v),20):
        past=v[max(0,i-lookback):i]
        t=np.clip(y[max(0,i-lookback):i],-300,300)
        std=past.std(0)
        use=std>1e-8
        scale=std[use]
        mu=past[:,use].mean(0)
        a=np.clip((past[:,use]-mu)/scale,-3,3)
        beta=np.linalg.solve(a.T@a+len(a)*np.eye(a.shape[1]),a.T@(t-t.mean()))
        pred[i:i+20]=np.clip((v[i:i+20,use]-mu)/scale,-3,3)@beta
    return np.where(abs(pred)>=20,np.sign(pred)*2,0).astype(int)


def candidates(d,f,base):
    day=d.weekday
    inv=f["INVENTORIES.pre_open.negative"]
    energy=f["ENERGY_COSTS.pre_open.positive"]
    supply=f["SUPPLY_DISRUPTION.after_close.positive"]
    y=1e4*(d.close/d.open-1).to_numpy()
    tech=technical(d)
    events=f.loc[:,["INVENTORIES.pre_open.negative","INVENTORIES.pre_open.positive",
                    "INVENTORIES.after_close.negative","ENERGY_COSTS.pre_open.positive",
                    "ENERGY_COSTS.pre_open.negative","ENERGY_COSTS.after_close.positive",
                    "SUPPLY_DISRUPTION.after_close.positive","SUPPLY_DISRUPTION.after_close.negative",
                    "SUPPLY_DISRUPTION.pre_open.positive"]].astype(float)
    cal=pd.get_dummies(day,dtype=float)
    features=pd.concat([events,cal]+[events.mul(cal[k],axis=0).add_prefix(k) for k in cal],axis=1)
    legacy=np.select([day=="Thu",day=="Fri"],[np.where(supply,-2,2),np.where(energy,2,-2)],0)
    closes=d.close.shift()
    deviations=[(closes.rolling(k).mean()-closes)/closes.rolling(k).std() for k in HORIZONS]
    overlay=np.round((sum(deviations)/len(deviations)).fillna(0)).clip(-2,2).to_numpy(dtype=int)
    combo=np.where(day.isin(DAYS)&(base==0),0,(base+overlay).clip(-3,2))
    return {
        "hybrid":combo,
        "hybrid_small":np.clip(combo,-2,2),
        "hybrid_symmetric":np.clip(np.sign(base)*2+overlay,-2,2),
        "hybrid_mon_thu":np.clip(np.where(day=="Wed",0,base)+overlay,-3,2),
        "technical_only":overlay,
        "inventory_mwt":base,
        "equal":np.sign(base)*2,
        "short_only":np.minimum(base,0),
        "long_only":np.maximum(base,0),
        "all_week":np.where(inv,2,-3),
        "mon_thu":np.where(day=="Wed",0,base),
        "legacy":legacy,
        "momentum20":np.sign(tech.momentum20.to_numpy()).astype(int)*2,
        "reversion20":-np.sign(tech.momentum20.to_numpy()).astype(int)*2,
        "ridge_tech":ridge(tech,y,400),
        "ridge_news":ridge(features,y,400),
        "ridge_mix":ridge(pd.concat([features,tech],axis=1),y,260),
    }


def sharpe(ret):
    sd=ret.std(ddof=1)
    return ret.mean()/sd*np.sqrt(252*12) if sd else 0.


def replay(prices,signals,fee=FEE,delay=0,stop=True):
    """Hourly equity after decisions. Charge fees on each side, net reversals.
    A tick closes bar t and trades for t+1. Skip the first day of every run.
    Delay shifts the whole order stream, including exits, by hourly bars.
    """
    assert len(prices)==12*len(signals) and 0<=delay<12
    closes=prices[:,1]
    cash=INITIAL
    pos=0
    equity=np.empty(len(prices)+1)
    equity[0]=INITIAL
    wins=[]
    fees=0.
    halted=False
    entry_cash=INITIAL
    lots=np.zeros(len(prices),int)
    for i,mid in enumerate(closes,1):
        eq=cash+pos*mid*LOT
        target=pos
        if i==len(prices):
            target=0
        elif i>=12+delay and (i-delay)%12==0:
            halted=halted or (stop and eq<=INITIAL*(1-LOSS_LIMIT))
            want=int(signals[(i-delay)//12])
            target=0 if halted else sized(want,mid,eq if stop else max(eq,INITIAL))
        if target!=pos:
            cost=abs(target-pos)*mid*LOT*fee
            fees+=cost
            if pos and pos*target<=0:
                # Split reversal into a close and a new position at the same mid.
                closed_cash=eq-abs(pos)*mid*LOT*fee
                wins.append(closed_cash>entry_cash)
                entry_cash=closed_cash
            cash-=(target-pos)*mid*LOT+cost
            pos=target
        equity[i]=cash+pos*mid*LOT
        lots[i-1]=pos
    ret=equity[1:]/equity[:-1]-1
    sr=sharpe(ret)
    stats=dict(sr=sr,capped=np.clip(sr,-10,10),return_pct=100*(equity[-1]/INITIAL-1),
               drawdown_pct=100*(1-equity/np.maximum.accumulate(equity)).max(),
               completed=len(wins),hit_pct=100*np.mean(wins) if wins else 0.,
               factor=min(1.,len(wins)/8),fees_usd=fees,halted=halted)
    return stats,equity,ret,lots


def run():
    OUT.mkdir(exist_ok=True)
    p,d,f,base=data()
    prices=p[["open","close"]].to_numpy()
    models=candidates(d,f,base)
    rows=[]
    for i in range(len(d)-8*LENGTH,len(d),LENGTH):
        sl=slice(12*i,12*(i+LENGTH))
        for name,s in models.items():
            stats,*_=replay(prices[sl],s[i:i+LENGTH])
            rows.append(dict(start=d.date[i],end=d.date[i+LENGTH-1],model=name,**stats))
    df=pd.DataFrame(rows)
    df.to_csv(OUT/"windows.csv",index=False,float_format="%.6f")
    table=df.pivot(index="model",columns="start",values="sr")
    table["recent3"]=table.iloc[:,-3:].mean(axis=1)
    print(table.round(2).to_string())
    print(df[df.model=="hybrid"].round(3).to_string(index=False))
    stress=[]
    for delay,fee in [(0,FEE),(1,FEE),(2,FEE),(0,2*FEE),(1,2*FEE)]:
        for i in range(len(d)-3*LENGTH,len(d),LENGTH):
            stats,eq,ret,lots=replay(prices[12*i:12*(i+LENGTH)],models["hybrid"][i:i+LENGTH],fee,delay)
            stress.append(dict(start=d.date[i],delay=delay,bps=fee*1e4,**stats))
            if not delay and fee==FEE and i==len(d)-LENGTH:
                pd.DataFrame(dict(bar=p.timestamp.iloc[-len(ret):].values,equity=eq[1:],
                                  hourly_return=ret,next_lots=lots)).to_csv(OUT/"last_replay.csv",index=False)
    stress=pd.DataFrame(stress)
    stress.to_csv(OUT/"stress.csv",index=False,float_format="%.6f")
    print(stress.groupby(["delay","bps"])[["sr","return_pct","drawdown_pct"]].mean().round(3))
    return p,d,f,models

if __name__=="__main__":
    run()
