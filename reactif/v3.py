"""V3 · apprentissage causal, un seul chemin de calcul en historique et en flux."""
from collections import deque
from datetime import datetime
import math
import numpy as np
from moteur import events,following,N,CATS,LOT,CAPITAL,LENGTH

VARIANTS=("prix","annonces","jour_v3","regime","horaire","prudent","rupture","rupture_intra",
          "consensus","consensus_intra")
LABELS=[f"{window} {c} {sign}" for window in ("pre_open","after_close")
        for c in CATS for sign in ("negative","positive")]

class Moments:
    """Régressions marginales en ligne avec demi-vie et pénalisation."""
    def __init__(self,width,half):
        self.decay=2**(-1/half)
        self.n=self.y=self.yy=0.
        self.x=np.zeros(width)
        self.xx=self.x.copy()
        self.xy=self.x.copy()

    def update(self,x,y):
        a=self.decay
        self.n=a*self.n+1
        self.x=a*self.x+x
        self.xx=a*self.xx+x*x
        self.xy=a*self.xy+x*y
        self.y=a*self.y+y
        self.yy=a*self.yy+y*y

    def effects(self,x):
        n=max(1.,self.n)
        avg=self.x/n
        var=np.maximum(0.,self.xx-self.x*avg)
        cov=self.xy-avg*self.y
        noise=max(30.,math.sqrt(max(0.,self.yy/n-(self.y/n)**2)))
        scale=np.sqrt(var+1.)
        t=cov/(noise*scale)
        beta=cov/(var+4)
        return (x-avg)*beta,t,var,noise

def sparse(table,x):
    effect,t,ss,sd=table.effects(x)
    allowed=(ss>=3)&(np.abs(t)>1.65)
    rel=np.where(allowed,np.clip((np.abs(t)-1.65)/1.65,0,1),0)
    strength=effect*rel
    j=int(np.argmax(rel*np.abs(t)))
    return float(np.sum(strength)/max(1.,np.sqrt(rel@rel))),j,float(t[j]),sd

