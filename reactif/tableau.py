"""Rapport de validation autonome. Les deux bornes des concurrents restent hypothétiques."""
from pathlib import Path
import argparse
import json
import pandas as pd

def write(out):
    data=pd.read_csv(out/"scenarios.csv")
    intervals=pd.read_csv(out/"incertitude.csv")
    payload=json.dumps([json.loads(data.to_json(orient='records')),json.loads(intervals.to_json(orient='records'))],
                       ensure_ascii=False,allow_nan=False).replace("<",r"\u003c")
    (out/"Evaluation.html").write_text(PAGE.replace("@PAYLOAD",payload),encoding="utf-8")

PAGE="""<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Fat Fingers · Évaluation quantitative</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#142d40;background:#edf2f5;font:15px/1.5 'Segoe UI',sans-serif}
main{max-width:1180px;padding:24px;margin:auto}header{background:#102b3b;color:white;padding:8px 0}
h1{font:36px Georgia;margin:14px 0}h2{font-size:20px;margin:0 0 10px}p{margin:6px 0 12px;color:#496377}
header p{color:#d5e0e8}small{font-size:13px;color:#476174}header small{color:#6be4bf;letter-spacing:2px}
section{padding:21px 24px;margin-bottom:16px;background:white;border-radius:12px;border:1px solid #d6e0e6}
.flex{display:flex;flex-wrap:wrap;gap:12px;align-items:end;justify-content:space-between}
input,select{display:block;color:#15394a;font:inherit;border:1px solid #bacbd6;padding:6px 9px;border-radius:5px;background:white;margin-top:3px}
input{width:93px}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;white-space:nowrap}td,th{padding:8px;border-bottom:1px solid #e1eaef;text-align:right}td:first-child,th:first-child{text-align:left}
th{font-size:13px;color:#496377}tr.active{background:#def4ed}tbody tr{cursor:pointer}tbody tr:hover{background:#eef6fa}
button{color:#006d60;border:none;background:none;cursor:pointer;font:inherit;text-align:left;padding:0}
#heat{display:grid;grid-template-columns:repeat(auto-fit,minmax(95px,1fr));gap:5px;margin:16px 0}
#heat div{border-radius:8px;padding:11px 8px;text-align:center}#heat b{font-size:22px;display:block}
#range{color:#006c5a;font-weight:600}b{font-variant-numeric:tabular-nums}a{color:#006c5a}
</style>
<header><main><small>FAT FINGERS &nbsp; / &nbsp; MUNICH QUANT CHAMPIONSHIP &nbsp; / &nbsp; HISTORIQUE</small>
<h1>Quel modèle résiste aux frais et au retard ?</h1><p id="subtitle"></p></main></header>
<main><section><div class="flex">
<label>Période<select id="nb"></select></label>
<label>Exécution<select id="mode"><option value="normal">2,5 pb par côté</option><option value="cout">Frais doublés</option><option value="retard">Retard de 1 h</option><option value="stress">Frais doublés + retard de 1 h</option></select></label>
<label>Sharpe bas<input type="number" step=".5" min="-10" max="10" value="-2" id="low"></label>
<label>Sharpe haut<input type="number" step=".5" min="-10" max="10" value="3" id="high"></label>
<label>Trier par<select id="sort"><option value="sr">Sharpe</option><option value="pts">Points simulés</option><option value="gain">Rendement</option></select></label>
</div><p id="bounds"></p><small>Les bornes -2 et +3 reprennent l’exemple du guide. Les bornes du classement réel sont inconnues. Chaque fenêtre est notée séparément avant calcul de la moyenne.</small></section>
<section><h2 id="title"></h2><p id="desc"></p><div id="heat"></div>
<p id="range"></p><small>Chaque case indique le Sharpe brut du bloc, son rendement net et le nombre de trades terminés. Les intervalles utilisent des segments appariés de cinq jours. Les modèles ont déjà été étudiés sur ces données.</small></section>
<section><h2>Comparaison des portefeuilles simulés</h2><p>Cliquer sur un modèle pour voir ses périodes. Les colonnes de recul et de trades indiquent les extrêmes observés, les autres colonnes des moyennes.</p>
<div style="overflow:auto"><table><thead><tr><th>Modèle</th><th>Sharpe</th><th>Gain net</th><th>Pire recul</th><th>Trades min.</th><th>Frais USD</th><th>Points simulés</th></tr></thead><tbody id="matrix"></tbody></table></div>
<p>Chaque test commence à 1 M USD. Les séries comprennent les heures à plat et les coûts. Un Sharpe nul est affiché par convention en l’absence de variation. Le plafond de ±10 s’applique au calcul des points. Moins de huit trades réduisent les points par le facteur trades / 8.</p>
<small>Usage interne • Données synthétiques antérieures au direct • Les variantes S17 sont propres au Practice • Aucun ordre transmis.</small></section></main>
<script>
const [data,ci]=@PAYLOAD;
const E=k=>document.getElementById(k),F=(x,n=2)=>Number(x).toLocaleString('fr-FR',{minimumFractionDigits:n,maximumFractionDigits:n});
const labels={cash:'À plat',long1:'Un lot acheteur',reactif:'Réactif initial',jour:'Quotidien',dma_fixe:'Experts adaptatifs',dma_vol:'Experts + volatilité',arbres:'ExtraTrees',mix_jour:'Ensemble quotidien',mix_intra:'Ensemble horaire',mix_ohlc:'Ensemble OHLC · recherche',s17:'S17',s17_vol:'S17 + volatilité',s17_adapt:'S17 + experts',selection:'Sélection sur le passé'};
const notes={s17:'Règle du Practice sur les stocks et le retour à la moyenne, sans incident de connexion.',s17_vol:'S17 ajusté selon la variance passée du jour de semaine.',s17_adapt:'Décision horaire entre cinq tailles de position avec risque et coût de changement.',jour:'Régression régularisée sur le calendrier et les événements.',reactif:'Deux régressions et une règle à seuils en séance.',dma_fixe:'Les poids des prévisions évoluent après chaque clôture quotidienne.',dma_vol:'Le modèle réduit le risque lorsque la variance du jour augmente.',arbres:'160 arbres aléatoires réentraînés avant chaque fenêtre.',mix_intra:'Ensemble quotidien complété par une prévision à trois heures et un coût de rotation.',mix_jour:'60 % d’experts adaptatifs et 40 % d’arbres.',mix_ohlc:'Recherche uniquement. Les hauts, bas et spreads de la bougie précédente ne sont pas garantis en direct.',selection:'Le choix utilise uniquement les performances des fenêtres précédentes. Les deux premières utilisent le modèle quotidien.',cash:'Contrôle de la comptabilité et du score nul.',long1:'Témoin directionnel avec un seul aller-retour.'};
const total=Math.max(...data.map(x=>x.bloc)),ref=ci[0].ref;
let current=ref;
for(const n of [...new Set([Math.min(3,total),total])])E('nb').add(new Option(n===total?'Toutes les périodes':n+' derniers blocs',n));
E('subtitle').textContent=total+' fenêtres successives de 170 jours · '+data.length+' simulations · Quatre scénarios d’exécution';
function score(s,t,a,b){let v=Math.min(10,Math.max(-10,s));return Math.round(100*Math.min(1,t/8)*Math.min(100,Math.max(1,a===b?50:1+99*(v-a)/(b-a)))+1e-8)/100}
function paint(){
 const n=+E('nb').value,mode=E('mode').value,a=+E('low').value,b=+E('high').value;
 let ok=E('low').value!==''&&E('high').value!==''&&a<=b&&a>=-10&&b<=10;
 E('bounds').textContent=ok?'':'Choisir deux bornes ordonnées entre -10 et 10.';
 const d=data.filter(x=>x.scenario===mode&&x.bloc>total-n),summary=[];
 for(let key of new Set(d.map(x=>x.model))){
  let rows=d.filter(x=>x.model===key);
  let mean=f=>rows.reduce((s,x)=>s+f(x),0)/rows.length;
  summary.push({key,sr:mean(x=>x.sr),gain:mean(x=>x.net_pct),dd:Math.max(...rows.map(x=>x.dd_pct)),trades:Math.min(...rows.map(x=>x.trades)),fees:mean(x=>x.fees),pts:ok?mean(x=>score(x.sr,x.trades,a,b)):0});
 }
 let sort=E('sort').value;summary.sort((x,y)=>y[sort]-x[sort]||y.gain-x.gain);
 E('matrix').innerHTML=summary.map(x=>'<tr data-key="'+x.key+'" class="'+(current===x.key?'active':'')+'"><td><button>'+labels[x.key]+'</button></td><td>'+F(x.sr)+'</td><td>'+F(x.gain)+' %</td><td>'+F(x.dd)+' %</td><td>'+x.trades+'</td><td>'+F(x.fees,0)+'</td><td>'+(ok?F(x.pts):'—')+'</td></tr>').join('');
 E('title').textContent=labels[current]+' · Sharpe par période';E('desc').textContent=notes[current];
 E('heat').innerHTML=d.filter(x=>x.model===current).map(x=>'<div style="background:'+(x.sr<0?'#ffe9e2':x.trades<8?'#fff4d8':'#e0f3ed')+'"><small>'+x.debut+'</small><b>'+F(x.sr)+'</b>'+F(x.net_pct)+' %<br>'+x.trades+' trades'+(current==='selection'?'<br><small>'+labels[x.choix]+'</small>':'')+'</div>').join('');
 const stat=ci.find(x=>x.model===current&&x.blocs===n&&x.jours===5);
 E('range').textContent=mode==='normal'&&stat&&current!==ref?'Écart de Sharpe face à '+labels[ref]+' de '+F(stat.delta)+' · intervalle descriptif à 95 % ['+F(stat.bas95)+' à '+F(stat.haut95)+'] · bande simultanée ['+F(stat.bas_sim)+' à '+F(stat.haut_sim)+']':'';
}
E('matrix').onclick=e=>{let r=e.target.closest('tr');if(r){current=r.dataset.key;paint()}};
for(let key of ['nb','mode','low','high','sort'])E(key).oninput=paint;
paint();
</script></html>"""

if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--out",type=Path,default=Path(__file__).parent/"resultats/validation")
    write(cli.parse_args().out)
