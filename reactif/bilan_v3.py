"""Rapport autonome de la V3. Aucune ressource externe."""
import argparse,json
from pathlib import Path
import pandas as pd
from moteur import ROOT

def build(path):
    def records(f):
        return json.loads(f.to_json(orient='records',double_precision=6))
    data=pd.read_csv(path/'simulations.csv')
    frames=[]
    for i in sorted(data.bloc.unique()):
        d=pd.read_csv(path/f'bloc_{i:02d}.csv.gz')
        frames.append([records(d.iloc[11::12][['stamp','consensus_equity','consensus_intra_equity']]),
                       records(d.loc[d.consensus_intra_lots.diff().fillna(0)!=0,
                        ['stamp','mid','news_count','common_bp','price_bp','pulse_bp','vol_ratio','consensus_intra_lots','consensus_intra_equity']])])
    ab=records(pd.read_csv(path/'contributions.csv'))
    votes=records(pd.read_csv(path/'selection.csv')[['bloc','mode']])
    payload=json.dumps([records(data),frames,ab,votes],allow_nan=False).replace("<",r"\u003c")
    (path/"Rapport_V3.html").write_text(HTML.replace("__DATA__",payload),encoding="utf-8")

HTML="""<!doctype html><html lang="fr"><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Fat Fingers · V3</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#142c3e;background:#f2f5f6;font:15px/1.48 'Segoe UI',sans-serif;font-variant-numeric:tabular-nums}main{max-width:1120px;padding:22px;margin:auto}header{background:#10293b;color:#fff;padding:18px 0}
h1{font:36px Georgia;margin:13px 0 7px}h2{font-size:20px;margin:0 0 8px}p{color:#4d6473;margin:7px 0 14px}header p{color:#c1d9e3}header small{color:#63e2bf;font-weight:700;letter-spacing:1.75px}
small{color:#4c6578;font-size:13px}section{background:white;padding:22px;border:1px solid #dfe7ea;border-radius:12px;margin-bottom:16px}.row{display:flex;gap:12px;justify-content:space-between;align-items:center;flex-wrap:wrap}
select,button{padding:7px 12px;color:#183748;background:white;border-radius:5px;border:1px solid #b9c9d4;font:inherit;cursor:pointer}select:hover,button:hover{background:#eff8f5}
.kpi{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin:12px 0}.kpi div{padding:13px;background:#edf6f5;border-radius:8px}.kpi b{display:block;color:#07695e;font-size:22px}
.scroll{overflow:auto}table{border-collapse:collapse;white-space:nowrap;width:100%;font-size:14px}th,td{text-align:right;border-bottom:1px solid #e0eaef;padding:8px 10px}th:first-child,td:first-child{text-align:left}th{color:#42596d;font-weight:600;background:white;position:sticky;top:0}tr.pick{background:#def6ec}b{color:#086e61}svg{display:block;width:100%}.purple{color:#6454a6}#scroll{max-height:300px}#chart{min-width:540px}
</style>
<header><main><small>FAT FINGERS   /   LABORATOIRE V3   /   DONNÉES HISTORIQUES</small>
<h1>Quand les nouvelles changent la position</h1><p id="subtitle"></p></main></header>
<main><section><div class="row"><h2>Comparaison des modèles</h2><div><select id="window" aria-label="Période"></select> <select id="scenario" aria-label="Scénario">
<option value="normal">Coût de 2,5 pb par côté</option><option value="cout">Frais doublés</option><option value="retard">Retard de 1 heure</option><option value="stress">Frais doublés et retard</option></select></div></div>
<p id="selection"></p><div class="scroll"><table><thead><tr><th>Stratégie</th><th>Sharpe moyen</th><th>Rendement moyen</th><th>Pire recul</th><th>Trades min.</th><th>Coût moyen</th></tr></thead><tbody id="rank"></tbody></table></div>
<small>La ligne verte identifie la variante retenue après l’historique. « Sélection passée » rejoue la décision prise avant chaque fenêtre, sur les résultats antérieurs uniquement. Le modèle a été conçu sur cet historique.</small></section>
<section><div class="row"><h2>Les deux règles de consensus</h2><select id="block" aria-label="Bloc de comparaison"></select></div>
<p><b>● Quotidienne</b> &nbsp; <b class="purple">● Horaire</b> &nbsp;·&nbsp; Rendement cumulé à chaque clôture journalière, en conditions normales</p>
<div class="scroll"><svg id="chart" viewBox="0 0 970 232" aria-label="Rendement net de deux portefeuilles sur 170 jours" role="img"></svg></div>
<div class="kpi" id="kpi"></div>
<small>Indicateurs de la variante horaire. Les exécutions d’un même sens peuvent former un seul trade. Les positions nulles sont incluses dans le calcul du Sharpe.</small></section>
<section><h2>Quelle information a été utile ?</h2><p>Une seule composante est retirée à la fois, sans recalibrer les autres. Le tableau suit la période choisie en haut, avec les frais normaux.</p>
<div class="scroll"><table><thead><tr><th>Variante horaire</th><th>Sharpe</th><th>Écart au complet</th><th>Gain moyen</th><th>Trades minimum</th></tr></thead><tbody id="ab"></tbody></table></div>
<small>Un écart négatif indique que le retrait réduit le Sharpe observé. Les écarts ne prouvent pas que la relation persiste sur un autre marché.</small></section>
<section><div class="row"><h2>Journal des changements de la variante horaire</h2><label><input id="intra" type="checkbox" checked> En séance seulement</label></div>
<p id="details"></p><div class="scroll" id="scroll"><table><thead><tr><th>Ouverture</th><th>Prix</th><th>Annonces</th><th>Signal jour</th><th>Retour moyen</th><th>Signal 3 h</th><th>Volatilité</th><th>Lots</th></tr></thead><tbody id="log"></tbody></table></div>
<small>Les signaux sont en points de base. Le nombre d’annonces correspond à la première heure d’utilisation. Le signal journalier peut persister en l’absence de nouvelle annonce. Une variation du nombre de lots peut venir du contrôle de risque.</small></section>
<small>Usage interne · Portefeuille fictif de 1 M USD · Résultats avant le direct · Aucun accès au compte</small></main>
<script>
const [data,frames,ab,votes]=__DATA__;
const get=id=>document.getElementById(id), F=(x,n=2)=>Number(x).toLocaleString('fr-FR',{minimumFractionDigits:n,maximumFractionDigits:n});
const labels={prix:'Prix seuls',annonces:'Annonces seules',jour_v3:'Effets journaliers',regime:'Experts adaptatifs',horaire:'Experts horaires',prudent:'Experts à seuil',rupture:'Rupture quotidienne',rupture_intra:'Rupture horaire',consensus:'Consensus quotidien',consensus_intra:'Consensus horaire',choix_passe:'Sélection passée',cash:'À plat'};
const names={complet:'Modèle complet',sans_news_jour:'Sans annonces d’ouverture',sans_news_intra:'Sans annonces en séance',sans_ajustement_intra:'Sans ajustement horaire',sans_filtre_vol:'Sans filtre de volatilité horaire',sans_retour_moyenne:'Sans retour à la moyenne'};
const total=frames.length, winner=votes.at(-1).mode, mean=(d,x)=>d.reduce((s,r)=>s+r[x],0)/d.length;
for(const n of new Set([Math.min(3,total),total]))get('window').add(new Option(n===total?'Toutes les périodes':n+' derniers blocs',n));
for(let i=total;i>0;i--)get('block').add(new Option('Bloc '+i+' · '+data.find(x=>x.bloc===i).date,i));
get('subtitle').textContent=total+' fenêtres de 170 jours · '+data.length+' simulations · Quatre scénarios de coût et de délai';
get('selection').textContent='Choix automatique pour la suite de ce marché synthétique — '+labels[winner]+'. Le choix dépend aussi des résultats sous contrainte et du minimum de huit trades.';
function table(id,arr){get(id).innerHTML=arr.map(([k,...a])=>'<tr class="'+(k===winner||k==='complet'?'pick':'')+'"><td>'+(labels[k]||names[k])+'</td>'+a.map(z=>'<td>'+z+'</td>').join('')+'</tr>').join('')}
function ranks(){
 const cutoff=total-Number(get('window').value),sub=data.filter(x=>x.bloc>cutoff&&x.scenario===get('scenario').value);
 const rank=Array.from(new Set(sub.map(x=>x.mode))).map(k=>{let s=sub.filter(x=>x.mode===k);return [k,mean(s,'sr'),F(mean(s,'net_pct'))+' %',F(Math.max(...s.map(x=>x.dd_pct)))+' %',Math.min(...s.map(x=>x.trades)),F(mean(s,'fees'),0)+' $']});
 rank.sort((a,b)=>b[1]-a[1]);rank.forEach(r=>r[1]=F(r[1]));table('rank',rank);
 let base=mean(ab.filter(x=>x.bloc>cutoff&&x.version==='complet'),'sr');
 table('ab',Object.keys(names).map(k=>{let d=ab.filter(x=>x.bloc>cutoff&&x.version===k);return [k,F(mean(d,'sr')),F(mean(d,'sr')-base),F(mean(d,'net_pct'))+' %',Math.min(...d.map(x=>x.trades))]}))
}
function chart(){
 const b=+get('block').value,[series,events]=frames[b-1],s=data.find(x=>x.bloc===b&&x.scenario==='normal'&&x.mode==='consensus_intra');
 const lines=['consensus_equity','consensus_intra_equity'].map(k=>[0,...series.map(x=>x[k]/10000-100)]);
 let lo=Math.floor(Math.min(...lines.flat())),hi=Math.max(1,Math.ceil(Math.max(...lines.flat()))),y=v=>196-174*(v-lo)/(hi-lo),X=i=>58+890*i/170,svg='';
 for(let i=0;i<=4;i++){let v=lo+i*(hi-lo)/4;svg+='<path stroke="#d7e3ea" d="M58 '+y(v)+'H948"/><text x="50" y="'+(y(v)+4)+'" text-anchor="end" fill="#466074" font-size="12">'+F(v,1)+' %</text>'}
 for(let i of [0,34,68,102,136,170])svg+='<text x="'+X(i)+'" y="218" text-anchor="middle" fill="#456174" font-size="12">J'+i+'</text>';
 lines.forEach((v,j)=>svg+='<polyline fill="none" stroke="'+['#086e61','#6454a6'][j]+'" stroke-width="2.1" points="'+v.map((p,i)=>X(i)+','+y(p)).join(' ')+'"/>');
 get('chart').innerHTML=svg;
 get('kpi').innerHTML=[['Sharpe',F(s.sr)],['Trades gagnants',F(s.gagnants_pct,1)+' %'],['Trades terminés',s.trades],['Temps long / short',F(s.long_pct,1)+' / '+F(s.short_pct,1)+' %'],['Ajustements en séance',s.intraday]].map(([k,v])=>'<div><small>'+k+'</small><b>'+v+'</b></div>').join('');
 const rows=events.filter(x=>!get('intra').checked||!x.stamp.endsWith('08:00'));
 get('details').textContent='Bloc '+b+' · '+rows.length+' changements affichés, hors liquidation finale.';
 get('log').innerHTML=rows.map(x=>'<tr>'+[x.stamp,F(x.mid,1),x.news_count,F(x.common_bp),F(x.price_bp),F(x.pulse_bp),F(x.vol_ratio)+' ×',x.consensus_intra_lots].map(a=>'<td>'+a+'</td>').join('')+'</tr>').join('');
}
get('window').onchange=get('scenario').onchange=ranks;get('block').onchange=get('intra').onchange=chart;ranks();chart();
</script></html>"""
if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--out",type=Path,default=ROOT/"resultats/v3")
    build(cli.parse_args().out)
