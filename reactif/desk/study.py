"""V4 • validation en origine glissante du portefeuille et de son exécution."""
import argparse,hashlib,json,sys,time
from pathlib import Path
import numpy as np
import pandas as pd
import sklearn
from .experts import historical,fold,SEED
from .allocation import POLICIES,ELIGIBLE,PAIRS,trajectory
from .exchange import compare,jitter
from moteur import LENGTH,PRACTICE,ROOT
from donnees import audit
from etude import uncertainty,SCENARIOS
from competition import evaluate

PATH=ROOT/"resultats/desk"
CASES=dict(SCENARIOS,retard2=(2.5,2),extreme=(7.5,2))
EXTRA=("selection",)
SIMULATIONS=128

def hashes():
    source=["moteur.py","v3.py","donnees.py","competition.py","etude.py",
            "desk/experts.py","desk/allocation.py","desk/exchange.py","desk/study.py",
            "desk/bot.py","pilote_v3.py"]
    return {f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in source}

def select(history):
    """Sélection bloquée avant chaque test. Les contrôles et les exécutions
    séparées ne sont jamais candidats. Le scénario extrême reste un diagnostic."""
    if len(history)<2:
        return "consensus",{}
    ratings={}
    for m in ELIGIBLE:
        tests=[f[m] for f in history[-3:]]
        if any(min(vals[s]["trades"] for s in SCENARIOS)<8 for vals in tests):
            continue
        robust=np.array([min(vals[s]["sr_borne"] for s in SCENARIOS) for vals in tests])
        ratings[m]=float(robust.mean()-.5*robust.std())
    return (max(ratings,key=ratings.get) if ratings and max(ratings.values())>0 else "cash"),ratings

def perturb(x,y,models,block):
    """Mêmes perturbations pour chaque politique. Scénarios conditionnels, pas des marchés indépendants."""
    rng=np.random.default_rng(SEED+block)
    fee=rng.uniform(2.5,5.,SIMULATIONS)
    prob=rng.uniform(0,.15,SIMULATIONS)
    mask=rng.random((SIMULATIONS,len(x)))<prob[:,None]
    for i,k in enumerate(rng.integers(1,len(x)-24,SIMULATIONS)):
        mask[i,k:k+rng.integers(2,25)]=True
    records=[]
    for mode,t in models.items():
        sr,gain,dd=jitter(x,y,t,mask,fee)
        for i in range(SIMULATIONS):
            records.append(dict(bloc=block,mode=mode,trial=i,fee_bp=fee[i],manques=int(mask[i].sum()),
                                sr=sr[i],net_pct=gain[i],dd_pct=dd[i]))
    return records

