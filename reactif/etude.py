"""Étude reproductible sur les CSV extraits. Jamais de connexion ni de passage d'ordre."""
import argparse, json, hashlib, sys, time
from pathlib import Path
import numpy as np
import pandas as pd
import sklearn
from moteur import PRACTICE,ROOT,LENGTH,design
from competition import evaluate,sharpe
from donnees import audit
from modeles import prepare,candidates

SCENARIOS={"normal":(2.5,0),"cout":(5.,0),"retard":(2.5,1),"stress":(5.,1)}
SEED=20261218
EXCLUDE={"cash","long1","mix_ohlc","selection"}

def choose(history):
    """Sélection avant le bloc courant. Aucun recours aux sorties de celui-ci."""
    if len(history)<2:
        return "jour"
    scored={}
    for m in sorted(set(history[0])-EXCLUDE):
        perf=[x[m] for x in history[-3:]]
        if any(min(u["normal"]["trades"],u["stress"]["trades"])<8 for u in perf):
            continue
        robust=np.array([min(u["normal"]["sr_borne"],u["stress"]["sr_borne"]) for u in perf])
        scored[m]=robust.mean()-.5*robust.std()
    return max(scored,key=scored.get) if scored else "cash"

def uncertainty(returns,ref,block_days=5,rep=5000):
    """Bootstrap par segments apparié, séparé dans chaque fenêtre.
    Statistique = moyenne des différences de Sharpe par fenêtre.
    Bande simultanée par maximum des écarts absolus centrés sur les essais.
    """
    generator=np.random.default_rng(SEED+block_days)
    names=list(returns)
    data=np.array([returns[k] for k in names])
    m,n,t=data.shape
    obs=sharpe(data).mean(axis=1)
    ix=names.index(ref)
    sample=np.zeros((rep,m))
    length=block_days*12
    if t%length:
        raise ValueError("Taille de bloc incompatible")
    for b in range(n):
        mat=data[:,b,:].reshape(m,-1,length)
        groups=t//length
        # Tirages avec remise des mêmes segments contigus pour chaque modèle.
        count=generator.multinomial(groups,np.full(groups,1/groups),size=rep)
        s=count@mat.sum(axis=2).T
        ss=count@(mat*mat).sum(axis=2).T
        sd=np.sqrt(np.maximum(0,(ss-s*s/t)/(t-1)))
        sample+=np.divide(s/t*np.sqrt(3024),sd,out=np.zeros_like(sd),where=sd>1e-14)/n
    diff=obs-obs[ix]
    boot=sample-sample[:,[ix]]
    lo,hi=np.percentile(boot,[2.5,97.5],axis=0)
    width=np.quantile(np.max(np.abs(boot-diff),axis=1),.95)
    return pd.DataFrame(dict(model=names,ref=ref,jours=block_days,blocs=n,delta=diff,
                         bas95=lo,haut95=hi,bas_sim=np.where(np.arange(m)==ix,0,diff-width),
                         haut_sim=np.where(np.arange(m)==ix,0,diff+width)))

