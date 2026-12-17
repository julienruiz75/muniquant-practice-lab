"""Reproduce the 80/20 candidate from raw events and the rolling study."""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from modele import target
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from marche import load, WARM, LENGTH, replay, FEE
from comparer import paired_boot, OUT
from duos import mix


def run():
    px,d,_,_=load()
    n=pd.read_csv(HERE.parents[1]/"muniquant_qualifier_history"/"news.csv")
    news={t:g.to_dict("records") for t,g in n[n.window=="pre_open"].groupby("tradable_from_bar")}
    data=pd.read_csv(OUT/"cibles.csv")
    signals=mix(data.s00.values,data.s01.values,8)
    hist=d.close.tolist()
    for i in range(WARM,len(d)):
        bar=d.date.iat[i]+" 08:00"
        decision=target(hist[:i],d.weekday.iat[i],bar,news.get(bar,[]),1e6)
        # Compare after the same size cap, independently of account PnL.
        from strategy import sized
        assert decision==sized(int(signals[i-WARM]),hist[i-1],1e6),bar
    rows,series=[],[]
    for i in range(0,len(data)-LENGTH+1,5):
        prices=px[12*(WARM+i):12*(WARM+i+LENGTH)]
        sig=signals[i:i+LENGTH]
        stats,eq,ret,pos=replay(prices,sig)
        rows.append(dict(start=data.date.iat[i],**stats))
        if i%LENGTH==0:
            baseline=replay(prices,data.s00.values[i:i+LENGTH])[2]
            series.append(pd.DataFrame(dict(s00=baseline,duo=ret)))
        if i==len(data)-LENGTH:
            pd.DataFrame(dict(equity=eq[1:],next_lots=pos,hourly_return=ret)).to_csv(HERE/"rejeu.csv",index=False)
    df=pd.DataFrame(rows)
    df.to_csv(HERE/"glissant.csv",index=False)
    df.iloc[::34].to_csv(HERE/"backtests.csv",index=False)
    delta=paired_boot(series)
    delta.to_csv(HERE/"ecart_reference.csv")
    print("Cibles vérifiées",len(signals))
    print(df.iloc[::34].round(3).to_string(index=False))
    print("Pertes",sum(df.return_pct<0),"sur",len(df))
    print(delta.round(3))

if __name__=="__main__":
    run()
