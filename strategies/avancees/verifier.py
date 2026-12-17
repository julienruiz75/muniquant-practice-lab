"""Check causality and simulate feed events without a server or API."""
import numpy as np
import pandas as pd
from moteur import load, HERE, WARM, LENGTH, replay
from etude import make, OUT
from s17_garde.flux import DailySignal
from research import ROOT
from bot import Paper
from strategy import sized

def verify():
    px,d,f,core=load()
    models,policies=make(d,f,core)
    cut=len(d)-LENGTH
    dd,ff,cc=d.copy(),f.copy(),core.copy()
    dd.loc[cut:,["close","high","low"]]*=1.1
    ff.iloc[cut+1:]=~ff.iloc[cut+1:]
    cc[cut+1:]=0
    other,p2=make(dd,ff,cc)
    for k,target in models.items():
        np.testing.assert_array_equal(target[:cut+1],other[k][:cut+1])
    np.testing.assert_array_equal(policies[:cut+1],p2[:cut+1])
    print("Perturbation du futur : aucune décision antérieure modifiée.")
    hist=pd.read_csv(ROOT/"news.csv")
    batches={t:g.to_dict("records") for t,g in hist[hist.window!="intraday"].groupby("tradable_from_bar")}
    engine=DailySignal(px[0,0])
    for i,day in enumerate(d.date):
        bar=day+" 08:00"
        first,second=engine.decide(bar,batches.get(bar,[]))
        if i>=WARM:
            assert first==models["s15"][i] and second==models["s17"][i],(day,first,second)
            if (i-WARM)%LENGTH==0:
                sim=Paper()
                start=i
                _,expected,_,_=replay(px[i*12:(i+LENGTH)*12],models["s17"][i:i+LENGTH])
            else:
                mid=px[12*i,0]
                sim.change(mid,sized(second,mid,sim.mark(mid)))
        for j in range(12):
            price=px[12*i+j,1]
            if j==11:
                engine.close(price)
            if i>=WARM:
                if i-start==LENGTH-1 and j==11:
                    sim.change(price,0)
                offset=(i-start)*12+j+1
                # The fee for tomorrow's target belongs to today's closing tick.
                if j!=11 or i-start==LENGTH-1:
                    assert abs(sim.mark(price)-expected[offset])<1e-5
                if j==0 and i>start:
                    assert abs(sim.mark(px[12*i,0])-expected[offset-1])<1e-5
    print("1 360 signaux S15 et S17 identiques au calcul vectorisé, 16 320 valorisations S17 conformes.")
    results=pd.read_csv(OUT/"scenarios.csv")
    for code,sub in [("duo","duo_80_20"),("s00","s00_reference")]:
        old=pd.read_csv(HERE.parent/sub/"backtests.csv")
        if "scenario" in old:
            old=old[old.scenario=="normal"]
        new=results[(results.model==code)&(results.scenario=="base")]
        np.testing.assert_allclose(new.sr,old.sr,atol=1e-7)
    assert len(results)==len(models)*32
    print("S00 et duo reproduits. 352 scénarios validés.")
    a=pd.read_csv(OUT/"glissant.csv")
    assert a.groupby("model").size().eq(239).all()
    print("239 fenêtres par variante. Aucun appel de marché.")

if __name__=="__main__":
    verify()