def run(folder,out):
    t0=time.perf_counter()
    out.mkdir(exist_ok=True,parents=True)
    h,b,meta=audit(folder)
    X,_=design(h,b)
    raw=audit(PRACTICE)[2]["hashes"] if folder.resolve()!=PRACTICE.resolve() and PRACTICE.exists() else None
    practice=folder.resolve()==PRACTICE.resolve() or meta["hashes"]==raw
    from donnees import predictors
    inputs=predictors(h,b,X)
    prior=prepare(h,b,X,inputs,practice)
    windows=list(reversed(range(len(h)-LENGTH,120*12-1,-LENGTH)))
    if not windows:
        raise ValueError("290 jours nécessaires dont 120 avant la première fenêtre")
    rows,history,paths,logs=[],[],{},[]
    conflicts=[]
    picks=[]
    for fold,start in enumerate(windows):
        first=h.timestamp.iloc[start]
        pick=choose(history)
        picks.append(pick)
        plans,signals=candidates(h,X,inputs,prior,start)
        plans["selection"]=plans[pick].copy()
        test=h.iloc[start:start+LENGTH]
        detail=dict(timestamp=test.timestamp.values,open=test.open.values,close=test.close.values,**signals)
        period={}
        for name,plan in plans.items():
            period[name]={}
            # Test technique, jamais utilisé pour sélectionner. Une intervention
            # manuelle synthétique pendant une journée sur cinq, alternant les sens.
            manual={}
            for j,k in enumerate(range(12,LENGTH-12,60)):
                q=5 if j%2==0 else -5
                manual[k]=4*q
                manual[k+11]=0
            st,_,_,_,_,wallet=evaluate(test.open.values,test.close.values,plan,manual=manual)
            conflicts.append(dict(bloc=fold+1,model=name,**st,
                              rejets_bot=sum(x[1]=="bot" for x in wallet.rejects),
                              rejets_manuels=sum(x[1]=="manuel" for x in wallet.rejects)))
            for setting,(fee,lag) in SCENARIOS.items():
                stats,r,eq,net,bot,book=evaluate(test.open.values,test.close.values,plan,fee,lag)
                period[name][setting]=stats
                rows.append(dict(bloc=fold+1,debut=first[:10],fin=test.timestamp.iloc[-1][:10],model=name,
                                 scenario=setting,choix=pick if name=="selection" else name,**stats))
                if setting=="normal":
                    paths.setdefault(name,[]).append(r)
                    detail[name+"_lots"]=net
                    detail[name+"_equity"]=eq[1:]
                    detail[name+"_r"]=r
                    for k,who,q,price,pos,fee_usd in book.fills:
                        logs.append([fold+1,name,k,test.timestamp.iloc[k-1],who,q,price,pos,fee_usd])
        pd.DataFrame(detail).to_csv(out/f"trajectoire_{fold+1:02d}.csv.gz",index=False,compression={"method":"gzip","mtime":0})
        history.append(period)
        print(f"Bloc {fold+1} {first[:10]} | choix antérieur {pick}",flush=True)
    df=pd.DataFrame(rows)
    if practice:
        ref=pd.read_csv(PRACTICE.parent/"strategies/avancees/s17_garde/backtests.csv")
        for setting,old in [('normal','base'),('cout','cost'),('retard','late'),('stress','stress')]:
            measured=df[(df.model=="s17")&(df.scenario==setting)]
            known=ref[ref.scenario==old]
            np.testing.assert_allclose(measured.sr,known.sr,atol=1e-7)
            np.testing.assert_allclose(measured.net_pct,known.return_pct,atol=1e-7)
            np.testing.assert_array_equal(measured.trades,known.completed)
        old_path=ROOT/"resultats/practice/blocs.csv"
        if old_path.exists():
            earlier=pd.read_csv(old_path)
            both=df.query("scenario=='normal' and model in ['s17','reactif','jour']").merge(
                earlier,left_on=["model","debut"],right_on=["model","start"],validate="one_to_one")
            if len(both)!=3*len(windows):
                raise ValueError("Ancien historique de comparaison incomplet")
            np.testing.assert_allclose(both.sr,both.sharpe,atol=1e-7)
            np.testing.assert_array_equal(both.trades,both.completed)
    df.to_csv(out/"scenarios.csv",index=False)
    pd.DataFrame(conflicts).to_csv(out/"conflits_synthetiques.csv",index=False)
    pd.DataFrame(logs,columns=["bloc","model","frontiere","barre_cloturee","origine","delta","prix_execute","lots_nets","cout_usd"]).to_csv(out/"executions.csv.gz",index=False,compression={"method":"gzip","mtime":0})
    ref="s17" if practice else "jour"
    intervals=[]
    agg=[]
    for n in sorted(set([len(windows),min(len(windows),3)])):
        subset={k:vv[-n:] for k,vv in paths.items() if k!="cash"}
        for block in (5,10):
            intervals.append(uncertainty(subset,ref,block))
        sub=df[df.bloc>len(windows)-n]
        for name,g in sub.groupby("model"):
            base=g[g.scenario=="normal"]
            agg.append(dict(model=name,blocs=n,sharpe=base.sr.mean(),mediane=base.sr.median(),
                    minimum=base.sr.min(),stress=g[g.scenario=="stress"].sr.mean(),rendement_pct=base.net_pct.mean(),
                    pire_dd_pct=base.dd_pct.max(),trades_min=base.trades.min(),cout_usd=base.fees.mean(),
                    points_exemple=base.pts_exemple.mean(),blocs_positifs=int((base.net_pct>0).sum())))
    comp=pd.DataFrame(agg)
    comp.to_csv(out/"comparaison.csv",index=False)
    pd.concat(intervals).to_csv(out/"incertitude.csv",index=False)
    pairs=[]
    for ref0 in ("jour","reactif","mix_jour"):
        for n in sorted(set([len(windows),min(len(windows),3)])):
            subset={k:vv[-n:] for k,vv in paths.items() if k!="cash"}
            pairs.append(uncertainty(subset,ref0))
    pd.concat(pairs).to_csv(out/"ablation.csv",index=False)
    sources=list(ROOT.glob("*.py"))
    if practice:
        sources.extend([PRACTICE/"strategy.py",PRACTICE.parent/"strategies/avancees/s17_garde/flux.py"])
    meta.update(versions=[sys.version.split()[0],pd.__version__,np.__version__,sklearn.__version__],
                code={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in sources},
                seed=SEED,picks=picks,replicates=5000,reference=ref,scenarios=SCENARIOS,
                init_days=windows[0]//12,seconds=round(time.perf_counter()-t0,2))
    (out/"audit.json").write_text(json.dumps(meta,indent=2),encoding="utf-8")
    print(comp.round(3).to_string(index=False))
    return df

if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--data",type=Path,default=PRACTICE)
    cli.add_argument("--out",type=Path)
    opt=cli.parse_args()
    if not opt.out and opt.data.resolve()!=PRACTICE.resolve():
        cli.error("Préciser --out pour ne pas écraser le Practice")
    run(opt.data,opt.out or ROOT/"resultats/validation")