class AdaptiveDay:
    def __init__(self):
        self.local=[Moments(2*N,110) for _ in range(5)]
        self.pooled=Moments(2*N,400)
        self.weights=np.tile(np.array([.40,.30,.30]),(5,1))
        self.logs=deque(maxlen=240)
        self.sigma=140.**2
        self.pending=None
        self.rev=Moments(1,360)
        self.active=np.full((5,2*N),.5)

    def start(self,stamp,mid,v,available):
        if self.pending is not None:
            raise ValueError("Clôture quotidienne manquante")
        j=datetime.fromisoformat(stamp).weekday()
        flags=v[1:].ravel()
        local,k,t,sd=sparse(self.local[j],flags)
        pooled,_,_,_=sparse(self.pooled,flags)
        if not available:
            local=pooled=0.
        # Trois experts événementiels, le troisième s'abstient.
        views=np.clip([local,.5*local+.5*pooled,0.],-250.,250.)
        blend=self.weights[j]@views
        levels=np.array(self.logs)
        z=0.
        if len(levels)>=40:
            z=np.mean([(math.log(mid)-levels[-w:].mean())/max(.012,levels[-w:].std())
                       for w in (60,120,240)])
        z=float(np.clip(z,-2.5,2.5))
        eff,_,_,_=self.rev.effects(np.array([z]))
        price=float(np.clip(.55*eff[0]-6*z,-42,42))
        news=.78*blend+.22*pooled
        # Pour chaque famille présente/absente, comparer le modèle historique
        # au scénario où son effet disparaît. Seules les associations massives
        # passent par le filtre à deux états, les autres sont mutualisées.
        e,stat,ss,_=self.local[j].effects(flags)
        g,gs,gv,_=self.pooled.effects(flags)
        major=(abs(stat)>4)&(ss>4)
        shared=np.clip((abs(gs)-2)/2,0,1)*np.clip((np.sign(gs)*stat+.5)/2,0,1)
        minor=float(np.sum(np.where(major,0,g*shared)))
        strong=float(np.sum(np.where(major,e*self.active[j],0)))
        filtered=strong+minor if available else 0.
        # Isoler un signal transversal confirmé plusieurs jours de semaine.
        # Une association jadis massive mais aujourd'hui faible doit laisser
        # la place aux signaux plus diffus. Aucune catégorie codée en dur.
        stats=np.stack([m.effects(flags)[1] for m in self.local])
        sign=np.sign(gs)
        support=(stats*sign>1.).sum(axis=0)
        rank=np.where((support>=2)&(abs(gs)>=2.25)&(gv>20),abs(gs)*support,0.)
        common=int(rank.argmax())
        broad=0.
        if rank[common]>0 and stat[common]*sign[common]>.8:
            broad=np.clip(.5*g[common]+.5*e[common],-65.,65.)
        reliable=major&(self.active[j]>.80)
        signal=float(e[np.argmax(abs(stat)*reliable)]) if reliable.any() else float(broad)
        if not available:
            signal=0.
        self.pending=(j,flags,mid,views,available,z,price,e)
        return dict(price_bp=price,events_bp=float(news),static_bp=float(.8*local+.2*pooled),
                    weight_off=float(self.weights[j,2]),dominant=LABELS[k] if abs(t)>1.65 and available else "",
                    sigma_day=float(math.sqrt(self.sigma)),news_available=bool(available),
                    filtered_bp=float(filtered),active_main=float(self.active[j,k]),
                    common_bp=signal,common=LABELS[common] if rank[common]>0 else "")

    def close(self,mid):
        j,flags,m,views,available,z,price,e=self.pending
        y=np.clip(10000*math.log(mid/m),-480.,480.)
        if available:
            # La masse redistribuée évite d'éliminer définitivement un expert.
            likelihood=np.exp(-.5*((y-price-views)/max(80.,math.sqrt(self.sigma)))**2)
            post=likelihood*self.weights[j]
            self.weights[j]=.955*post/post.sum()+.045/3
            prior=self.active[j]
            odds=prior/(1-prior)*np.exp(np.clip(((y-price)*e-.5*e**2)/max(self.sigma,90**2),-9,9))
            self.active[j]=.01+.98*odds/(1+odds)
            self.local[j].update(flags,y)
            self.pooled.update(flags,y)
        self.rev.update(np.array([z]),y)
        self.sigma=.94*self.sigma+.06*y*y
        self.logs.append(math.log(mid))
        self.pending=None

class Signal:
    """Une prévision est émise à l'ouverture. La mise à jour attend la clôture."""
    def __init__(self):
        self.daily=AdaptiveDay()
        self.slow=self.fast=40.**2
        self.returns=deque(maxlen=36)
        self.volumes=[deque(maxlen=50) for _ in range(12)]
        self.vol_z=0.
        self.hour=Moments(N+6,4800)
        self.delay=deque()
        self.expected=None
        self.current=None
        self.prev=None

    def open(self,stamp,mid,batch):
        if self.current is not None or (self.expected and stamp!=self.expected):
            raise ValueError("Ordre temporel invalide")
        if not math.isfinite(mid) or mid<=0 or (self.prev and abs(mid-self.prev)>1e-7):
            raise ValueError("Ouverture incohérente")
        k=int(stamp[11:13])-8
        if not 0<=k<12 or datetime.fromisoformat(stamp).weekday()>4:
            raise ValueError("Hors séance")
        usable=[n for n in batch if n.get("timestamp") and n.get("timestamp")<stamp
                and n.get("tradable_from_bar")==stamp]
        v=events(stamp,usable)
        if k==0:
            self.daily_view=self.daily.start(stamp,mid,v,any(e.get("window")=="pre_open" for e in usable))
        sigma=math.sqrt(max(25,self.slow))
        ratio=math.sqrt(max(1,self.fast))/sigma
        past=list(self.returns)
        moment=[sum(past[-w:])/(sigma*math.sqrt(w)) for w in (1,3,12)]
        x=np.r_[v[0] if k else np.zeros(N),moment,self.vol_z,
                self.vol_z*moment[0],(ratio-1)*moment[0]]
        if k<=9:
            self.delay.append((x,mid))
        e,t,ss,_=self.hour.effects(x)
        # Seuil de crédibilité + rétrécissement sur les variables corrélées.
        value=e*np.clip((abs(t)-1)/2,0,1)*(ss>20)
        pulse=np.clip(value[:N].sum()+.35*value[N:].sum(),-25.,25.)
        self.current=(stamp,k,mid)
        return dict(self.daily_view,stamp=stamp,mid=mid,hour=k,vol_ratio=ratio,volume_z=self.vol_z,
                    pulse_bp=float(pulse),news_count=len(usable),impulse_news_bp=float(value[:N].sum()),
                    market_bp=float(.35*value[N:].sum()))

    def close(self,mid,volume):
        if not self.current or not math.isfinite(mid) or mid<=0:
            raise ValueError("Clôture incohérente")
        stamp,k,p=self.current
        ret=10000*math.log(mid/p)
        self.slow=.988*self.slow+.012*ret*ret
        self.fast=.80*self.fast+.20*ret*ret
        self.returns.append(ret)
        self.vol_z=0.
        if volume is not None and math.isfinite(float(volume)) and float(volume)>=0:
            buf=self.volumes[k]
            lv=math.log1p(float(volume))
            if len(buf)>=10:
                self.vol_z=float(np.clip((lv-np.mean(buf))/max(.25,np.std(buf)),-3,3))
            buf.append(lv)
        if k>=2:
            x,start=self.delay.popleft()
            self.hour.update(x,np.clip(10000*math.log(mid/start),-240,240))
        if k==11:
            self.daily.close(mid)
        self.expected=following(stamp)
        self.prev=mid
        self.current=None

