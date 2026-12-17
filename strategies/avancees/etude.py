"""Comparisons on the same simulated dates as the original bot. Never submits orders."""
from importlib import import_module
import numpy as np
import pandas as pd
from moteur import load, HERE, prepare, WARM, LENGTH, FEE, replay
from comparer import paired_boot
from s09_controle.modele import policies, path

MODELS=sorted(p.name for p in HERE.glob("s??_*") if (p/"modele.py").is_file())
OUT=HERE/"resultats"

def make(d,f,core):
    x,y=prepare(d,f,core)
    bank={"s00":x.ref.to_numpy(),"duo":x.duo.to_numpy()}
    for m in MODELS:
        q=np.asarray(import_module(m+".modele").predict(x,y,bank))
        assert q.shape==y.shape and np.all(q==np.rint(q)) and q.max()<=2 and q.min()>=-3
        bank[m[:3]]=q.astype(int)
    return bank, policies(x)

def run():
    OUT.mkdir(exist_ok=True)
    px,d,f,core=load()
    bank,policy=make(d,f,core)
    normal,sliding,returns=[],[],[]
    last={}
    for i in range(WARM,len(d)-LENGTH+1,5):
        prices=px[12*i:12*(i+LENGTH)]
        anchor=(i-WARM)%LENGTH==0
        block={}
        for name,z in bank.items():
            pos=path(policy[i:i+LENGTH]) if name=="s09" else z[i:i+LENGTH]
            stats,equity,r,lots=replay(prices,pos)
            assert lots[-1]==0 and max(abs(np.diff(lots)))<=5
            row=dict(model=name,start=d.date[i],end=d.date[i+LENGTH-1],**stats)
            sliding.append(row)
            if anchor:
                block[name]=r
                if i+LENGTH==len(d):
                    last[name]=pd.DataFrame(dict(hour=np.arange(1,len(r)+1),
                                 equity=equity[1:],next_lots=lots,ret=r))
                for label,fee,delay in [("base",FEE,0),("late",FEE,1),("cost",2*FEE,0),("stress",2*FEE,1)]:
                    result=stats if label=="base" else replay(prices,pos,fee,delay)[0]
                    normal.append(dict(model=name,start=d.date[i],end=d.date[i+LENGTH-1],scenario=label,**result))
        if anchor:
            returns.append(pd.DataFrame(block))
    allruns=pd.DataFrame(normal)
    roll=pd.DataFrame(sliding)
    allruns.to_csv(OUT/"scenarios.csv",index=False)
    roll.to_csv(OUT/"glissant.csv",index=False)
    for m in MODELS:
        allruns[allruns.model==m[:3]].to_csv(HERE/m/"backtests.csv",index=False)
        last[m[:3]].to_csv(HERE/m/"rejeu.csv",index=False)
    recent=pd.concat(returns[-3:])
    recent.corr().to_csv(OUT/"correlations.csv")
    intervals=paired_boot([t[["duo"]+[k for k in bank if k!="duo"]] for t in returns])
    intervals.to_csv(OUT/"ecart_duo.csv")
    base=allruns.query("scenario=='base'")
    cmp=base.groupby("model").agg(median=("sr","median"),recent=("sr",lambda v:v.tail(3).mean()),
          last=("sr","last"),gain=("return_pct","last"),dd=("drawdown_pct","max"),
          mintrades=("completed","min"),fees=("fees_usd",lambda v:v.tail(3).mean()))
    cmp["stress"]=allruns.query("scenario=='stress'").groupby("model").sr.apply(lambda a:a.tail(3).mean())
    cmp["losses"]=roll.groupby("model").return_pct.apply(lambda a:(a<0).sum())
    cmp["recent_rolling"]=roll[roll.start>=d.date.iloc[-510]].groupby("model").sr.median()
    cmp["eligible"]=(cmp.mintrades>=8)&(cmp.stress>0)
    cmp=cmp.sort_values(["eligible","median","recent"],ascending=False)
    cmp.to_csv(OUT/"classement.csv")
    print(cmp.round(3).to_string())
    print(intervals.round(3).to_string())
    print(base.pivot(index="model",columns="start",values="sr").round(2).to_string())

if __name__=="__main__":
    run()
