"""Contrôles du ZIP et variables à l'instant de décision, sans lecture du futur."""
from hashlib import sha256
import pandas as pd
import numpy as np
from moteur import N,SLOTS,following,load

def require(test,reason):
    if not test:
        raise ValueError(reason)

def audit(folder):
    h,b=load(folder)
    d=pd.read_csv(folder/'prices_daily.csv')
    n=pd.read_csv(folder/'news.csv')
    for f in (d,h,n):
        require(not f.isna().any().any(),"Valeur manquante")
    for f in (d,h):
        vals=f[['open','high','low','close','volume_lots']]
        require(np.isfinite(vals).all().all() and (f.low>0).all() and
                (f.low<=f[['open','close']].min(axis=1)).all() and
                (f.high>=f[['open','close']].max(axis=1)).all() and
                (f.volume_lots>=0).all() and (f.volume_lots%1==0).all(),"OHLC ou volume")
    dates=pd.to_datetime(h.timestamp)
    require((pd.to_datetime(h.bar_end)==dates+pd.Timedelta(hours=1)).all() and
            np.isfinite(h.avg_spread_usd).all() and (h.avg_spread_usd>=0).all(),"Fin de barre ou spread")
    agg=h.groupby(h.timestamp.str[:10]).agg(dict(open='first',high='max',low='min',close='last',volume_lots='sum'))
    require(agg.index.tolist()==d.date.tolist() and
            np.allclose(agg.to_numpy(),d[agg.columns].to_numpy(),rtol=0,atol=1e-8),"Incohérence journalier / horaire")
    for f,col in [(d,'date'),(h,'timestamp'),(n,'timestamp')]:
        wd=pd.to_datetime(f[col]).dt.dayofweek.map(dict(enumerate(['Mon','Tue','Wed','Thu','Fri'])))
        require((wd==f.weekday).all(),"Jour de semaine")
    ts=pd.to_datetime(n.timestamp)
    trad=pd.to_datetime(n.tradable_from_bar)
    require(n.strength.between(0,1).all() and set(zip(n.category,n.sentiment))<=SLOTS.keys(),"Annonce inconnue")
    require((n.window==np.select([ts.dt.hour<8,ts.dt.hour>=20],["pre_open","after_close"],default="intraday")).all(),"Fenêtre incorrecte")
    valid=dates.tolist()+[pd.Timestamp(following(h.timestamp.iloc[-1]))]
    idx=pd.DatetimeIndex(valid).searchsorted(ts,side='right')
    require((idx<len(valid)).all() and (pd.DatetimeIndex(valid)[idx]==trad).all(),"Heure de première utilisation")
    meta=dict(hours=len(h),days=len(d),news=len(n),usable=int(trad.isin(dates).sum()),
              headline_patterns=int(n.headline.nunique()),first=h.timestamp.iloc[0],last=h.timestamp.iloc[-1],
              hashes={name:sha256((folder/name).read_bytes()).hexdigest() for name in
                      ['prices_daily.csv','prices_hourly.csv','news.csv']})
    return h,b,meta

def predictors(h,b,X):
    # Agrégation par première heure tradable. L'intensité reste distincte
    # de la simple présence. Les nouvelles de dernière séance hors prix sont exclues.
    lookup=dict(zip(h.timestamp,range(len(h))))
    amt=np.zeros((len(h),3*N))
    cnt=np.zeros_like(amt)
    for stamp,batch in b.items():
        if stamp not in lookup:
            continue
        i=lookup[stamp]
        for e in batch:
            k={"pre_open":0,"after_close":1,"intraday":2}[e["window"]]*N+SLOTS[e["category"],e["sentiment"]]
            amt[i,k]+=float(e["strength"])
            cnt[i,k]+=1
    # Diagnostics uniquement. Au tick live OHLC et spread ne sont pas garantis.
    m=pd.DataFrame({'range':1e4*(h.high-h.low)/h.open,
                    'rejet':(h.close-h.low)/(h.high-h.low).replace(0,np.nan),
                    'spread':1e4*h.avg_spread_usd/h.close}).fillna(.5)
    extra=pd.concat([m,m.rolling(12,min_periods=1).mean(),m.rolling(60,min_periods=1).mean()],axis=1).shift(1).fillna(0)
    daily,hourly,ratio,z,sigma=X
    opens=np.arange(0,len(h),12)
    events=np.column_stack([cnt[opens,:2*N]>0,amt[opens,:2*N],cnt[opens,:2*N]])
    day=np.column_stack([daily[opens,:5],events,daily[opens,-4:],ratio[opens],z[opens],sigma[opens]])
    hour=np.column_stack([hourly,amt[:,2*N:],cnt[:,2*N:],ratio,z,sigma])
    full=np.column_stack([hour,extra.values])
    return events,day,hour,full
