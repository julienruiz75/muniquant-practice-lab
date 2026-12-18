"""Experts causaux. Le modèle statistique se calibre avant chaque fenêtre.
Aucun des experts ne dispose d'un client HTTP ou d'une méthode d'ordre.
"""
from datetime import datetime
import os
os.environ.setdefault("LOKY_MAX_CPU_COUNT","1")
import math
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.neural_network import MLPRegressor
from threadpoolctl import threadpool_limits
from moteur import events,N
from v3 import Signal,LABELS

SEED=8173

def seasonality(daily,stamp,mid,batch):
    """Sépare l'événement récurrent du signal spécifique à un jour de semaine."""
    k=datetime.fromisoformat(stamp).weekday()
    e=events(stamp,batch)
    flags=e[1:].ravel()
    x=daily.pooled
    local=daily.local[k]
    cross=np.stack([m.effects(flags)[1] for m in daily.local])
    g,gt,gv,_=x.effects(flags)
    l,lt,lv,_=local.effects(flags)
    sign=np.sign(gt)
    # Utiliser la cohérence du signe entre jours plutôt que le meilleur jour isolé.
    agreement=np.clip(sign*cross,-1.5,1.5).sum(axis=0)
    rank=agreement*np.minimum(abs(gt),5.)*(gv>12)*(abs(gt)>2.)
    j=int(rank.argmax())
    broad=0.
    key=""
    # Estimation complémentaire pour l'allocation adaptative. Le signe et
    # les jours d'activité viennent des observations déjà clôturées.
    recurrent=rank[j]>3 and lt[j]*sign[j]>.65
    effect=float(np.clip(.5*(g[j]+l[j]),-100,100)) if recurrent else 0.
    recurring_key=LABELS[j] if recurrent else ""
    if rank[j]>3 and lt[j]*sign[j]>.65:
        # Amplitude bornée. Une absence n'est utilisée que sur un lot complet.
        p=x.x[j]/max(1.,x.n)
        broad=float(np.clip((flags[j]-p)*sign[j]*60,-45,45))
        key=LABELS[j]
    # Un effet très local et stable a priorité, sous contrôle du filtre actif.
    strength=abs(lt)*(lv>3)*(daily.active[k]>.85)
    j=int(strength.argmax())
    specialist=bool(strength[j]>=4.)
    if specialist:
        broad=float(np.clip(l[j],-100,100))
        key=LABELS[j]
        effect,recurring_key=broad,key
    if not any(n.get("window")=="pre_open" and n.get("tradable_from_bar")==stamp
               and n.get("timestamp","")<stamp for n in batch):
        broad=0.
        key=""
        specialist=False
        effect,recurring_key=0.,""
    active_days=int(np.sum(np.any((abs(cross)>=4.)&(daily.active>.85),axis=1)))
    logs=np.array(daily.logs)
    z=[]
    for w in (20,60,120,180):
        recent=logs[-w:]
        z.append(np.clip((math.log(mid)-recent.mean())/max(.014,recent.std()),-3,3) if len(recent)>=20 else 0.)
    anchor=-14*float(np.median(z[1:]))
    robust=[]
    for window in (40,80,160):
        if len(logs)>=window:
            low,median,high=np.quantile(logs[-window:],[.25,.5,.75])
            robust.append(1.349*(median-math.log(mid))/max(.018,high-low))
    tilt=-.7*float(np.mean(z[1:]))+.3*math.tanh(float(np.median(robust)) if robust else 0.)
    # Aucun identifiant arbitraire, aucune donnée future, aucun spread historique.
    cal=np.eye(5)[k]
    interactions=np.outer(cal,flags).ravel()
    features=np.concatenate([cal,flags,np.minimum(e[0],2.),interactions,z,
                             [math.sqrt(daily.sigma)/140,broad/70,anchor/40]])
    return features,dict(calendar_bp=broad,anchor_bp=anchor,event=key,
                         effect_bp=effect,recurring_key=recurring_key,tilt=tilt,
                         specialist=specialist,active_days=active_days)

class Learners:
    """Régression régularisée, arbres boostés, trois réseaux à initialisations distinctes."""
    def fit(self,X,y):
        if len(X)!=len(y) or len(y)<100 or not np.isfinite(X).all() or not np.isfinite(y).all():
            raise ValueError("Échantillon d'entraînement invalide")
        with threadpool_limits(limits=1):
            y=np.clip(y,-420,420)
            w=np.exp2(np.arange(1-len(X),1)/420.)
            self.mu=np.average(X,axis=0,weights=w)
            self.sd=np.maximum(X.std(axis=0),.32)
            A=(X-self.mu)/self.sd
            self.beta=np.linalg.solve((A.T*w)@A+np.eye(A.shape[1])*600,(A.T*w)@y)
            self.tree=HistGradientBoostingRegressor(max_iter=70,learning_rate=.045,
                max_leaf_nodes=6,min_samples_leaf=max(10,len(X)//55),
                l2_regularization=30,early_stopping=False,random_state=SEED)
            self.tree.fit(X,y,sample_weight=w)
            self.nets=[]
            for seed in range(3):
                net=MLPRegressor(hidden_layer_sizes=(16,),activation="tanh",
                    solver="adam",alpha=5.,batch_size=96,learning_rate_init=.005,
                    random_state=SEED+seed,early_stopping=False,max_iter=200,
                    n_iter_no_change=10,tol=.001)
                net.fit(A,y/140,sample_weight=w)
                self.nets.append(net)
        return self

    def predict(self,X):
        with threadpool_limits(limits=1):
            A=(X-self.mu)/self.sd
            lin=A@self.beta
            mlp=np.mean([m.predict(A) for m in self.nets],axis=0)*140
            tree=self.tree.predict(X)
            return np.clip(np.column_stack([lin,tree,mlp]),-160,160)

def attach(row,p):
    return dict(row,ridge_bp=float(p[0]),boost_bp=float(p[1]),mlp_bp=float(p[2]))

class DeskSignal(Signal):
    """Les experts rapides réagissent en séance. Les modèles journaliers sont figés."""
    def __init__(self):
        super().__init__()
        self.learners=None
        self.last_features=None
        self.extra={}
        self.pred=None

    def open(self,stamp,mid,batch):
        if stamp.endswith(" 08:00"):
            self.last_features,self.extra=seasonality(self.daily,stamp,mid,batch)
            if self.learners is not None:
                self.pred=self.learners.predict(self.last_features[None,:])[0]
        row=super().open(stamp,mid,batch)
        row.update(self.extra)
        return row if self.pred is None else attach(row,self.pred)

def historical(h,batches,collect=True):
    model=DeskSignal()
    rows=[]
    X=[]
    for x in h.itertuples(index=False):
        row=model.open(x.timestamp,x.open,batches.get(x.timestamp,()))
        if row["hour"]==0:
            X.append(model.last_features)
        if collect:
            rows.append(row)
        model.close(x.close,x.volume_lots)
    y=10000*np.log(h.close.to_numpy()[11::12]/h.open.to_numpy()[::12])
    return model,rows,np.array(X),y

def fit_live(h,batches):
    model,_,X,y=historical(h,batches,False)
    model.learners=Learners().fit(X,y)
    return model

def fold(rows,X,y,start,stop):
    if start%12 or stop%12 or start>=stop or stop>len(rows):
        raise ValueError("Frontières de journées requises")
    a,b=start//12,stop//12
    learner=Learners().fit(X[:a],y[:a])
    preds=learner.predict(X[a:b])
    return [attach(row,preds[j//12]) for j,row in enumerate(rows[start:stop])]
