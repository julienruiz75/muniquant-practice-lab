"""Generate all report figures offline from the exported replays."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
import numpy as np
import pandas as pd
from research import OUT, ROOT
NAVY="#153456"
TEAL="#007F76"
RED="#BA4537"
GOLD="#C88012"
GREY="#647B92"
LIGHT="#D8E9E9"
FIG=OUT.parent/"graphiques"
plt.rcParams.update({"font.size":10,"text.color":NAVY,"axes.labelcolor":NAVY,"axes.edgecolor":"#dce4ec",
    "xtick.color":GREY,"ytick.color":GREY,"axes.spines.top":False,"axes.spines.right":False,
    "axes.spines.left":False,"axes.titleweight":"bold","axes.titlelocation":"left","axes.titlepad":10,
    "xtick.major.size":0,"ytick.major.size":0,"axes.axisbelow":True,"font.family":"DejaVu Sans"})

def save(fig,key):
    fig.savefig(FIG/(key+".png"),dpi=155,bbox_inches="tight",pad_inches=.16)
    plt.close(fig)

def pair():
    fig,axes=plt.subplots(2,1,figsize=(11,4.8),height_ratios=[2,1],layout="constrained")
    for a in axes:
        a.grid(axis="y",color="#E7EDF2")
        a.margins(x=.005)
    return fig,*axes

def charts():
    FIG.mkdir(exist_ok=True)
    daily=pd.read_csv(ROOT/"prices_daily.csv",parse_dates=["date"])
    news=pd.read_csv(ROOT/"news.csv")
    p=pd.read_csv(ROOT/"prices_hourly.csv")
    w=pd.read_csv(OUT/"windows.csv")
    fig,a,b=pair()
    a.plot(daily.date,daily.close,color=NAVY,lw=1.05)
    a.plot(daily.date,daily.close.rolling(120).mean(),color=GOLD,lw=2,label="Moyenne sur 120 séances")
    a.set_title("Cours de clôture  ·  USD par tonne")
    a.legend(frameon=False,loc="upper right")
    b.fill_between(daily.date,daily.close.pct_change().rolling(20).std()*100,color=TEAL,alpha=.85)
    b.set_title("Volatilité quotidienne sur 20 séances  ·  %")
    save(fig,"marche")
    fig,(a,b)=plt.subplots(1,2,figsize=(11,3.8),layout="constrained")
    counts=news.category.value_counts().sort_values()
    a.barh(counts.index,counts,color=[TEAL if k=="INVENTORIES" else NAVY for k in counts.index])
    for i,x in enumerate(counts):a.text(x+100,i,str(x),va="center",fontsize=9)
    a.set_xlim(0,7400)
    a.tick_params(axis="y",labelsize=8)
    a.set_title("Nombre de publications")
    groups=(10000*(p.close/p.open-1)).groupby(p.timestamp.str[11:13])
    b.bar(groups.std().index,groups.std(),color=LIGHT,edgecolor=TEAL)
    b.set_title("Volatilité par heure  ·  points de base")
    b.set_xlabel("Heure de début de la bougie")
    save(fig,"donnees")
    fig,a=plt.subplots(figsize=(11,3.5),layout="constrained")
    inv=pd.read_csv(OUT/"inventory.csv")
    for flag,x,color,lab in [(False,-.18,RED,"Annonce absente"),(True,.18,TEAL,"Annonce présente")]:
        u=inv[inv.event==flag].set_index("weekday").loc[["Mon","Tue","Wed","Thu","Fri"]]
        bars=a.bar(np.arange(5)+x,u["mean"],width=.34,color=color,label=lab)
        a.bar_label(bars,labels=[f"{v:+.1f}" for v in u["mean"]],padding=4)
    a.axhline(0,color=NAVY,lw=.7)
    a.set_xticks(np.arange(5),["Lundi","Mardi","Mercredi","Jeudi","Vendredi"])
    a.set_ylim(-68,36)
    a.set_title("Rendement moyen de l’actif selon la présence d’une annonce INVENTORIES négative avant ouverture")
    a.set_ylabel("Points de base, avant frais")
    a.legend(frameon=False,ncols=2,loc="lower left")
    save(fig,"stocks")
    fig,a=plt.subplots(figsize=(11,3.7),layout="constrained")
    for key,label,col in [("legacy","Ancien signal jeu. / ven.",GREY),("ridge_news","Régression sur annonces",GOLD),("hybrid","Hybride retenue",TEAL)]:
        u=w[w.model==key]
        a.plot(range(8),u.sr,marker="o",lw=2.8 if key=="hybrid" else 1.5,color=col,label=label)
    a.axhline(0,color=NAVY,lw=.8)
    a.set_xticks(range(8),[k[:7] for k in u.start])
    a.set_xlabel("Début de chaque bloc de 170 séances")
    a.set_title("Sharpe brut après frais  ·  huit périodes sans chevauchement")
    a.legend(frameon=False,loc="upper right")
    a.grid(axis="y",color="#E7EDF2")
    save(fig,"regimes")
    l=pd.read_csv(OUT/"last_replay.csv")
    fig,a,b=pair()
    v=l.equity.values
    x=np.arange(len(v))/12
    a.plot(x,(v/1e6-1)*100,color=TEAL,lw=1.25)
    a.axhline(0,lw=.7,color=NAVY)
    a.set_title("Rendement cumulé net  ·  %")
    draw=100*(v/np.maximum.accumulate(v)-1)
    b.fill_between(x,draw,color=RED,alpha=.78)
    b.set_title("Baisse depuis le dernier sommet  ·  %")
    b.set_xlabel("Séances écoulées depuis le 22 avril 2026 simulé")
    save(fig,"portefeuille")
    roll=pd.read_csv(OUT/"rolling.csv",parse_dates=["start"])
    fig,a=plt.subplots(figsize=(11,3),layout="constrained")
    a.plot(roll.start,roll.sr,color=NAVY,lw=1.7)
    a.axhline(0,color=RED,lw=1)
    loss=roll[roll.sr<0]
    a.scatter(loss.start,loss.sr,color=RED,zorder=4)
    a.set_title("Sharpe brut selon la date de départ  ·  une simulation tous les cinq jours de marché")
    a.set_xlabel("Dates de départ fictives des 239 simulations")
    a.grid(axis="y",color="#E7EDF2")
    save(fig,"stabilite")

if __name__=="__main__":
    charts()