def run(folder,out):
    start_time=time.perf_counter()
    h,b,meta=audit(folder)
    _,rows,X,y=historical(h,b)
    windows=list(reversed(range(len(h)-LENGTH,120*12-1,-LENGTH)))
    if not windows:
        raise ValueError("Il faut au moins 290 séances")
    out.mkdir(exist_ok=True,parents=True)
    records,comparisons,history,scores,random,paths=[],[],[],[],[],{}
    for block,start in enumerate(windows,1):
        choice,rating=select(history)
        scores.append(dict(bloc=block,choice=choice,**rating))
        signals=fold(rows,X,y,start,start+LENGTH)
        test=h.iloc[start:start+LENGTH]
        op,cl=test.open.to_numpy(),test.close.to_numpy()
        tags=dict(bloc=block,debut=test.timestamp.iloc[0][:10],fin=test.timestamp.iloc[-1][:10])
        current={}
        schedules={}
        frame=pd.DataFrame(signals)
        frame["close"]=cl
        for mode in POLICIES+EXTRA:
            q=trajectory(signals,mode if mode!="selection" else choice)
            t=q.sum(axis=1) if mode in PAIRS or (mode=="selection" and choice in PAIRS) else q
            schedules[mode]=t
            current[mode]={}
            for setting,(fee,lag) in CASES.items():
                result=evaluate(op,cl,t,fee,lag)
                st,r,eq,net,own,book=result
                current[mode][setting]=st
                records.append(dict(**tags,mode=mode,scenario=setting,**st))
                if setting=="normal":
                    frame[mode+"_lots"]=net
                    frame[mode+"_capital"]=eq[1:]
                    paths.setdefault(mode,[]).append(r)
                if mode in PAIRS:
                    s,ret,c=compare(op,cl,q,fee,lag,result)
                    records.append(dict(**tags,mode=mode+"_separe",scenario=setting,**s))
                    comparisons.append(dict(**tags,mode=mode,scenario=setting,**c))
                    if setting=="normal":
                        frame[mode+"_A"]=q[:,0]
                        frame[mode+"_B"]=q[:,1]
                        frame[mode+"_separe_capital"]=1e6*np.cumprod(1+ret)
                        paths.setdefault(mode+"_separe",[]).append(ret)
        history.append(current)
        random+=perturb(op,cl,schedules,block)
        frame.to_csv(out/f"bloc_{block:02d}.csv.gz",index=False,compression={"method":"gzip","mtime":0})
        print("Fenêtre",block,tags['debut'],"choix antérieur",choice,flush=True)
    # La sélection pour la suite n'utilise aucun résultat de la session sur le site.
    winner,ratings=select(history)
    scores.append(dict(bloc="suite",choice=winner,**ratings))
    df=pd.DataFrame(records)
    df.to_csv(out/"scenarios.csv",index=False)
    pd.DataFrame(comparisons).to_csv(out/"compensation.csv",index=False)
    pd.DataFrame(random).to_csv(out/"perturbations.csv.gz",index=False,compression={"method":"gzip","mtime":0})
    pd.DataFrame(scores).to_csv(out/"choix.csv",index=False)
    # Références historiques externes au lot V4, à empreinte identique seulement.
    old=ROOT/"resultats/validation"
    if (old/"audit.json").exists() and json.loads((old/"audit.json").read_text())["hashes"]==meta["hashes"]:
        for name in ("s17","reactif","mix_intra"):
            col=name+"_r"
            paths[name]=[pd.read_csv(old/f"trajectoire_{i:02d}.csv.gz",usecols=[col])[col].to_numpy()
                         for i in range(1,len(windows)+1)]
    intervals=[]
    agg=[]
    for n in sorted(set([min(3,len(windows)),len(windows)])):
        subset={k:vv[-n:] for k,vv in paths.items()}
        for name in ("consensus","structure","duo","s17","mixte","rotation","rotation_intra","dominante","adaptatif"):
            if name in subset:
                for days in (5,10):
                    intervals.append(uncertainty(subset,name,days))
        for mode,f in df[df.bloc>len(windows)-n].groupby("mode"):
            g=f[f.scenario=="normal"]
            agg.append(dict(mode=mode,blocs=n,sr=g.sr.mean(),stress=f[f.scenario=="stress"].sr.mean(),
                gain=g.net_pct.mean(),pire_dd=g.dd_pct.max(),minimum_trades=g.trades.min(),
                cout=g.fees.mean(),intra=g.intraday.mean(),minimum_sr=g.sr.min(),points_exemple=g.pts_exemple.mean()))
        ret=pd.DataFrame({k:np.concatenate(series) for k,series in subset.items()})
        ret.corr().to_csv(out/f"correlations_{n}.csv")
    pd.concat(intervals).to_csv(out/"intervalles.csv",index=False)
    avg=pd.DataFrame(agg)
    avg.to_csv(out/"comparaison.csv",index=False)
    meta.update(variants=POLICIES,mode=winner,ratings=ratings,code=hashes(),seed=SEED,
                packages=[sys.version.split()[0],sklearn.__version__,np.__version__,pd.__version__],
                blocks=len(windows),scenarios=len(records),disturbances=len(random),
                seconds=round(time.perf_counter()-start_time,2))
    (out/"selection.json").write_text(json.dumps(meta,indent=2),encoding="utf-8")
    print(avg[avg.blocs==avg.blocs.min()].sort_values("sr",ascending=False).round(3).to_string(index=False))
    print("Candidat",winner,meta["seconds"],"s")
    return meta

if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--data",type=Path,default=PRACTICE)
    cli.add_argument("--out",type=Path)
    opt=cli.parse_args()
    if not opt.out and opt.data.resolve()!=PRACTICE.resolve():
        cli.error("Préciser --out pour ne pas écraser le Practice")
    run(opt.data,opt.out or PATH)
