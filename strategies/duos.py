"""Two-strategy netting study. Never add PnL series in lieu of trading the net lots."""
from itertools import combinations
import numpy as np
import pandas as pd
from marche import load, replay, WARM, LENGTH, FEE, BLOCKS
from comparer import OUT


def mix(a, b, weight):
    # Integer numerator makes weights such as 0.3 deterministic on half lots.
    return np.rint((weight*a+(10-weight)*b)/10).astype(int)


def run():
    px,d,_,_ = load()
    votes=pd.read_csv(OUT/"cibles.csv",index_col=0)
    assert np.array_equal(votes.index,d.date.iloc[WARM:])
    rows=[]
    for a,b in combinations(votes.columns,2):
        for weight in range(11):
            lots=mix(votes[a].to_numpy(),votes[b].to_numpy(),weight)
            stats=[]
            stress=[]
            for j in range(BLOCKS):
                k=WARM+j*LENGTH
                prices=px[12*k:12*(k+LENGTH)]
                q=lots[j*LENGTH:(j+1)*LENGTH]
                stats.append(replay(prices,q)[0])
                if j>=BLOCKS-3:
                    stress.append(replay(prices,q,2*FEE,1)[0]["sr"])
            df=pd.DataFrame(stats)
            rows.append(dict(a=a,b=b,weight_a=weight*10,median=df.sr.median(),
                             recent=df.sr.tail(3).mean(),stress=np.mean(stress),
                             worst_dd=df.drawdown_pct.max(),minimum=df.completed.min(),
                             last=df.sr.iloc[-1],last_pct=df.return_pct.iloc[-1],
                             positive=(df.return_pct>0).sum()))
    result=pd.DataFrame(rows)
    result.to_csv(OUT/"duos.csv",index=False,float_format="%.8f")
    q=result.query("0<weight_a<100 and minimum>=8 and stress>0")
    print(q.nlargest(3,"median").round(3).to_string(index=False))
    print(q.nlargest(3,"recent").round(3).to_string(index=False))

if __name__=="__main__":
    run()