def learn(h,batches,collect=True):
    model=Signal()
    rows=[]
    for r in h.itertuples(index=False):
        result=model.open(r.timestamp,r.open,batches.get(r.timestamp,()))
        if collect:
            rows.append(result)
        model.close(r.close,r.volume_lots)
    return model,rows

def decision(row,old,mode,remaining,capital=CAPITAL):
    """Décision en lots. Coût exprimé en pb par lot, avec zone d'inaction."""
    if mode not in VARIANTS:
        raise ValueError(mode)
    k=row["hour"]
    intra=mode in ("horaire","prudent","rupture_intra","consensus_intra")
    ratio=row["vol_ratio"]
    if k and not intra:
        return old,"maintien"
    if remaining<=0 or capital<=.96*CAPITAL:
        return 0,"limite"
    if intra and ratio>=2.2:
        return 0,"choc"
    news=row["static_bp"] if mode=="jour_v3" else row["events_bp"]
    if mode.startswith("rupture"):
        news=row["filtered_bp"]
    price=row["price_bp"]
    if mode.startswith("consensus"):
        news=row["common_bp"]
        price*=1.35
    if mode=="prix":
        news=0.
    if mode=="annonces":
        price=0.
    days=(12-k)/12
    score=(price+news)*days
    pulse=row["pulse_bp"] if intra else 0.
    score+=pulse*min(1.,(12-k)/3)
    risk=max(.45,min(2.4,(row["sigma_day"]/140)**2))
    if intra:
        risk*=max(1.,min(2.2,ratio**2))
    cap=min(2,int(.20*min(CAPITAL,capital)/(LOT*row["mid"]*1.00025)))
    if intra and ratio>=1.55:
        cap=min(cap,1)
    if mode in ("prudent","consensus_intra") and k and abs(pulse)<5 and ratio<1.55:
        return max(-cap,min(cap,old)),"filtre"
    def utility(q):
        return q*score-5*risk*days*q*q-4*abs(q-old)-(2.5*abs(q) if remaining==1 else 0.)
    want=max(range(-cap,cap+1),key=lambda q:(utility(q),-abs(q-old),-abs(q)))
    return int(want),"maintien" if want==old else ("intrajour" if k else "ouverture")

def plan(rows,mode):
    if len(rows)!=LENGTH:
        raise ValueError("Fenêtre de 170 jours requise")
    result=[0]
    for i in range(1,len(rows)):
        result.append(decision(rows[i],result[-1],mode,len(rows)-i)[0])
    return np.array(result,dtype=int)
