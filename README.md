# muniQuant Practice Lab · Fat Fingers

Recherche quantitative indépendante sur le Practice S01 du Munich Quant Championship 2026/27. **[Bot.py](Bot.py)** est le point d’entrée actuel. La V4 combine les avis de plusieurs modèles dans une seule position et suit 25 portefeuilles virtuels. Le mode par défaut fonctionne hors ligne.

[Guide PDF](docs/Explications.pdf) · [Résultats et limites de la V4](reactif/V4.md) · [Anciens bots, S00 à S17 et V1 à V3](docs/Versions.md) · [Télécharger le code](https://github.com/julienruiz75/muniquant-practice-lab/archive/refs/heads/main.zip)

## Démarrage en local

Télécharger et extraire le code. Ouvrir PowerShell dans le dossier contenant `Bot.py`. Utiliser Python 3.13 et le ZIP officiel du Practice S01 obtenu depuis son propre accès. Garder ce ZIP privé. Le téléchargement GitHub contient le code et la documentation.

```powershell
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r strategies/requirements.txt
$zip = "$HOME\Downloads\muniquant_qualifier_history_practice_s01.zip"
& $py Bot.py $zip --analyser
& $py Bot.py
```

La première analyse contrôle les trois CSV de prix et d’annonces, recalcule les scénarios et imprime le chemin du rapport HTML autonome. Elle n’exécute aucun fichier Python de l’archive. Le ZIP du Practice reconnu par ses empreintes initialise aussi les anciennes versions. Pour un autre round compatible, remplacer le chemin de `$zip` et le préciser **à chaque commande**, y compris au rejeu.

```powershell
& $py Bot.py $zip --analyser
& $py Bot.py $zip
& $py Bot.py $zip --mode duo
& $py Bot.py $zip --mode structure_intra
```

Les commandes ci-dessus ne nécessitent ni clé ni client officiel. Sans argument, le lanceur revient au Practice initialisé. Les résultats du Practice sont sous `reactif/resultats/desk/`. Les autres historiques sont séparés par empreinte dans `reactif/prive/`. Après une modification de code ou de données, recalculer la validation.

## Quel mode comparer ?

| Mode | Décision | Limite principale |
|---|---|---|
| `auto` | Sélection sur les derniers blocs historiques, stress de frais et de retard inclus | La sélection peut réagir trop tard à un changement de régime |
| `duo` | Deux propositions d’un lot, annonces et retour à la moyenne, compensées avant exécution | Réagit surtout à l’ouverture |
| `structure_intra` | Évalue cinq positions de −2 à +2 lots, avec coût de changement et volatilité | Plus sensible aux hypothèses d’exécution |
| `rotation` | Renforce temporairement un spécialiste lorsque son effet semble stable | La relation apprise peut disparaître |

Sur les trois blocs récents du Practice, Duo atteint un Sharpe moyen de **2,45** contre **2,41** pour deux pilotes séparés, à position nette identique. Le choix chronologique de la V4 donne **1,42**. L’ancien S17, conçu pour ce Practice, obtient **3,01**. Les trois derniers blocs ont déjà été étudiés. Ces chiffres ne prédisent ni le score du prochain round ni la performance passée du compte d’équipe.

## Observation et ordres du jeu

Le client officiel est facultatif pour le rejeu V4. Pour une connexion ou les tests HTTP simulés, copier soi-même le fichier de confiance `muniquant_client.py` du kit officiel dans `muniquant_qualifier_history/`. Vérifier la compatibilité des règles, du client et du calendrier de la session. Le programme ne lance aucun challenge.

Après validation du ZIP du jour, pendant la phase d’analyse et avant le premier tick, choisir un mode. La commande suivante ouvre le flux en lecture seule.

```powershell
& $py Bot.py $zip --observer
```

**La commande ci-dessous envoie des ordres au compte partagé du jeu.** L’utiliser uniquement après accord de l’équipe, avec un seul pilote actif, le compte à plat et sans ordres ouverts. Saisir la clé dédiée dans le champ masqué. Ne jamais coller une clé dans le code ou la ligne de commande.

```powershell
& $py Bot.py $zip --ordres-simules
```

Le pilote vérifie l’horloge, l’exposition, les limites et les confirmations. Une réponse incertaine suspend les nouvelles demandes. Un verrou local ne couvre pas les autres ordinateurs. Quitter le terminal ne clôture pas automatiquement une position. Surveiller les positions dans My bots.

## Vérification et repères

Après l’analyse V4 du ZIP Practice officiel, depuis la racine du dépôt avec le même `$py`, lancer les tests suivants.

```powershell
& $py reactif/validation_v3.py
& $py -m unittest discover -s reactif
```

Les tests d’intégration utilisent un transport HTTP simulé. Les cas qui nécessitent le client officiel sont ignorés s’il manque. Voir [le guide des versions](docs/Versions.md) pour reconstruire les comparateurs historiques et contrôler les références S17.

- [Variables et apprentissage](reactif/desk/experts.py) · [Allocation](reactif/desk/allocation.py) · [Pilote](reactif/desk/bot.py)
- [Contrôles des données](reactif/donnees.py) · [Simulateur](reactif/competition.py) · [Validation](reactif/desk/study.py)
- [Comparaison des architectures](reactif/desk/exchange.py) · [Attribution](reactif/desk/diagnostic.py) · [Rapport](reactif/desk/report.py)

Les historiques, les clients de l’organisateur, les journaux, les secrets et les résultats détaillés restent locaux. Ne pas publier de prix ou d’annonces live ni de données d’une autre équipe. Le projet est indépendant de HRT et de l’organisateur.
