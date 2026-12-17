"""Publish the pooled comparisons with the first study. No remote content required."""
import json
import pandas as pd
import numpy as np
from moteur import HERE
from etude import MODELS,OUT

titles=["Hybride initiale","Retour robuste","Bayes par jour","Kalman","Deux régimes","Arbres boostés",
        "Vote adaptatif","Risque résiduel","Allocation optimisée","Contrôle prédictif","Retour OU",
        "Moyenne dynamique","Variance combinée","Partage fixe","Double filtre","Variance des clôtures",
        "Consensus prudent","Filtre et volatilité"]
names={f"s{i:02d}":label for i,label in enumerate(titles)}
names["duo"]="Duo 80/20"
descriptions=[
    "Programmation dynamique sur trois séances. Six positions possibles, pénalité de risque quadratique et frais proportionnels. Le signal de prix décroît et les surprises futures sont nulles en espérance. La position désirée précédente sert de point de départ.",
    "Estimation d’un processus autorégressif sur les log-prix sur 60, 120 et 180 séances. La vitesse de retour estimée est ramenée vers 2 % par jour. La médiane des trois prévisions complète le signal de stocks.",
    "Huit modèles concurrents prévoient un rendement. Une vraisemblance de Student limite l’influence des journées extrêmes. L’oubli progressif permet de faire évoluer les poids.",
    "Le risque estimé combine les amplitudes haut-bas et les rendements de clôture. L’exposition du duo est modulée par la variance inverse. Les hauts et bas exacts ne sont pas garantis par le flux temps réel.",
    "Les deux témoins et S09 à S12 votent selon leur rendement virtuel passé, avec une pénalité de risque et des coûts approchés. Une fraction des poids revient à tous les modèles après chaque observation.",
    "Régression pondérée par jour de semaine. Les observations anciennes perdent du poids, les petits échantillons sont ramenés vers un coefficient commun. L’estimateur retranche les effets de prix et de régime.",
    "Combine les cibles S00 et S01 avant arrondi, puis module les lots selon la variance des clôtures. Volatilité à demi-vie de 12 jours. Aucun besoin des hauts et bas journaliers.",
    "Modère de moitié le signal de stocks du mercredi et fait la moyenne de deux indicateurs de retour des prix. L’exposition varie selon l’inverse de la volatilité, avec des bornes.",
    "Ajoute à S15 un filtre à deux états pour les anomalies du jeudi et vendredi. Activation à partir de 90 % de probabilité estimée, désactivation sous 55 %. Le calcul séquentiel indépendant se trouve dans flux.py."
]

def publish():
    old=HERE.parent/"resultats"
    old_table=pd.read_csv(old/"classement.csv").rename(columns={"code":"model","min_trades":"mintrades",
        "worst_dd":"dd","rolling_negative":"losses"})
    new_table=pd.read_csv(OUT/"classement.csv")
    all_ranks=pd.concat([old_table.query("model!='s00'"),new_table],ignore_index=True)
    all_ranks=all_ranks[["model","median","recent","stress","last","dd","mintrades","losses","eligible"]]
    all_ranks=all_ranks.sort_values(["eligible","median","recent"],ascending=False)
    all_ranks.to_csv(OUT/"comparatif_global.csv",index=False)
    recent=pd.read_csv(OUT/"scenarios.csv").query("scenario=='base'")
    before=pd.read_csv(old/"blocs.csv").query("scenario=='normal' and code!='s00'").rename(columns={"code":"model"})
    frame=pd.concat([before,recent],ignore_index=True)
    assert frame.groupby("model").size().eq(8).all() and len(frame)==152
    heat=frame.pivot(index="model",columns="start",values="sr")
    heat.to_csv(OUT/"sharpe_par_bloc.csv")
    for folder,note in zip(MODELS,descriptions,strict=True):
        k=folder[:3]
        row=all_ranks[all_ranks.model==k].iloc[0]
        text=f"""# {k.upper()} · {names[k]}

{note}

Sharpe médian de {row['median']:.3f} sur huit blocs. Moyenne récente de {row.recent:.3f}, ou {row.stress:.3f} en doublant les frais et en décalant les exécutions d’une heure simulée.

[Modèle](modele.py) · [32 scénarios](backtests.csv) · [Dernier bloc](rejeu.csv) · [Méthode et sources](../README.md) · [Classement général](../Comparatif.html)

Recherche historique sur le Practice S01. Appeler depuis le dossier parent via relancer.py. Aucun ordre transmis.
"""
        (HERE/folder/"README.md").write_text(text,encoding="utf-8")
    payload=dict(names=names,rows=all_ranks.round(5).to_dict("records"),
                 heat=heat.round(4).to_dict("index"),descs={k[:3]:v for k,v in zip(MODELS,descriptions)})
    page=(HERE/"page.html.in").read_text(encoding="utf8")
    (HERE/"Comparatif.html").write_text(page.replace("__DATA__",json.dumps(payload,allow_nan=False,ensure_ascii=False)),encoding="utf8")

if __name__=="__main__":
    publish()
