"""Validation chronologique. Par défaut, huit fenêtres sur les données du Practice."""
import argparse
from moteur import (np,pd,Path,PRACTICE,ROOT,LENGTH,CAPITAL,LOT,Book,Forecast,design,load,target)

def practice_targets(h,batches):
    """Rejoue le code de décision original sans importer le lanceur d'ordres."""
    import sys
    sys.path[:0]=[str(PRACTICE.parent),str(PRACTICE)]
    from strategies.avancees.s17_garde.flux import DailySignal
    engine=DailySignal(h.open.iloc[0])
    pos=[]
    for k in range(0,len(h),12):
        stamp=h.timestamp.iloc[k]
        _,lots=engine.decide(stamp,batches.get(stamp,[]))
        pos.extend([lots]*12)
        engine.close(h.close.iloc[k+11])
    return pos

def replay(h,signals,mode,fee=2.5,delay=0,base=None):
    b=Book(fee)
    requested=0
    pending=[0]*delay
    values=[]
    lots=[]
    for j,(p,signal) in enumerate(zip(h.open,signals)):
        b.halt |= b.mark(p)<=.96*CAPITAL
        if mode in ("s17","s17_filtre"):
            if j%12==0:
                cap=int(.2*b.mark(p)/(LOT*p*1.00025))
                requested=0 if j==0 else max(-cap,min(cap,base[j]))
            elif mode=="s17_filtre" and requested:
                _,news,market,vol,volume,_,_=signal
                adverse=(news+market)*np.sign(requested)<-2.5
                if vol>2 or (adverse and (vol>1.3 or volume>1.5)):
                    requested=0
                elif vol>1.5 or (adverse and news*np.sign(requested)<-.3):
                    requested=int(np.sign(requested))
        elif mode not in ("jour","socle") or j%12==0:
            requested,_=target(signal,requested,p,b.mark(p),mode)
        # Impossible de remplir au prix d'ouverture historique de la première barre.
        if j==0 or b.halt:
            requested=0
        pending.append(requested)
        want=pending.pop(0)
        if b.halt:
            want=0
        b.change(p,want)
        lots.append(want)
        values.append(b.mark(p))
    b.change(h.close.iloc[-1],0)
    eq=np.array([CAPITAL]+values[1:]+[b.cash])
    r=np.diff(eq)/eq[:-1]
    sr=np.mean(r)/np.std(r,ddof=1)*np.sqrt(252*12) if np.std(r)>0 else 0
    intraday=(np.arange(len(lots))%12!=0)
    stats=dict(sharpe=sr,net_pct=(eq[-1]/CAPITAL-1)*100,
               dd_pct=100*(1-eq/np.maximum.accumulate(eq)).max(),
               completed=b.trades,fees_usd=b.fees,halted=b.halt,
               intraday_changes=sum(intraday & (np.diff([0]+lots)!=0)),
               long_pct=100*np.mean(np.array(lots)>0),short_pct=100*np.mean(np.array(lots)<0))
    return stats,eq,lots

def run(folder,out):
    h,batches=load(folder)
    X,_=design(h,batches)
    practice=folder.resolve()==PRACTICE.resolve()
    base=practice_targets(h,batches) if practice else None
    rows=[]
    out.mkdir(exist_ok=True,parents=True)
    windows=list(reversed(range(len(h)-LENGTH,120*12-1,-LENGTH)))
    if not windows:
        raise ValueError("Il faut 290 jours pour une fenêtre de validation")
    for start in windows:
        stop=start+LENGTH
        test=h.iloc[start:stop]
        pred=Forecast(X,h,start).predict(tuple(a[start:stop] for a in X))
        signals=list(zip(*pred))
        details=pd.DataFrame(dict(timestamp=test.timestamp.values,mid=test.open.values,
                           day_bp=pred[0],news_bp=pred[1],market_bp=pred[2],
                           vol_ratio=pred[3],volume_z=pred[4],slow_vol_bp=pred[5],focus_bp=pred[6]))
        variants=[('jour',2.5,0),('sans_news_intra',2.5,0),('sans_risque_intra',2.5,0),
                            ('reactif',2.5,0),('reactif',5.,1),('socle',2.5,0),
                            ('selectif',2.5,0),('selectif',5.,1)]
        if practice:
            variants.extend([('s17',2.5,0),('s17_filtre',2.5,0),('s17_filtre',5.,1),('s17',5.,1)])
        for mode,fee,lag in variants:
            label=mode if not lag else mode+"_stress"
            stats,eq,lots=replay(test,signals,mode,fee,lag,base[start:stop] if practice else None)
            rows.append(dict(start=test.timestamp.iloc[0][:10],model=label,**stats))
            details[label+'_lots']=lots
            details[label+'_equity_close']=eq[1:]
        if stop==len(h):
            details.to_csv(out/"dernier_bloc.csv",index=False)
    res=pd.DataFrame(rows)
    if practice:
        ref=pd.read_csv(PRACTICE.parent/"strategies/avancees/s17_garde/backtests.csv")
        ref=ref[ref.scenario=='base'].rename(columns={'sr':'sharpe','return_pct':'net_pct','drawdown_pct':'dd_pct'})
        assert list(ref.start)==[h.timestamp.iloc[k][:10] for k in windows]
        np.testing.assert_allclose(res.query("model=='s17'").sharpe,ref.sharpe,atol=1e-7)
        np.testing.assert_allclose(res.query("model=='s17'").net_pct,ref.net_pct,atol=1e-7)
    res.to_csv(out/"blocs.csv",index=False)
    recent=res[res.start>=h.timestamp.iloc[windows[-min(3,len(windows))]][:10]]
    print('Moyennes récentes\n',recent.groupby('model').mean(numeric_only=True).round(3).to_string())
    print(res.pivot(index='start',columns='model',values='sharpe').round(3).to_string())
    return res

if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--data",type=Path,default=PRACTICE)
    cli.add_argument("--out",type=Path)
    a=cli.parse_args()
    run(a.data,a.out or ROOT/"resultats"/("practice" if a.data.resolve()==PRACTICE.resolve() else a.data.resolve().parent.name))
