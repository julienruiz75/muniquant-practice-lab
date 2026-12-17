# muniQuant Practice Lab

Étude quantitative indépendante du **Practice S01**. Le projet compare 18 modèles et un duo de signaux sur des simulations historiques de 170 séances. Le programme principal fonctionne localement, sans clé, sans accès au compte et sans envoi d’ordre.

[Télécharger le code en ZIP](https://github.com/julienruiz75/muniquant-practice-lab/archive/refs/heads/main.zip) · [Méthodes S00 à S08](strategies/README.md) · [Méthodes S09 à S17](strategies/avancees/README.md) · [Calcul séquentiel S17](strategies/avancees/s17_garde/flux.py)

## Démarrer sous Windows

1. Extraire le ZIP GitHub. Ouvrir le dossier extrait dans VS Code, puis ouvrir le terminal PowerShell dans le dossier contenant `analyser.py`.
2. Garder son propre ZIP officiel du Practice S01 dans Téléchargements. Le dépôt ne contient pas les données de compétition ni le client de l’organisateur.
3. Avec Python 3.13, exécuter les commandes suivantes.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r strategies/requirements.txt
.\.venv\Scripts\python.exe analyser.py "$HOME\Downloads\muniquant_qualifier_history_practice_s01.zip"
```

Ouvrir ensuite **`strategies/avancees/Comparatif.html`** dans le navigateur. Les analyses détaillées se trouvent dans `Rapport.html`. Le premier comparateur, `strategies/Comparatif.html`, permet de mélanger les neuf premiers modèles par pas de 10 %.

Pour rejouer uniquement les 2 040 dernières bougies de S00, ajouter `--rapide` à la commande. Après le premier import, le chemin du ZIP est facultatif. Sur macOS ou Linux, utiliser `python3.13 -m venv .venv` puis `.venv/bin/python` à la place du chemin Windows.

## Comparer les modèles

| Modèle | Principe | Sharpe moyen des 3 derniers blocs |
|---|---|---:|
| S00 | Annonces de stocks et retour à la moyenne | 2,66 |
| Duo | 80 % de S00 et 20 % de S01 en lots | 2,86 |
| S15 | Duo modulé par la variance des clôtures | 3,01 |
| S17 | S15 et filtre de changement de régime | 3,01 |

Ces chiffres décrivent le Practice historique. Les paramètres ont été choisis après examen de l’historique. Le gain de S17 sur le duo reste incertain. S17 produit une cible en lots et ne constitue pas un bot connecté prêt à l’emploi.

## Séparation des données et du code

- Seuls les trois CSV attendus sont importés après contrôle SHA-256. Aucun programme contenu dans le ZIP n’est extrait par `analyser.py`.
- Les fichiers générés, historiques, identifiants et documents de l’organisateur doivent rester locaux. Ne jamais déposer de clés ni de données live sur GitHub.
- Le test d’intégration du client officiel est ignoré lorsque le client n’est pas installé. Le reste des tests s’exécute sans ce client. Le bot initial S00 dispose de modes connectés optionnels qui nécessitent le client officiel. Ils ne sont jamais activés par `analyser.py`.
- Les pages HTML, fiches individuelles et CSV mentionnés dans les guides de recherche sont générés pendant l’analyse. Les liens vers ces fichiers fonctionnent sur le poste après le calcul.
