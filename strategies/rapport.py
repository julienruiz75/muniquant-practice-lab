"""Generate per-model fact sheets and a local comparison tool."""
import json
import pandas as pd
from comparer import FOLDERS, HOME, OUT

NOTES = [
    ("Hybride initiale", "Combine les annonces négatives de stocks avant ouverture les lundis, mercredis et jeudis et l’écart aux moyennes de 60, 120 et 180 séances. Sert de témoin.", "Les jours retenus ont été choisis après examen de l’historique."),
    ("Retour robuste", "Compare le log du prix aux médianes de 40, 80 et 160 séances. Utilise l’écart interquartile, puis réduit la taille si la volatilité augmente.", "Une tendance durable peut éloigner le prix de sa médiane. Peu de clôtures dans certains blocs."),
    ("Bayes par jour", "Estime le rendement par jour de semaine et présence d’une annonce de stocks. Une moyenne commune réduit le poids des catégories peu observées. Demi-vie de 240 jours.", "La mutualisation réduit le bruit mais peut diluer un effet propre au jeudi."),
    ("Filtre de Kalman", "Estime six coefficients variables sur les stocks, les prix et les effets du jeudi et vendredi. Les gains sont mis à jour après la clôture avec une innovation bornée.", "La vitesse de réaction dépend des variances fixées pour les coefficients."),
    ("Deux régimes", "Calibre sur les 206 premiers jours les effets des annonces du jeudi et vendredi. Chaque clôture met à jour la probabilité d’un effet actif. Le modèle revient progressivement à S00 lorsque cette probabilité baisse.", "Le filtre distingue deux états prédéfinis. Il ne découvre pas un phénomène entièrement nouveau."),
    ("Arbres boostés", "Combine des arbres peu profonds à partir des prix, du calendrier, des volumes et des annonces. Réentraînement toutes les 20 séances sur 500 jours au plus, avec davantage de poids sur les observations récentes.", "Les effets rares peuvent être confondus avec du bruit. Vérifier les résultats sous stress."),
    ("Vote adaptatif", "Pondère S00, S01, S02, S03 et S05 selon leurs performances virtuelles passées, avec coûts approchés et normalisation par la volatilité. La demi-vie de 55 jours amortit les changements brusques.", "Le vote peut rester longtemps attaché à un effet qui vient de disparaître."),
    ("Risque résiduel", "Combine le signal de stocks, le retour à la moyenne et le filtre de S04. Réduit la position quand la variance des mouvements inexpliqués augmente.", "Un mouvement inattendu peut survenir avant que le risque estimé augmente."),
    ("Allocation optimisée", "Réestime tous les 20 jours les poids de six stratégies selon leur rendement et une covariance régularisée. Plafond de 55 % par stratégie, pénalité sur le changement de poids.", "Une covariance estimée sur peu de données peut être instable. Les poids portent sur les lots, pas sur six comptes.")
]

def build():
    ranks=pd.read_csv(OUT/"classement.csv")
    blocks=pd.read_csv(OUT/"blocs.csv")
    normal=blocks[blocks.scenario=="normal"]
    ci=pd.read_csv(OUT/"ecart_reference.csv",index_col=0)
    info={}
    for folder,(title,how,limit) in zip(FOLDERS,NOTES,strict=True):
        k=folder[:3]
        info[k]=dict(name=title,how=how,limit=limit,folder=folder)
        rank=ranks[ranks.code==k].iloc[0]
        recent=normal[normal.code==k].tail(3)
        text=f"""# {k.upper()} · {title}

Practice S01 uniquement. {how}

**Limite.** {limit}

| Indicateur | Valeur |
|---|---:|
| Sharpe médian, 8 blocs | {rank['median']:.3f} |
| Sharpe moyen, 3 blocs récents | {rank.recent:.3f} |
| Sharpe récent, frais doublés et une heure simulée de retard | {rank.stress:.3f} |
| Pire baisse depuis un sommet sur les 8 blocs | {rank.worst_dd:.2f} % |
| Minimum de trades clôturés par bloc | {rank.min_trades} |
| Fenêtres glissantes perdantes sur 239 | {rank.rolling_negative} |
| Gain net sur le dernier bloc | {recent.return_pct.iloc[-1]:.2f} % |

[Code](modele.py) · [32 scénarios](backtests.csv) · [Dernier bloc heure par heure](rejeu.csv) · [Comparatif](../Comparatif.html)

Les modules sont appelés depuis `comparer.py` dans le dossier parent. Les dépendances entre stratégies sont calculées dans l’ordre des identifiants. Le code est dédié au backtest sans accès au compte. Données et exécution communes dans `marche.py` et dans le simulateur du Practice.
"""
        (HOME/folder/"README.md").write_text(text,encoding="utf-8")
    grid=pd.read_csv(OUT/"duos.csv")
    payload=dict(info=info,ranks=ranks.to_dict("records"),normal=normal.to_dict("records"),
                 pairs=grid.to_dict("records"),ci=ci.to_dict("index"),
                 corr=pd.read_csv(OUT/"correlation.csv",index_col=0).to_dict())
    page=(HOME/"interface.html.in").read_text(encoding="utf-8")
    (HOME/"Comparatif.html").write_text(page.replace("__PAYLOAD__",json.dumps(payload,ensure_ascii=False,allow_nan=False)),encoding="utf-8")

if __name__=="__main__":
    build()
