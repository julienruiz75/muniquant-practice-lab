"""Read the teammate's exported *historical* decisions only. No external code execution."""
from pathlib import Path
import sys,zipfile,hashlib
import pandas as pd
import numpy as np
HOME=Path(__file__).resolve().parent
sys.path.insert(0,str(HOME.parent/"strategies"/"avancees"))
from etude import make
from moteur import load,replay,FEE,LENGTH
from comparer import paired_boot
from research import ROOT

def run(filename):
    with zipfile.ZipFile(filename) as z:
        prefix="Fat_Fingers_Practice_S01/"
        for line in z.read(prefix+"empreintes_donnees.txt").decode("utf-8-sig").splitlines():
            if not line.strip():continue
            key,file=line.split()
            assert file in ("prices_daily.csv","prices_hourly.csv","news.csv")
            assert key.lower()==hashlib.sha256((ROOT/file).read_bytes()).hexdigest()
        def read(path):
            with z.open(prefix+path) as stream:
                return pd.read_csv(stream)
        friend=read("robust_results/decisions.csv")
        template=read("signaux_a_remplir.csv")
        check=read("robust_results/validation.csv")
    px,d,f,core=load()
    models,_=make(d,f,core)
    first=len(d)-1020
    assert (template[["fold","stamp"]]==friend[["fold","stamp"]]).all().all()
    assert np.array_equal(friend.fold,np.repeat(np.arange(3,9),170))
    assert np.array_equal(friend.stamp,d.date.iloc[first:]+" 08:00")
    np.testing.assert_allclose(friend.opening,d.open.iloc[first:])
    np.testing.assert_allclose(friend.close,d.close.iloc[first:])
    base=models["s00"][first:]
    assert np.array_equal(base,friend.hybrid.clip(-3,2))
    guard=friend.guarded.to_numpy().clip(-3,2)
    assert np.array_equal(guard,np.where(friend.enabled & (friend.xgb!=0),2*friend.xgb,base).clip(-3,2))
    our=models["s17"][first:]
    template["target_lots"]=our
    template.to_csv(HOME/"signaux_partenaire.csv",index=False)
    targets={"Guarded":guard,"S17":our,"Duo":models["duo"][first:],"S00":base,
             "Mix50":np.trunc((guard+our)/2).astype(int)}
    rows,ret,details=[],[],[]
    for block in range(6):
        sl=slice(170*block,170*(block+1))
        i=first+block*170
        market=px[12*i:12*(i+170)]
        net={}
        for label,fee,delay in [("base",FEE,0),("stress",2*FEE,1)]:
            for name,q in targets.items():
                stats,eq,r,lots=replay(market,q[sl],fee,delay)
                rows.append(dict(fold=block+3,start=d.date[i],model=name,scenario=label,**stats))
                if label=="base":
                    net[name]=r
        ret.append(pd.DataFrame(net))
        details.append(dict(fold=block+3,overrides=sum(guard[sl]!=base[sl]),
            identical=int(sum(guard[sl]==our[sl])),corr=ret[-1].corr().at["S17","Guarded"]))
    df=pd.DataFrame(rows)
    df.to_csv(HOME/"resultats.csv",index=False)
    normal=df[df.scenario=="base"]
    print(normal.pivot(index="model",columns="fold",values="sr").round(3))
    print(pd.DataFrame(details).round(3))
    print("Original Guarded",check.query("strategy=='guarded' and scenario=='normal' and fold>=3").sharpe.round(3).tolist())
    print(normal.query("fold==8")[["model","return_pct","drawdown_pct","completed","fees_usd"]].round(3))
    print(df.query("fold>=6").groupby(["model","scenario"]).sr.mean().round(3))
    print("correlation",pd.concat(ret[-3:]).corr().at["Guarded","S17"])
    print("pooled",pd.concat(ret[-3:]).apply(lambda v:v.mean()/v.std()*np.sqrt(3024)))
    boot=paired_boot(ret)
    print(boot)
    boot.to_csv(HOME/"ecart_guarded.csv")
    pd.DataFrame(details).to_csv(HOME/"accord.csv",index=False)
    print("median",normal.groupby("model").sr.median())
if __name__=="__main__":
    run(Path(sys.argv[1]))
