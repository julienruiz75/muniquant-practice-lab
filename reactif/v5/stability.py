"""Décalage des bornes de session après choix des finalistes. Diagnostic exploratoire."""
import numpy as np
import pandas as pd
from moteur import LENGTH
from .plans import PLANS,schedule
from .ledger import matrix


def compare_dates(h,rows,ranking,fixed,winner,hold,out):
    shortlist = ["duo","rotation","structure_intra",fixed,winner]
    for period in ("construction","controle","ensemble"):
        part = ranking[(ranking.period==period)&ranking.valid]
        for kind in ("solo","team","overlay","budget"):
            candidates = part[part.kind==kind]
            if len(candidates):
                shortlist.append(candidates.nlargest(1,"sr").iloc[0]["mode"])
    keys = list(dict.fromkeys(k for k in shortlist if k in PLANS))
    records = []
    # Même passé disponible pour les indicateurs, mais positions à plat au début du bloc.
    for weeks in range(17):
        end = len(h)-weeks*60
        for offset in range(hold):
            stop = end-offset*LENGTH
            start = stop-LENGTH
            if start < 120*12:
                raise ValueError("Échauffement insuffisant")
            op,cl = h.open.iloc[start:stop].to_numpy(),h.close.iloc[start:stop].to_numpy()
            view = rows[start:stop]
            t = np.stack([schedule(view,PLANS[k])[0] for k in keys])
            for case,fee,lag in (("standard",2.5,0),("stress",5.,1)):
                stats,_,_ = matrix(op,cl,t,fee,lag)
                f = pd.DataFrame(stats)
                f["mode"],f["scenario"],f["weeks"],f["offset"] = keys,case,weeks,offset
                records.append(f)
    all_windows = pd.concat(records,ignore_index=True)
    by_date = all_windows.groupby(["scenario","weeks","mode"]).sr.mean().unstack()
    baseline = ranking[ranking.period=="controle"].set_index("mode")
    np.testing.assert_allclose(by_date.loc[("standard",0),keys],baseline.loc[keys,"sr"],atol=1e-8)
    agg = []
    for case in ("standard","stress"):
        tab = by_date.loc[case]
        for m in keys:
            v = tab[m]
            agg.append(dict(mode=m,scenario=case,median=v.median(),low=v.min(),high=v.max(),
                            ahead=int((v>tab.duo+1e-8).sum()),shifts=len(v)))
    all_windows.to_csv(out/"decalages.csv",index=False)
    pd.DataFrame(agg).to_csv(out/"stabilite.csv",index=False)
    return len(all_windows)
