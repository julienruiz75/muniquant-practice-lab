"""Validation intégralement locale, sélection calculée avant chaque bloc."""
from pathlib import Path
import argparse,hashlib,json
import numpy as np
import pandas as pd
from donnees import audit
from moteur import PRACTICE,ROOT,LENGTH
from v3 import learn,plan,VARIANTS
from competition import evaluate
from etude import uncertainty,SCENARIOS

def roundtrips(book):
    """Un épisode par signe de position. Répartir les inversions au prix payé."""
    holding=0
    cash=0.
    first=None
    rows=[]
    for k,_,qty,px,new,fee in book.fills:
        if holding and new*holding<=0:
            cash+=holding*px*25
            rows.append(dict(entree=first,sortie=k,sens="long" if holding>0 else "short",
                             heures=k-first,pnl_usd=cash))
            first=None
            cash=0.
            qty=new
        if not first and new:
            first=k
        cash-=qty*px*25
        holding=new
    if holding or len(rows)!=book.trades:
        raise ValueError("Nombre de trades incohérent")
    np.testing.assert_allclose(sum(r["pnl_usd"] for r in rows),book.cash-1e6,atol=.00001,rtol=0)
    return rows

def select(past):
    """Minimum de huit trades et stabilité sous stress sur 3 fenêtres passées."""
    if len(past)<2:
        return "regime",{}
    ratings={}
    for mode in VARIANTS:
        windows=[r[mode] for r in past[-3:]]
        if any(min(t["trades"] for t in group.values())<8 for group in windows):
            continue
        robust=np.array([min(t["sr_borne"] for t in group.values()) for group in windows])
        ratings[mode]=float(robust.mean()-.5*robust.std())
    return (max(ratings,key=ratings.get) if ratings and max(ratings.values())>0 else "cash"),ratings

