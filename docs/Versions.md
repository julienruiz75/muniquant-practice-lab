# Les bots et leurs versions

[Retour au démarrage](../README.md) · [Guide V4](Explications.pdf) · [Protocole de validation](../reactif/V4.md)

Les noms S00 à S17 identifient les modèles de l’étude Practice. Les noms V1 à V4 décrivent les générations du moteur réactif. On peut comparer des stratégies entre elles sans lancer plusieurs programmes connectés.

## Quel programme ouvrir ?

| Objectif | Point d’entrée | Comportement |
|---|---|---|
| Rejouer la référence S00 | [analyser.py](../analyser.py) avec `--rapide` | Dernier bloc du Practice, hors ligne |
| Comparer S00 à S17 | [analyser.py](../analyser.py) | Reconstruit les comparateurs du Practice |
| Examiner S17 avec son pilote historique | [bot_s17.py](../bot_s17.py) | Rejoue huit blocs sans argument |
| Suivre le marché avec la V1 | [observer.py](../reactif/observer.py) | Observation seule, client officiel requis pour le flux |
| Évaluer les coûts et le score en V2 | [etude.py](../reactif/etude.py) | Étude hors ligne des scénarios de marché |
| Vérifier le pilote V3 | [pilote_v3.py](../reactif/pilote_v3.py) | Rejeu par défaut, après validation |
| Analyser un nouveau ZIP et suivre plusieurs stratégies | [Bot.py](../Bot.py) | V4, hors ligne sauf option explicite |

## S00 à S17

Les commandes utilisent la variable PowerShell `$py` créée dans le [README](../README.md). Exécuter depuis la racine avec le ZIP officiel du Practice S01.

```powershell
$zip = "$HOME\Downloads\muniquant_qualifier_history_practice_s01.zip"
& $py analyser.py $zip --rapide
& $py analyser.py $zip
& $py bot_s17.py
```

Le comparateur initial s’ouvre dans `strategies/Comparatif.html` et le comparateur global dans `strategies/avancees/Comparatif.html`. Les fiches, CSV et pages HTML sont produits localement. Les archives officielles et les résultats de session ne sont pas inclus dans le dépôt.

| Modèle | Hypothèse testée | Risque à surveiller |
|---|---|---|
| [S00](../strategies/s00_reference/modele.py) | Jours ciblés, annonces de stocks et retour à la moyenne | Relation spécifique au Practice |
| [S01](../strategies/s01_retour_robuste/modele.py) | Niveaux médians et dispersion interquartile | Retour trop lent à la moyenne |
| [S02](../strategies/s02_bayes/modele.py) | Réduction des effets rares vers une estimation commune | Signal local dilué |
| [S03](../strategies/s03_kalman/modele.py) | Mise à jour progressive des coefficients par filtre de Kalman | Décalage après une rupture |
| [S04](../strategies/s04_regimes/modele.py) | Deux régimes latents | Classification incertaine |
| [S05](../strategies/s05_boosting/modele.py) | Arbres de régression successifs | Surapprentissage des interactions |
| [S06](../strategies/s06_experts/modele.py) | Pondération dynamique des experts | Poids excessif au dernier gagnant |
| [S07](../strategies/s07_risque/modele.py) | Taille selon la variance résiduelle | Réduction tardive du risque |
| [S08](../strategies/s08_allocation/modele.py) | Optimisation avec covariance régularisée | Sensibilité aux corrélations estimées |
| [S09](../strategies/avancees/s09_controle/modele.py) | Contrôle dynamique sur trois jours avec frais | Hypothèses sur les signaux futurs |
| [S10](../strategies/avancees/s10_ou/modele.py) | Vitesse de retour estimée par autorégression | Tendance durable |
| [S11](../strategies/avancees/s11_dma/modele.py) | Moyenne dynamique et loi de Student | Vitesse d’oubli des observations |
| [S12](../strategies/avancees/s12_variance/modele.py) | Ajustement inverse de la variance | Faible volatilité transitoire |
| [S13](../strategies/avancees/s13_partage/modele.py) | Poids minimal conservé pour chaque expert | Conservation de signaux faibles |
| [S14](../strategies/avancees/s14_double_filtre/modele.py) | Stabilité de l’effet des stocks par jour | Peu d’exemples par jour |
| [S15](../strategies/avancees/s15_clotures/modele.py) | Combinaison des signaux avec risque estimé sur clôtures | Ajustement journalier |
| [S16](../strategies/avancees/s16_consensus/modele.py) | Accord entre deux signaux de prix et l’impulsion des stocks | Désaccord entre horizons |
| [S17](../strategies/avancees/s17_garde/flux.py) | S15 avec filtre d’activation de motifs du jeudi et vendredi | Motifs codés sur le Practice |

