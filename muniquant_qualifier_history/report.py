"""Assemble a local standalone French report, including charts and tables."""
import base64
import json
import pandas as pd
from charts import FIG,charts
from research import OUT

def render():
    charts()
    runs=pd.read_csv(OUT/"windows.csv")
    comparison=pd.read_csv(OUT/"comparison.csv")
    stress=pd.read_csv(OUT/"stress.csv")
    audit=json.loads((OUT/"audit.json").read_text())
    def img(key,alt):
        enc=base64.b64encode((FIG/(key+".png")).read_bytes()).decode()
        return f'<figure><img alt="{alt}" src="data:image/png;base64,{enc}"></figure>'
    def table(df,headers):
        copy=df.copy()
        copy.columns=headers
        return '<div class="scroll">'+copy.to_html(index=False,border=0,float_format=lambda x:f"{x:.2f}".replace(".",","))+'</div>'
    chosen=runs[runs.model=="hybrid"]
    latest=chosen.iloc[-1]
    columns=["start","end","sr","return_pct","drawdown_pct","completed","hit_pct","fees_usd"]
    ranking=comparison.sort_values("recent_sr",ascending=False)
    stress=stress.groupby(["delay","bps"],as_index=False).agg(
        mean=("sr","mean"),worst=("sr","min"),gain=("return_pct","mean"),dd=("drawdown_pct","max"))
    page="""<!doctype html><html lang="fr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Fat Fingers | Entraînement S01</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f0f4f6;color:#153456;font:16px/1.58 system-ui,sans-serif}
header{background:#102b47;color:white;padding:38px 0 34px;border-top:6px solid #39c7ae}
main,.wrap{max-width:1080px;padding:0 22px;margin:auto}h1,h2,h3{letter-spacing:-.03em;line-height:1.13}
h1{font-size:clamp(30px,5vw,51px);margin:18px 0}h2{font-size:28px;margin:6px 0 20px}
header p{max-width:760px;color:#c9dce8}small{font-size:12px;font-weight:700;letter-spacing:.13em;text-transform:uppercase;color:#08756e}
header small{color:#7ee5d5}section{margin:20px auto;background:white;border-radius:14px;padding:clamp(16px,3vw,32px)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-top:24px}
.grid div{border-top:1px solid #46657e;padding:12px 0 0;font-size:14px;color:#c7dde8}.grid b{display:block;color:white;font-size:30px}
nav{display:flex;flex-wrap:wrap;gap:18px;padding:18px 0 0}a{color:#006d65;font-weight:600}
figure{margin:22px 0 10px}img{width:100%;display:block}p,li{max-width:90ch}li{margin:10px 0}
.note{padding:16px 20px;border-left:4px solid #009482;background:#ebf9f6}
.warn{border-color:#d68222;background:#fff6e8}table{border-collapse:collapse;min-width:100%;font-size:14px;font-variant-numeric:tabular-nums;white-space:nowrap}
td,th{padding:9px 11px;text-align:right}th{background:#153456;color:white}td:first-child,th:first-child{text-align:left}
tbody tr:nth-child(even){background:#eff5f8}tbody tr:hover{background:#dcf4ec}.scroll{overflow:auto}
summary{cursor:pointer;font-weight:700;color:#006d65;padding:10px 0}
label{display:inline-block;margin:5px 14px 5px 0}input{display:block;padding:8px;font-size:16px;width:110px;border:1px solid #789;border-radius:6px}
output{display:block;font-weight:700;color:#007f76;margin-top:14px;font-size:21px}
code{font-size:.92em;overflow-wrap:anywhere}footer{color:#536b81;padding:12px 0 36px}
@media print{body{background:white}header,th{print-color-adjust:exact}figure,table,.note{break-inside:avoid}nav{display:none}section{padding:5px}td,th{font-size:10px;padding:4px}}
</style>
<header><div class="wrap"><small>Fat Fingers &nbsp; / &nbsp; Munich Quant Championship 2026–27 &nbsp; / &nbsp; Practice S01</small>
<h1>Stocks et retour à la moyenne</h1>
<p>Entraînement non noté du 17 décembre 2026. Les annonces sur les stocks et les écarts aux moyennes de prix donnent ensemble un signal plus stable que les seules annonces. Les chiffres ci-dessous résument huit simulations historiques de 170 séances.</p>
<div class="grid"><div><b>2,45</b>Sharpe moyen</div><div><b>+3,19 %</b>Gain net moyen par bloc</div><div><b>2,29 %</b>Pire repli sur ces 8 blocs</div><div><b>67 à 99</b>Trades clôturés par bloc</div></div></div></header>
<main><nav><a href="#jeu">Règles</a><a href="#data">Données</a><a href="#bot">Stratégie</a><a href="#test">Backtests</a><a href="#stress">Robustesse</a><a href="#points">Score</a></nav>
<section id="jeu"><small>01 &nbsp; Le round</small><h2>Un métal synthétique, 2 040 bougies pour l’équipe</h2>
<p>L’équipe dispose de 60 minutes d’analyse puis d’environ 17 minutes de simulation. Une bougie horaire passe toutes les 0,5 seconde. Le marché cote de 8 h à 20 h sur 170 jours fictifs. L’ouverture du matin reprend la dernière clôture. Le mouvement de nuit appartient à la première bougie.</p>
<p>Le compte démarre à 1 M USD. Chaque lot représente 25 tonnes. Seuls les ordres au marché sont possibles, par paquets de 5 lots au maximum, avec une limite de ±20 lots nets, 100 % du capital brut et 5 actions par seconde pour toute l’équipe. Le coût est de 2,5 points de base par côté, soit environ 0,05 % aller-retour sur le montant traité.</p>
<div class="note warn"><b>Portée.</b> L’archive practice_s01 ne contient ni le défi noté du 17 décembre ni ses cours futurs. Le programme utilise un compte simulé isolé pour les tests. Aucun résultat de cette page ne constitue un score officiel.</div></section>
<section id="data"><small>02 &nbsp; Qualité et structure</small><h2>Six ans de cours et neuf catégories d’actualités</h2>
<p>Du 15 décembre 2020 au 15 décembre 2026 simulés, les 18 792 bougies correspondent exactement aux 1 566 journées pour les prix et les volumes. Les 23 200 annonces ont des identifiants uniques. Aucune valeur manquante. Les deux dernières annonces ne sont négociables que le lendemain et restent hors des calculs de rendement.</p>"""
    page+=img("marche","Cours du métal et volatilité sur vingt jours")+img("donnees","Nombre d’annonces par catégorie et volatilité horaire")
    page+="""<p>Le prix passe de 2 500 à 1 736 USD par tonne, soit −30,56 %. Le risque varie fortement dans le temps. La volatilité de la bougie de 8 h atteint environ 50 points de base contre 29 à midi. Pour empêcher une fuite d’information, chaque nouvelle est alignée sur sa première bougie négociable via <code>tradable_from_bar</code>.</p></section>
<section id="bot"><small>03 &nbsp; Construction du signal</small><h2>Le jour de la semaine change la lecture des stocks</h2>
<p>Le jeudi, l’actif gagne en moyenne 14,8 points de base les 209 jours avec au moins une annonce négative sur les stocks avant l’ouverture. Il perd 56,8 points les 104 jours sans cette annonce. L’écart apparaît aussi le lundi et le mercredi. Le vendredi, il disparaît presque entièrement.</p>"""
    page+=img("stocks","Comparaison par jour de semaine avec et sans annonce négative sur les stocks")
    page+="""<h3>Décision prise juste avant chaque séance</h3><ol>
<li><b>Actualités.</b> Lundi, mercredi et jeudi, la cible de départ est de +2 lots si au moins une annonce <code>INVENTORIES</code> négative de préouverture est négociable à 8 h. Sinon, elle est de −3 lots. Si le lot d’annonces de préouverture manque entièrement, la cible reste nulle ces jours-là. Mardi et vendredi, la composante actualités vaut zéro.</li>
<li><b>Prix.</b> Chaque jour, calculer pour 60, 120 et 180 séances l’écart entre la moyenne et la dernière clôture, divisé par l’écart-type d’échantillon des clôtures. Arrondir la moyenne des trois écarts standardisés à l’entier le plus proche puis la limiter à ±2 lots. Un prix élevé réduit donc l’exposition acheteuse.</li>
<li><b>Position.</b> Additionner les deux composantes. Borner la cible entre −3 et +2 lots et limiter le nominal à 20 % du capital à chaque décision. À 1 736 USD, 2 lots représentent 86 800 USD et 3 lots 130 200 USD. La taille peut varier en proportion du capital entre deux décisions.</li>
<li><b>Exécution.</b> Le premier jour reste sans position. À la clôture de la bougie de 19 h, le bot utilise les annonces du prochain jour reçues avec ce tick. Il traite uniquement l’écart avec la position existante. Il peut conserver une position plusieurs jours. À la dernière clôture, le serveur liquide le solde.</li>
<li><b>Arrêt.</b> Si le capital de l’équipe est inférieur ou égal à 960 000 USD lors d’une décision, le bot cible zéro et cesse de prendre du risque. Ce contrôle quotidien ne garantit pas une perte maximale de 4 %.</li></ol>
<p class="note">Exemple fictif. Un lundi avec une annonce négative donne +2 lots. Un ajustement de −1 lot ramène la cible à +1. Si le bot détient déjà +1, aucun ordre ne part.</p></section>
<section id="test"><small>04 &nbsp; Sélection</small><h2>Pourquoi retenir cette combinaison ?</h2>
<p>17 variantes ont été comparées sur les mêmes huit blocs, chacun avec 1 M USD et un démarrage sans position. Les 206 premières séances servent à initialiser les indicateurs et les modèles. La stratégie retenue a le meilleur Sharpe moyen des variantes positives sur les huit blocs et avec au moins huit trades à chaque fois. Elle ne domine pas tous les horizons.</p>"""
    page+=img("regimes","Comparaison de trois stratégies sur huit blocs")
    page+="""<p>L’ancien signal vendait le jeudi en présence d’une annonce positive de rupture d’offre après clôture, et achetait le vendredi en présence d’une annonce positive sur les coûts d’énergie avant ouverture, en inversant le sens en leur absence. Son Sharpe moyen atteint 5,13, mais tombe à −0,57 sur les trois derniers blocs. La variante hybride sans le mercredi pour la partie stocks atteint 2,94 récemment contre 2,66 pour la version retenue, mais seulement 2,31 en moyenne globale.</p>
<details><summary>Comparer les 17 stratégies et leurs limites</summary>"""
    page+=table(ranking,["Modèle","SR moyen","SR min.","SR récent¹","Blocs positifs","Repli max. %","Trades min.","Gain moyen %"])
    page+="""<p>¹ Moyenne des trois derniers blocs. Les régressions Ridge réestiment leurs coefficients tous les 20 jours sur les 260 ou 400 séances précédentes. Les autres variantes utilisent des règles fixes. Le choix des familles, des jours et des réglages a bénéficié de la lecture de l’historique entier. Ces comparaisons restent exploratoires.</p></details>
<h3>Résultats de la stratégie retenue, frais déduits</h3>"""
    page+=table(chosen[columns],["Du","Au","Sharpe","Gain %","Repli %","Trades","Gagnants %","Frais USD"])
    page+=img("portefeuille","Valeur et baisse depuis un sommet sur les 2 040 dernières heures")
    page+="""<p>Sur le dernier bloc, le capital atteint <b>1 034 853,45 USD</b> après 4 209,05 USD de frais. Les 160 changements de lots correspondent à 99 positions clôturées, dont 60 gagnantes. Une modification de taille ne crée pas un nouveau trade. Le simulateur facture les frais au moment du changement de position et valorise le solde au prix médian.</p></section>
<section id="stress"><small>05 &nbsp; Tests de résistance</small><h2>Quatre départs perdants sur 239</h2>"""
    page+=img("stabilite","Sharpe de la stratégie selon le mercredi de départ")
    page+="""<p>Les fenêtres commencent chaque semaine et se recouvrent fortement. Les quatre pertes se concentrent entre les départs d’août et de septembre 2022. Le pire résultat est de −0,41 % avec un Sharpe de −0,34. La plus forte baisse depuis un sommet atteint 2,55 % sur l’ensemble de ces fenêtres.</p>
<h3>Effet des ordres en retard et des frais doublés</h3>"""
    page+=table(stress,["Retard en bougies","Coût par côté (pb)","SR moyen","SR min.","Gain moyen %","Pire repli %"])
    page+="""<p>Sur les trois blocs récents, une bougie de retard et des frais doublés ramènent le Sharpe moyen à 1,85. Le test décale les entrées et les sorties. Il ne reproduit pas toutes les pannes, les refus ni les ordres d’un second bot.</p>
<details><summary>Permutation et rééchantillonnage par semaines</summary>
<p>Les semaines d’annonces sont permutées dans chaque bloc de 170 jours en conservant les jours de semaine. On mesure le lien entre présence d’une annonce négative sur les stocks et rendement centré par jour de semaine, les lundi, mercredi et jeudi. Aucune des 10 000 permutations n’égale en valeur absolue la statistique observée. Le choix des jours et de la variable est antérieur à ce test mais fondé sur les mêmes données. Ce résultat ne corrige pas la sélection parmi les hypothèses explorées.</p>
<p>En assemblant 10 000 trajectoires de 34 semaines tirées avec remise parmi les trois derniers blocs, les quantiles 5 %, 50 % et 95 % du Sharpe sont 0,74, 2,64 et 4,50. Cette simulation réutilise des rendements nets observés. Elle ne prévoit pas une rupture de régime ni la probabilité de réussite sur le site.</p></details></section>
<section id="points"><small>06 &nbsp; Barème</small><h2>Simuler des points hypothétiques</h2>
<p>Le Sharpe utilise tous les rendements horaires du capital, frais compris, y compris les heures sans exposition. Calcul avec l’écart-type d’échantillon et le facteur √(252 × 12). Le site borne le Sharpe de −10 à +10. Le rendement départage les égalités. Le Practice rapporte toujours zéro point officiel.</p>
<label>Sharpe du bot<input id="sr" type="number" step=".01" value="3.74"></label>
<label>Trades clôturés<input id="tr" type="number" min="0" step="1" value="99"></label>
<label>SR bas fictif<input id="lo" type="number" min="-10" max="10" step=".1" value="-2"></label>
<label>SR haut fictif<input id="hi" type="number" min="-10" max="10" step=".1" value="5"></label>
<output id="score"></output>
<p>Le barème interpole entre 1 et 100 points, ou 50 à bornes égales. Il multiplie ensuite par min(1, trades / 8). Un trade doit traverser une bougie entière avant clôture. Les bornes proviennent des équipes classées actives avec huit trades ou plus, ou de toutes les équipes classées actives si aucune n’atteint ce seuil. Les équipes hors compétition ne fixent pas les bornes.</p></section>
<section><small>07 &nbsp; Passage à la plateforme</small><h2>Deux bots, un seul compte</h2>
<p>Chaque bot utilise sa propre clé. Si l’un est long de 2 lots et l’autre court de 2, la position nette est nulle mais l’exposition brute représente 4 lots. Les deux paient les frais. Le Sharpe et le décompte officiel portent sur le compte de l’équipe. Les résultats des bots ne s’additionnent pas directement.</p>
<p class="note warn">Le programme démarre par défaut en relecture locale. Seul un lancement explicite en mode ordres avec une clé dédiée peut agir sur le Practice. Couper un programme ou désactiver un bot laisse ses positions ouvertes. Vérifier la position du bot avant de fermer quoi que ce soit sur le compte commun.</p>
<p><a href="strategies/avancees/Comparatif.html">Comparatif des modèles</a> · <a href="README.md">Mode d’emploi</a> · <a href="results/tests.txt">Contrôles automatisés</a></p></section>
<footer>Fat Fingers · Usage interne · Archive muniquant_qualifier_history_practice_s01.zip, AI_BOT_GUIDE.md, guide officiel p. 3 et simulations Python locales. Les graphiques utilisent exclusivement les données historiques.</footer></main>
<script>
function calc(){
const [s,t,l,h]=Array.from(document.querySelectorAll('input'),e=>e.valueAsNumber);
const out=document.getElementById('score');
if(![s,t,l,h].every(Number.isFinite)||l>h||l< -10||h>10||t<0||!Number.isInteger(t)){out.textContent='Vérifier les bornes et le nombre de trades.';return}
const r=Math.max(-10,Math.min(10,s));
const raw=l===h?50:Math.min(100,Math.max(1,1+99*(r-l)/(h-l)));
out.textContent=(raw*Math.min(1,t/8)).toFixed(2).replace('.',',')+' points théoriques sur 100';
}
document.addEventListener('input',calc);calc()
</script></html>"""
    assert audit["rolling"]==239 and round(latest.sr,2)==3.74
    (OUT.parent/"Rapport.html").write_text(page,encoding="utf-8")

if __name__=="__main__":
    render()
