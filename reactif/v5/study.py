"""Comparaison chronologique V5. Un bloc = une session simulée sur le même compte."""
import hashlib
import json
from pathlib import Path
import time

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from competition import evaluate
from donnees import audit
from etude import uncertainty
from moteur import CAPITAL, LENGTH, ROOT
from .ledger import independent, matrix
from .plans import PLANS, TEAMS, schedule
from .signals import learn
from .stability import compare_dates

OUT = ROOT / "resultats/v5"
CASES = {"standard":(2.5,0), "double":(5.,0), "retard":(2.5,1),
         "stress":(5.,1), "extreme":(7.5,2), "coupure":(4.,0)}
SEED = 18122026
NAMES = list(PLANS)
LABELS = NAMES + ["fixe","roulant"]


def hashes():
    files = ["moteur.py","donnees.py","v3.py","competition.py","etude.py",
             "desk/allocation.py","desk/experts.py","desk/bot.py","pilote_v3.py"]
    files += ["v5/"+n+".py" for n in ("plans","signals","ledger","study","pilot","cli","stability")]
    return {f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in files}


def choose(history):
    """Prudent sur les familles sensibles. Ne reçoit que les périodes terminées."""
    if len(history)<2:
        return "duo",{}
    worst = np.asarray([h[0] for h in history])
    valid = np.all([h[1] for h in history],axis=0)
    scores = worst.mean(axis=0) - .5*worst.std(axis=0)
    groups = {}
    for j,key in enumerate(NAMES):
        groups.setdefault(PLANS[key].family,[]).append(j)
    ratings = {}
    for members in groups.values():
        median = float(np.median(scores[members]))
        for j in members:
            if valid[j] and median>0 and scores[j]>0:
                ratings[NAMES[j]] = float(.5*(scores[j]+median))
    return max(ratings,key=ratings.get) if ratings else "cash",ratings


def summarize(df, count, hold):
    results = []
    for period, blocks in (("construction",range(1,count-hold+1)),
                           ("controle",range(count-hold+1,count+1)),
                           ("ensemble",range(1,count+1))):
        sub = df[df.bloc.isin(blocks)]
        base = sub[sub.scenario=="standard"]
        stats = base.groupby("mode",sort=False).agg(
            sr=("sr","mean"), minimum=("sr","min"), net=("net_pct","mean"),
            dd=("dd_pct","max"),trades=("trades","min"),fees=("fees","mean"),
            long_pct=("long_pct","mean"),short_pct=("short_pct","mean"))
        scenario = sub.groupby(["mode","scenario"]).sr.mean().unstack().drop(columns="standard")
        z = stats.join(scenario)
        z["valid"] = sub.groupby("mode").trades.min().ge(8) & ~sub.groupby("mode").arret.any()
        z["period"] = period
        z["family"] = [PLANS[k].family if k in PLANS else "selection" for k in z.index]
        z["kind"] = [PLANS[k].kind if k in PLANS else "selection" for k in z.index]
        results.append(z.reset_index())
    return pd.concat(results,ignore_index=True)