**Deux combinaisons différentes.** L’ancien [Duo 80/20](../strategies/duo_80_20/modele.py) mélange les cibles S00 et S01 avant arrondi. Le Duo V4 attribue un lot au calendrier d’annonces et un lot au retour à la moyenne. Pour S17, le calcul historique et le pilote utilisent le même état journalier. Le rejeu S17 contrôle les résultats de référence lorsqu’ils sont présents. Les options de connexion des anciens pilotes restent destinées à l’étude du Practice. Éviter de les lancer à côté de la V4.

## Reconstituer les quatre générations

Lancer d’abord l’analyse complète S00 à S17 ci-dessus. Elle crée notamment les résultats de référence S17 nécessaires aux contrôles des deux premières générations.

```powershell
& $py reactif/recherche.py
& $py reactif/visualiser.py
& $py reactif/etude.py
& $py reactif/tableau.py
& $py reactif/validation_v3.py
& $py reactif/bilan_v3.py
& $py reactif/pilote_v3.py
& $py Bot.py $zip --analyser
& $py Bot.py
& $py -m unittest discover -s reactif
```

1. **V1** construit les variables horaires et journalières, fait avancer un portefeuille virtuel et permet l’observation des nouvelles. Rapport local dans `reactif/resultats/practice/Analyse.html`.
2. **V2** vérifie l’alignement des annonces et confronte les stratégies au [simulateur du qualifier](../reactif/competition.py). Les heures à plat, frais, limites, retards et trades terminés comptent. Rapport dans `reactif/resultats/validation/Evaluation.html`.
3. **V3** met à jour les coefficients lorsque les rendements deviennent observables. Le [pilote](../reactif/pilote_v3.py) vérifie la position du bot, le compte partagé et l’horloge. Une réponse incertaine suspend l’envoi. Rapport dans `reactif/resultats/v3/Rapport_V3.html`.
4. **V4** ajoute les modèles statistiques et les spécialistes. La comparaison entre un et deux pilotes mesure les frais à exposition nette comparable. Le [diagnostic](../reactif/desk/diagnostic.py) répartit les coûts et décale les décisions par semaines entières pour contrôler leur synchronisation. Rapport dans `reactif/resultats/desk/Rapport_V4.html`. S17 apparaît si la V2 a été calculée sur les mêmes CSV.

## Comparer les résultats de l’équipe

Pour une comparaison équitable, garder le même ZIP, les mêmes blocs, le même budget et les mêmes coûts. Examiner le Sharpe horaire, le pire recul, la fréquence des trades, le retard d’une heure et le coût doublé. Le script [comparer_equipe.py](../comparaison_equipe/comparer_equipe.py) est réservé au format historique de l’export Practice de l’équipe. Il contrôle les empreintes des données et lit les décisions exportées sans exécuter le code de l’archive. Cet export reste privé.

Les simulations historiques ne permettent pas d’attribuer les performances du compte partagé à un seul bot. Pour cette attribution, il faut disposer des confirmations d’ordres et des positions de tous les intervenants.
