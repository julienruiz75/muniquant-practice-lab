# Practice S01 · deuxième étude

Comparatif des 18 stratégies et du duo (`Comparatif.html`) · [Détail S17](s17_garde/modele.py) · Écarts au duo (`resultats/ecart_duo.csv`)

## Lecture des résultats

Le choix de la métrique change le gagnant. Le classement initial repose sur la médiane des huit Sharpe, sous réserve d'au moins huit trades par bloc normal et d'un Sharpe moyen récent positif sous stress. S06 conserve la première place, S13 est la première nouveauté. Pour la suite du Practice, S17 est le candidat à comparer au duo sur des données nouvelles. S15 et S17 sont identiques sur les 510 dernières séances historiques. Le filtre améliore le début de l'historique, sans effet supplémentaire récent.

Les six premières variantes S09 à S14 sont suivies de deux approches calculables sans hauts et bas (S15 et S16), puis de S17. Cette dernière a été proposée après lecture des résultats de S15. Les neuf variantes ont été conçues après consultation de l'historique. Il existe donc un biais de sélection même si les variables du jour sont calculées sans consulter les rendements futurs. Une fois le signal choisi, il faudrait le garder fixe sur un échantillon inédit.

## S17 en pratique

1. Reprendre les deux cibles entières S00 et S01. S00 utilise les annonces négatives de stocks en préouverture les lundi, mercredi et jeudi et un écart aux cours moyens. S01 compare les log-prix aux médianes de 40, 80 et 160 séances.
2. Calculer 80 % de S00 plus 20 % de S01 avant arrondi. Appliquer le multiplicateur (120 / volatilité en points de base)² borné entre 0,45 et 1,35. La volatilité utilise les clôtures disponibles avec une demi-vie de 12 jours. S15 s'arrête à cette étape.
3. En parallèle, un filtre estime si l'ancienne relation entre prix et annonces est active. Les jeudis, il surveille la présence ou l'absence d'une nouvelle positive sur les perturbations d'offre après la clôture précédente. Les vendredis, il surveille les coûts d'énergie positifs avant l'ouverture. Les rendements par catégorie sont calibrés sur les 206 jours initiaux. Les deux états ont une probabilité de sortie par jour de 0,5 % depuis l'état actif ou de 0,2 % depuis l'état inactif. La vraisemblance est actualisée après clôture.
4. Si la probabilité filtrée atteint 90 %, l'ancien signal peut prendre le relais sur ces deux jours. Son poids baisse progressivement, et le filtre se désactive sous 55 %. Le modèle ne connaît pas la date de changement de régime.
5. Le simulateur limite la cible à −3 ou +2 lots aux deux extrêmes, 20 % du capital à la décision. Il maintient le premier jour sans position et liquide le solde à la dernière clôture. L'arrêt à 960 000 USD est vérifié lors des décisions, sans garantie de perte maximale.

Le module [flux.py](s17_garde/flux.py) calcule les cibles S15 et S17 sans envoyer d’ordre. Il doit être initialisé avec les observations historiques dans leur ordre chronologique. Appeler decide à chaque ouverture, puis close avec le prix de fin de journée. La fonction renvoie des lots avant limite de capital. Le fichier [verifier.py](verifier.py) montre le rejeu complet. Le bot initial reste inchangé.

## Validation

- 8 blocs disjoints de 170 jours pour chacun des neuf modèles et deux témoins. 4 scénarios par bloc, soit 352 simulations. Frais de 2,5 ou 5 points de base par côté, retard de zéro ou une bougie. Le stress cumule les deux dégradations.
- 239 fenêtres glissantes par modèle. Elles démarrent chaque semaine et partagent 165 séances avec la fenêtre voisine. Ce ne sont pas 239 essais indépendants.
- 4 000 rééchantillonnages appariés par semaines sur les trois blocs récents. L'écart de Sharpe moyen S17 moins duo va de −0,28 à +0,59 aux quantiles 2,5 % et 97,5 %. Le gain de 0,15 ne suffit pas à démontrer une supériorité. Le rééchantillonnage conserve les rendements calculés, sans réentraînement et sans correction pour les essais multiples.
- 27 combinaisons de sensibilités. Seuil haut de 85, 90 ou 95 %, seuil bas de 45, 55 ou 65 %, paramètre de risque de 105, 120 ou 135 points de base. La variante de départ a été conservée.
- Les modules S09, S11, S12 et S13 nécessitent de vérifier la disponibilité des hauts et bas ou les sorties d'autres modèles. Les positions virtuelles de S13 servent à estimer les poids. Le portefeuille net est simulé séparément. Ni cette étude ni les tests ne sollicitent le compte.
- Les valeurs des 9 premiers modèles sont reprises du premier comparateur. Les scores des témoins ont été vérifiés à nouveau. Les fichiers de recherche utilisent un Sharpe brut horaire annualisé sur 252 × 12 bougies. Le score officiel est inconnu et le Practice ne rapporte aucun point.

## Méthodes consultées

Ces publications motivent les principes. Les variantes sont des adaptations au marché synthétique. Les chiffres viennent uniquement de l'archive du Practice.

- [Gârleanu et Pedersen, Dynamic Trading with Predictable Returns and Transaction Costs](https://www.nber.org/papers/w15205). S09 utilise une programmation dynamique discrète à horizon de trois jours avec frais proportionnels.
- [Leung et Li, Optimal Mean Reversion Trading with Transaction Costs and Stop-Loss Exit](https://arxiv.org/abs/1411.5062). S10 approxime la vitesse de retour avec un processus autorégressif, sans reproduire leurs seuils optimaux.
- [Raftery, Kárný et Ettler, Online Prediction Under Model Uncertainty via Dynamic Model Averaging](https://www.tandfonline.com/doi/abs/10.1198/TECH.2009.08104). S11 utilise un facteur d’oubli et une vraisemblance de Student.
- [Moreira et Muir, Volatility-Managed Portfolios](https://www.nber.org/papers/w22208). S12, S15 et S17 modulent les cibles par l’inverse de la variance, avec bornes et lots entiers.
- [Herbster et Warmuth, Tracking the Best Expert](https://mlanthology.org/mlj/1998/herbster1998mlj-tracking/). S13 conserve une fraction de poids pour chaque expert.

## Reproduction

Dans ce dossier, lancer `python relancer.py` avec les dépendances du dossier parent. Les résultats CSV sont écrits dans le répertoire « resultats » et dans chaque sous-dossier. Le rapport est prévu pour les données fixes du Practice S01. Pour un autre round, réévaluer les règles du marché, les dates, les paramètres et le texte du rapport.