def analyse(folder,out):
    start_time=time.perf_counter()
    h,b,meta = audit(folder)
    starts = list(reversed(range(len(h)-LENGTH,120*12-1,-LENGTH)))
    count = len(starts)
    if count < 3:
        raise ValueError("Il faut au moins trois blocs de 170 séances après 120 séances initiales")
    hold = min(3,count-2)
    out.mkdir(parents=True,exist_ok=True)
    print("V5 • apprentissage chronologique",len(PLANS),"configurations",flush=True)
    _,rows = learn(h,b)
    history, records, choices, separate, checks = [],[],[],[],[]
    paths = {k:[] for k in LABELS}
    fixed = "duo"
    for block,start in enumerate(starts,1):
        rolling,_ = choose(history[-3:])
        if block == count-hold+1:
            fixed,_ = choose(history)
        choices.append(dict(bloc=block,fixe=fixed,roulant=rolling))
        period = rows[start:start+LENGTH]
        sub = h.iloc[start:start+LENGTH]
        x,y = sub.open.to_numpy(),sub.close.to_numpy()
        orders = {name:schedule(period,spec) for name,spec in PLANS.items()}
        zero = np.zeros(LENGTH,dtype=int)
        t = np.stack([orders[key][0] if key!="cash" else zero for key in NAMES+[fixed,rolling]])
        rng = np.random.default_rng(SEED+block)
        skip = rng.random(LENGTH)<.10
        cut = int(rng.integers(1,LENGTH-24))
        skip[cut:cut+24] = True
        scores,ok = [],[]
        for case,(fee,lag) in CASES.items():
            raw,returns,net = matrix(x,y,t,fee,lag,skip if case=="coupure" else None)
            f = pd.DataFrame(raw)
            f["mode"],f["scenario"],f["bloc"] = LABELS,case,block
            records.append(f)
            if case in ("standard","double","retard","stress"):
                scores.append(np.clip(raw["sr"][:len(NAMES)],-10,10))
                ok.append(((raw["trades"]>=8)&~raw["arret"]&(raw["rejets"]==0))[:len(NAMES)])
            if case != "standard":
                continue
            for j,name in enumerate(LABELS):
                paths[name].append(returns[j].copy())
            # Recalcul indépendant ordre par ordre sur chaque famille et les sélections.
            ids = {next(i for i,k in enumerate(NAMES) if PLANS[k].family==family)
                   for family in {s.family for s in PLANS.values()}} | {len(LABELS)-1,len(LABELS)-2}
            for i in sorted(ids):
                st,rr,_,pos,_,_ = evaluate(x,y,t[i])
                np.testing.assert_array_equal(pos,net[i])
                np.testing.assert_allclose(rr,returns[i],atol=2e-12,rtol=0)
                assert st["trades"]==raw["trades"][i] and st["fills"]==raw["fills"][i]
                checks.append((block,LABELS[i]))
            for spec in TEAMS:
                j = NAMES.index(spec.name)
                arms = orders[spec.name][1]
                for route,rev,lagged in (("AB",False,False),("BA",True,False),("decale",False,True)):
                    st,lots = independent(x,y,arms,rev,lagged)
                    same = int((lots==net[j]).sum())
                    savings = st["fees"]-raw["fees"][j]
                    if same==LENGTH:
                        np.testing.assert_allclose((raw["net_pct"][j]-st["net_pct"])*CAPITAL/100,
                                                   savings,atol=.00001,rtol=0)
                    separate.append(dict(bloc=block,mode=spec.name,route=route,n=len(spec.fields),
                        sr_net=raw["sr"][j],gain_frais=savings,heures_egales=same,
                        fills_net=raw["fills"][j],trades_net=raw["trades"][j],**st))
        history.append((np.min(scores,axis=0),np.all(ok,axis=0)))
        print("Bloc",block,"sur",count,"• choix antérieur",rolling,flush=True)
        if block==count:
            np.savez_compressed(out/"dernier.npz",labels=np.array(LABELS),lots=t,
                                returns=np.array([paths[k][-1] for k in LABELS]))
    winner,ratings = choose(history[-3:])
    frame = pd.concat(records,ignore_index=True)
    report = summarize(frame,count,hold)
    meta["windows"] = compare_dates(h,rows,report,fixed,winner,hold,out)
    frame.to_csv(out/"scenarios.csv",index=False)
    report.to_csv(out/"classement.csv",index=False)
    pd.DataFrame(choices).to_csv(out/"choix.csv",index=False)
    pd.DataFrame(separate).to_csv(out/"simultanes.csv",index=False)
    pd.DataFrame(checks,columns=["bloc","mode"]).to_csv(out/"verifications.csv",index=False)
    recent = {k:seq[-hold:] for k,seq in paths.items()}
    with threadpool_limits(limits=1):
        bands = [uncertainty(recent,"duo",d,5000) for d in (5,10)]
    pd.concat(bands).to_csv(out/"incertitude.csv",index=False)
    pd.DataFrame([vars(p) for p in PLANS.values()]).to_csv(out/"parametres.csv",index=False)
    meta.update(blocks=count,hold=hold,seed=SEED,mode=winner,fixed=fixed,ratings=ratings,
                plans=len(PLANS),pairs=len(TEAMS),checks=len(checks),simulations=len(frame),
                separate=len(separate),code=hashes(),seconds=round(time.perf_counter()-start_time,1))
    (out/"selection.json").write_text(json.dumps(meta,indent=2),encoding="utf-8")
    print("Choix fixé",fixed,"• choix pour la suite",winner,"•",meta["seconds"],"s")
    return meta