def run(folder,out):
    h,b,meta=audit(folder)
    _,rows=learn(h,b)
    windows=list(reversed(range(len(h)-LENGTH,120*12-1,-LENGTH)))
    if not windows:
        raise ValueError("Il faut au moins 290 séances.")
    out.mkdir(exist_ok=True,parents=True)
    records,history,choices,paths=[],[],[],{}
    controls=[]
    episodes=[]
    control_paths={}
    for block,start in enumerate(windows,1):
        choice,ratings=select(history)
        choices.append(dict(bloc=block,mode=choice,**ratings))
        test=h.iloc[start:start+LENGTH]
        signals=rows[start:start+LENGTH]
        candidates={m:plan(signals,m) for m in VARIANTS}
        # Comparaisons sur la même stratégie, une seule source neutralisée.
        original=candidates["consensus_intra"]
        for variant,sub in [
                ("complet",signals),
                ("sans_news_jour",[dict(s,common_bp=0.) for s in signals]),
                ("sans_news_intra",[dict(s,pulse_bp=float(np.clip(s["market_bp"],-25,25))) for s in signals]),
                ("sans_retour_moyenne",[dict(s,price_bp=0.) for s in signals]),
                ("sans_filtre_vol",[dict(s,vol_ratio=1.) for s in signals]),
                ("sans_ajustement_intra",signals)]:
            p=plan(sub,"consensus" if variant=="sans_ajustement_intra" else "consensus_intra")
            stat,r,*_=evaluate(test.open,test.close,p)
            control_paths.setdefault(variant,[]).append(r)
            changed=int(np.sum(np.diff(p,prepend=0)!=np.diff(original,prepend=0)))
            controls.append(dict(bloc=block,version=variant,decisions_modifiees=changed,**stat))
        candidates["choix_passe"]=candidates.get(choice,np.zeros(LENGTH,dtype=int))
        results={}
        detail=pd.DataFrame(signals)
        for mode,position in candidates.items():
            results[mode]={}
            for setting,(fee,lag) in SCENARIOS.items():
                stat,r,eq,net,bot,book=evaluate(test.open,test.close,position,fee,lag)
                trades=roundtrips(book)
                stat["gagnants_pct"]=100*sum(x["pnl_usd"]>0 for x in trades)/len(trades) if trades else None
                results[mode][setting]=stat
                records.append(dict(bloc=block,date=test.timestamp.iloc[0][:10],mode=mode,scenario=setting,**stat))
                if setting=="normal":
                    episodes.extend(dict(bloc=block,mode=mode,**t) for t in trades)
                    paths.setdefault(mode,[]).append(r)
                    detail[mode+"_lots"]=net
                    detail[mode+"_equity"]=eq[1:]
        history.append(results)
        detail.to_csv(out/f"bloc_{block:02d}.csv.gz",index=False,compression={"method":"gzip","mtime":0})
    rec=pd.DataFrame(records)
    pd.DataFrame(episodes).to_csv(out/"trades.csv",index=False)
    selected,ratings=select(history)
    pd.DataFrame(choices+[dict(bloc="suivant",mode=selected,**ratings)]).to_csv(out/"selection.csv",index=False)
    rec.to_csv(out/"simulations.csv",index=False)
    # Les références déjà testées sont vérifiées par empreinte avant comparaison.
    old=ROOT/"resultats/validation"
    if (old/"audit.json").exists() and json.loads((old/"audit.json").read_text())["hashes"]==meta["hashes"]:
        for name in ("s17","reactif","mix_intra"):
            col=name+"_r"
            paths[name]=[pd.read_csv(old/f"trajectoire_{i:02d}.csv.gz",usecols=[col])[col].values
                         for i in range(1,len(windows)+1)]
    ci=[]
    for n in sorted(set([min(3,len(windows)),len(windows)])):
        subset={k:vv[-n:] for k,vv in paths.items()}
        for name in ("regime","rupture","s17","reactif","mix_intra","consensus"):
            if name in paths:
                ci.append(uncertainty(subset,name,5))
    pd.concat(ci).to_csv(out/"ecarts.csv",index=False)
    pd.DataFrame(controls).to_csv(out/"contributions.csv",index=False)
    paired=[]
    for n in sorted(set([min(3,len(windows)),len(windows)])):
        for length in (5,10):
            paired.append(uncertainty({k:x[-n:] for k,x in control_paths.items()},"complet",length))
    pd.concat(paired).to_csv(out/"contributions_ic.csv",index=False)
    mean=[]
    for n in sorted(set([min(3,len(windows)),len(windows)])):
        for mode,f in rec[rec.bloc>len(windows)-n].groupby("mode"):
            g=f[f.scenario=="normal"]
            mean.append(dict(mode=mode,blocs=n,sr=g.sr.mean(),stress=f[f.scenario=="stress"].sr.mean(),
                gain=g.net_pct.mean(),pire_dd=g.dd_pct.max(),minimum_trades=g.trades.min(),
                cout=g.fees.mean(),intra=g.intraday.mean(),minimum_sr=g.sr.min(),points_exemple=g.pts_exemple.mean()))
    avg=pd.DataFrame(mean)
    avg.to_csv(out/"comparaison.csv",index=False)
    print(avg.round(3).to_string(index=False))
    print("Candidat après historique",selected)
    meta.update(variants=VARIANTS,mode=selected,ratings=ratings,
                hashes_code={k:hashlib.sha256((ROOT/k).read_bytes()).hexdigest() for k in
                             ("v3.py","competition.py","validation_v3.py","moteur.py","donnees.py")})
    (out/"selection.json").write_text(json.dumps(meta,indent=2),encoding="utf-8")
    return meta

if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--data",type=Path,default=PRACTICE)
    cli.add_argument("--out",type=Path)
    opt=cli.parse_args()
    if not opt.out and opt.data.resolve()!=PRACTICE.resolve():
        cli.error("Préciser --out pour ne pas écraser le Practice")
    run(opt.data,opt.out or ROOT/"resultats/v3")
