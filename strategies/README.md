# Comparer les stratégies du Practice S01

**Nouvelle étude** · Comparatif global des 18 stratégies et du duo 80/20 (`avancees/Comparatif.html`) · [Méthodes et sources](avancees/README.md). Les résultats ci-dessous concernent la première étude.

Ouvrir **Comparatif.html (`Comparatif.html`)** dans un navigateur. Aucun serveur requis. La page contient le classement, le détail des huit blocs par modèle et un simulateur de combinaisons par pas de 10 %. Les données viennent de l'entraînement, pas du premier challenge noté.

## Comment décider

- **Comparer la régularité** avec la médiane des huit Sharpe horaires annualisés. Les stratégies doivent clôturer au moins huit trades dans chaque bloc ordinaire et conserver une moyenne de Sharpe strictement positive sur les trois blocs récents en conditions dégradées. En cas d'égalité, privilégier la moyenne récente.
- **Regarder la rupture temporelle** avant de choisir. S06 obtient 6,99 de médiane et domine ce classement, mais retombe à 1,96 en moyenne récente, contre 2,66 pour le modèle initial. Les anciennes relations des jeudis et vendredis pèsent lourd dans le classement historique.
- **Garder un témoin.** La stratégie initiale S00 reste inchangée. Le candidat expérimental S00/S01 à 80/20 améliore le Sharpe moyen récent de 0,20 mais perd sur cinq départs hebdomadaires contre quatre pour S00. L'intervalle de rééchantillonnage de la différence inclut zéro.

## Les méthodes

Chaque dossier contient le code du signal, une fiche de lecture, les 32 scénarios et le dernier rejeu heure par heure.

| Dossier | Principe |
|---|---|
| [S00](s00_reference/modele.py) | Règle de référence stocks et moyennes mobiles |
| [S01](s01_retour_robuste/modele.py) | Médianes, écarts interquartiles et volatilité |
| [S02](s02_bayes/modele.py) | Moyennes conditionnelles ramenées vers une moyenne commune |
| [S03](s03_kalman/modele.py) | Filtre de Kalman à coefficients variables |
| [S04](s04_regimes/modele.py) | Deux états cachés, probabilités calculées sans observation future |
| [S05](s05_boosting/modele.py) | Arbres de régression entraînés successivement sur les erreurs |
| [S06](s06_experts/modele.py) | Pondération dynamique de cinq stratégies virtuelles |
| [S07](s07_risque/modele.py) | Exposition modulée par la variance résiduelle |
| [S08](s08_allocation/modele.py) | Optimisation sous contraintes avec covariance régularisée |

Le [duo expérimental](duo_80_20/modele.py) est une étude complémentaire. Les pondérations portent sur les lots proposés et une seule cible nette est exécutée par le simulateur. L’arrondi à l’entier le plus proche choisit l’entier pair en cas d’égalité. Deux bots distincts actifs simultanément ne reproduiraient pas nécessairement ces chiffres.

## Protocole et limites

L'historique fictif contient 1 566 jours. Les 206 premiers initialisent les indicateurs et les estimations. Les 1 360 autres fournissent huit blocs consécutifs de 170 séances. Le portefeuille redémarre avec 1 M USD sans position, tandis que les indicateurs et les modèles utilisent les observations antérieures disponibles. Les modèles adaptatifs continuent d'apprendre au fil de chaque bloc. Les décisions utilisent les clôtures passées et les annonces déjà négociables au prochain prix d'ouverture. Les rendements horaires incluent les heures sans position et les frais. Le premier jour reste sans position et la dernière clôture liquide tout solde.

Les neuf stratégies partagent le simulateur de [l'étude initiale](../muniquant_qualifier_history/research.py). Cibles de −3 à +2 lots, 25 tonnes par lot, nominal plafonné à 20 % du capital à la décision, arrêt des prises de risque sous 960 000 USD inclus à la décision quotidienne. Une variation ne dépasse pas cinq lots. Les quatre scénarios combinent 2,5 ou 5 points de base par côté avec zéro ou une bougie de retard. Le stress cumule les deux dégradations. Les pondérations internes de S06 et S08 utilisent une approximation quotidienne des coûts à 2,5 points de base par variation d'un lot. Les tests de résistance conservent les mêmes cibles et changent l'exécution.

Le Sharpe brut vaut moyenne des rendements horaires divisée par leur écart-type d’échantillon puis multipliée par √3024. Les fichiers de blocs incluent la version bornée à ±10 et le facteur de trades. Le classement interne utilise le Sharpe brut. Les points officiels dépendent des autres équipes et le Practice ne rapporte aucun point.

Les 239 fenêtres glissantes démarrent tous les cinq jours, donc se recouvrent. La comparaison appariée tire avec remise 34 semaines par bloc récent, avec les mêmes tirages pour chaque modèle et 4 000 répétitions. Elle rééchantillonne les rendements réalisés sans réentraîner les modèles. Les intervalles ne corrigent pas la sélection entre modèles et pondérations. La conception tient compte de l’historique déjà étudié. Une performance sur des prix réellement nouveaux reste à mesurer.

## Reproduire localement

Depuis ce dossier, dans le terminal VS Code avec Python 3.13 et les dépendances installées, lancer

```powershell
python relancer.py
```

Le script exécute uniquement des tests historiques. Aucun programme ici ne démarre le challenge ni ne passe d'ordre. Seul le bot initial dans le dossier parent possède un mode connecté. Les modules de recherche se lancent via le comparateur, pas comme bots autonomes. Sur une autre machine, installer les dépendances avec `python -m pip install -r requirements.txt`.

Les résultats détaillés du répertoire « resultats » incluent les blocs, les fenêtres glissantes, les cibles quotidiennes, les rendements horaires du dernier bloc, les corrélations, les probabilités de régime, les intervalles appariés, les duos et les contrôles. Les commentaires et les titres du rapport sont écrits pour les données du Practice S01.
