"""Rapport autonome. Uniquement des agrégats, aucun flux ou identifiant."""
import csv
import json
from pathlib import Path
import statistics
from .study import OUT

def read(path):
    with path.open(encoding="utf-8",newline="") as file:
        return list(csv.DictReader(file))


def payload(out):
    manifest = json.loads((out/"selection.json").read_text(encoding="utf-8"))
    data = {k:manifest[k] for k in ("blocks","hold","mode","fixed","plans","checks","simulations","separate")}
    table = []
    for row in read(out/"classement.csv"):
        table.append({k:(v if k in ("mode","kind","period","family") else
                         v=="True" if k=="valid" else round(float(v),5)) for k,v in row.items()})
    data["scores"] = table
    data["stability"] = read(out/"stabilite.csv")
    data["choices"] = read(out/"choix.csv")
    data["ci"] = {r["model"]:[round(float(r[k]),4) for k in ("delta","bas95","haut95","bas_sim","haut_sim")]
                  for r in read(out/"incertitude.csv") if int(r["jours"])==5}
    net = read(out/"simultanes.csv")
    routes = []
    cut = data["blocks"]-data["hold"]
    for period in ("construction","controle","ensemble"):
        agg = {}
        for r in net:
            if period!="ensemble" and (int(r["bloc"])<=cut)!=(period=="construction"):
                continue
            agg.setdefault((r["mode"],r["route"]),[]).append(r)
        for (m,route),group in agg.items():
            obj = dict(mode=m,route=route,period=period,n=int(group[0]["n"]))
            for k in ("sr_net","sr","gain_frais","heures_egales","fills","fills_net","rejets","above_two"):
                values = [float(t[k]) for t in group]
                obj[k] = round(statistics.mean(values),4) if k.startswith("sr") else round(sum(values),3)
            routes.append(obj)
    data["routes"] = routes
    return data


def build(out=OUT):
    out=Path(out)
    data=payload(out)
    html=PAGE.replace("__DATA__",json.dumps(data,ensure_ascii=True,allow_nan=False).replace("<",r"\u003c"))
    dest=out/"Rapport_V5.html"
    dest.write_text(html,encoding="utf-8",newline="\n")
    return dest


PAGE="""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Fat Fingers | Laboratoire V5</title><style>
*{box-sizing:border-box}body{margin:0;color:#132f43;background:#edf2f4;font:15px/1.53 "Segoe UI",sans-serif}main,header>div{max-width:1180px;padding:22px;margin:auto}
header{background:#102c40;color:white;border-bottom:5px solid #11b5a8}header>div{padding-block:31px}
header b{font-size:12px;letter-spacing:2px;color:#75efda}h1{font-size:clamp(28px,5vw,46px);margin:7px 0;letter-spacing:-.043em}
section{padding:21px;border-radius:12px;border:1px solid #d5e0e5;background:white;margin-bottom:16px}
h2{font-size:21px;margin:0 0 6px}p{margin:7px 0 14px;color:#436073}small,label{font-size:13px;color:#446173}
.row,.stats{display:flex;flex-wrap:wrap;gap:12px;margin:13px 0;align-items:end}
select,input{font:inherit;font-weight:600;display:block;padding:9px;max-width:100%;margin-top:5px;border:1px solid #bfd2da;border-radius:7px;color:#132f43;background:white}
.stats>div{flex:1;background:#e9f6f3;padding:14px;min-width:145px;border-radius:8px}.stats b{font-size:24px;color:#006e65;display:block}
.warn{padding:13px;background:#fff5e8;border-left:4px solid #d28538;color:#784013}
.scroll{overflow:auto;max-height:510px}table{border-collapse:collapse;white-space:nowrap;font-size:13px;width:100%;font-variant-numeric:tabular-nums}
th{position:sticky;top:0;background:#e7eef2;font-size:12px;color:#28485e}td,th{padding:8px;text-align:right;border-bottom:1px solid #e0eaef}
td:first-child,th:first-child{text-align:left}tr:hover{background:#eff8f6}.selected{background:#dbf3ee;font-weight:600}.legacy{background:#fff6e8}
.bar{margin:10px 0;display:grid;grid-template-columns:minmax(90px,210px) 1fr 65px;align-items:center;gap:8px;font-size:13px}.bar span{overflow-wrap:anywhere}
.track{background:#edf4f6;position:relative;height:14px;border-radius:3px}.track i{display:block;position:absolute;top:0;height:100%;background:#008979}.track em{position:absolute;height:100%;border-left:1px solid #456274}
@media print{body{background:white}header{color:#102c40;background:white}section{break-inside:avoid}.scroll{max-height:none;overflow:visible}td,th{font-size:9px;padding:3px}}
</style></head>
<body><header><div><b>FAT FINGERS &nbsp; / &nbsp; MUNICH QUANT CHAMPIONSHIP &nbsp; / &nbsp; V5</b>
<h1>Quel bot aurait-on choisi à temps ?</h1><div id="intro"></div></div></header>
<main><section><h2>Choix chronologique</h2><p id="method"></p>
<div id="metrics" class="stats"></div><div class="scroll" id="choices"></div>
<p class="warn" id="warning"></p></section>
<section><h2>Comparer les stratégies à budget limité</h2>
<p>Chaque barre représente le Sharpe horaire annualisé moyen sur les blocs choisis. Le compte repart d’un million de dollars par bloc. Les coûts à chaque exécution et la liquidation finale sont inclus.</p>
<div class="row"><label>Période<select id="period"><option value="controle">Contrôle final</option><option value="construction">Construction</option><option value="ensemble">Tous les blocs</option></select></label>
<label>Exécution<select id="case"><option value="sr">2,5 pb par côté</option><option value="double">5 pb</option>
<option value="retard">2,5 pb + 1 h</option><option value="stress">5 pb + 1 h</option>
<option value="extreme">7,5 pb + 2 h</option><option value="coupure">4 pb et interruptions</option></select></label>
<label>Famille<select id="kind"><option value="">Toutes</option><option value="solo">Un spécialiste</option>
<option value="budget">Allocation avec coût</option><option value="overlay">Intrajournalier</option>
<option value="team">Deux ou trois voix</option><option value="v4">V4</option>
<option value="selection">Sélection</option></select></label>
<label>Filtrer les noms<input type="search" id="query" placeholder="Ex. rank"></label></div>
<div id="bars"></div><small id="scoreinfo"></small><div class="scroll" id="scores"></div>
<p>La colonne Sharpe suit le scénario sélectionné. Les autres colonnes décrivent l’exécution standard. Le recul est le pire des blocs et les trades indiquent le minimum d’allers-retours terminés. Un point de base (pb) vaut 0,01 %.</p>
<label>Écart avec Duo V4 sur les blocs de contrôle, en conditions standard<select id="ci"></select></label>
<p id="bounds"></p></section>
<section><h2>Deux ou trois bots sur le même compte</h2>
<p>La période suit le sélecteur précédent. Le pilote unique exécute la somme des propositions. Les pilotes distincts ont chacun leur position. Les voix sont calculées sur les mêmes données avec des frais de 2,5 pb par côté.</p>
<div class="row"><label>Ordre d’arrivée<select id="route"><option value="AB">A puis B puis C</option>
<option value="BA">Ordre inverse</option><option value="decale">B en retard de 1 h, C de 2 h</option></select></label>
<label>Nombre de pilotes<select id="count"><option value="0">Tous</option><option value="2">Deux</option><option value="3">Trois</option></select></label></div>
<div id="multi" class="scroll"></div><p>Économie = frais des pilotes séparés moins frais du pilote unique, en dollars cumulés. Si les positions diffèrent même une heure, l’écart de résultat inclut aussi le changement d’exposition. Les scénarios partagent les mêmes prix et ne peuvent pas être additionnés comme des gains indépendants.</p></section>
<section><h2>La date de départ change-t-elle le résultat ?</h2>
<p>Pour les finalistes, les blocs de contrôle sont décalés de zéro à seize semaines. Les 17 calendriers se recouvrent. Les écarts ne représentent donc pas 17 répétitions indépendantes. Cette liste de finalistes est choisie après lecture du classement.</p>
<div class="scroll" id="dates"></div><small>La dernière colonne compte les calendriers où le modèle devance Duo sous stress (frais doubles et une heure de retard).</small></section>
<section><h2>Comment lire les noms</h2>
<p><b>slow / fast / intensity</b> mesurent l’effet des annonces avec des horizons ou des variables différents. <b>rank / band / revert / fade</b> étudient le niveau du prix. <b>trend / burst / exhaustion / reaction</b> mesurent la direction, le volume ou une nouvelle récente.</p>
<p>Le signe + réunit plusieurs voix. Pour les allocations, w6 et w10 donnent respectivement 60 % et 100 % du signal d’annonces ajouté au signal de prix. s règle la pénalité de risque et f le coût d’un changement. Le dernier nombre d’une équipe ou d’un spécialiste est le seuil d’activation.</p>
<small>Étude historique exploratoire. La sélection des paramètres, les seuils de risque et le générateur du Practice peuvent limiter la généralisation à une autre session. Aucun prix ou titre d’actualité n’est incorporé à cette page.</small></section></main>
<script>
const data=__DATA__, el=k=>document.getElementById(k), show=(v,n=2)=>Number(v).toLocaleString('fr-FR',{minimumFractionDigits:n,maximumFractionDigits:n});
const table=(heads,rows)=>'<table><thead><tr>'+heads.map(h=>'<th>'+h+'</th>').join('')+'</tr></thead><tbody>'+rows.map(([style,...a])=>'<tr class="'+style+'">'+a.map(s=>'<td>'+s+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
const control=data.scores.filter(r=>r.period==='controle'),one=m=>control.find(r=>r.mode===m);
el('intro').textContent=show(data.plans,0)+' configurations   /   '+show(data.simulations,0)+' simulations centralisées   /   '+show(data.separate,0)+' simulations multi-bots';
el('method').textContent='Après '+(data.blocks-data.hold)+' blocs de construction, le choix fixe est '+data.fixed+'. Le choix glissant est recalculé avant chaque bloc sur les trois précédents au maximum. Le panneau ci-dessous résume uniquement les '+data.hold+' derniers blocs.';
el('metrics').innerHTML=[['Duo V4',one('duo').sr],['Choix fixe',one('fixe').sr],['Choix glissant',one('roulant').sr],['Glissant sous stress',one('roulant').stress]].map(([k,x])=>'<div><small>'+k+'</small><b>'+show(x,3)+'</b></div>').join('');
el('choices').innerHTML=table(['Bloc','Usage','Choix fixe','Choix glissant'],data.choices.map(c=>['',c.bloc,+c.bloc<=data.blocks-data.hold?'Construction':'Contrôle',+c.bloc<=data.blocks-data.hold?'—':c.fixe,c.roulant]));
el('warning').textContent='La règle glissante propose '+data.mode+' pour la suite de cet historique. Le meilleur résultat trié après observation bénéficie du recul. Ces données ont déjà servi aux études précédentes.';
el('ci').innerHTML=control.map(r=>'<option>'+r.mode+'</option>').join('');
el('ci').value='roulant';
function bounds(){
 const a=data.ci[el('ci').value];
 el('bounds').textContent='Écart de Sharpe '+show(a[0])+' • intervalle à 95 % ['+show(a[1])+' à '+show(a[2])+'] • bande simultanée approximative ['+show(a[3])+' à '+show(a[4])+']. Calcul par 5 000 rééchantillonnages appariés de segments de cinq séances. Un intervalle contenant zéro ne permet pas de trancher.';
}
function render(){
 const period=el('period').value,field=el('case').value,kind=el('kind').value,q=el('query').value.toLowerCase();
 const sub=data.scores.filter(r=>r.period===period&&(!kind||r.kind===kind)&&r.mode.toLowerCase().includes(q)).sort((a,b)=>b[field]-a[field]);
 const top=sub.slice(0,6),min=Math.min(0,...top.map(r=>r[field])),max=Math.max(.001,...top.map(r=>r[field])),pct=x=>100*(x-min)/(max-min);
 el('bars').innerHTML=top.map(r=>'<div class="bar"><span>'+r.mode+'</span><div class="track"><em style="left:'+pct(0)+'%"></em><i style="left:'+Math.min(pct(0),pct(r[field]))+'%;width:'+Math.abs(pct(0)-pct(r[field]))+'%;background:'+(r[field]>=0?'#007b75':'#b65628')+'"></i></div><b>'+show(r[field],3)+'</b></div>').join('');
 el('scoreinfo').textContent=sub.length+' lignes • Duo en vert, sélection chronologique en orange. La ligne fixe utilise Duo pendant la construction.';
 el('scores').innerHTML=table(['Mode','Sharpe','Net %','Recul %','Trades min.','Long %','Short %','Frais $'],sub.map(r=>[r.mode==='duo'?'selected':r.kind==='selection'?'legacy':'',r.mode,show(r[field],3),show(r.net),show(r.dd),r.trades,show(r.long_pct,1),show(r.short_pct,1),show(r.fees,0)]));
 const n=+el('count').value,route=el('route').value,total=2040*(period==='ensemble'?data.blocks:period==='controle'?data.hold:data.blocks-data.hold);
 const teams=data.routes.filter(r=>r.period===period&&r.route===route&&(!n||r.n===n)).sort((a,b)=>b.sr_net-a.sr_net);
 el('multi').innerHTML=table(['Équipe','Unique','Séparés','Économie $','Fills évités','Heures différentes','Heures > 2 lots','Refus'],teams.map(r=>['',r.mode,show(r.sr_net,3),show(r.sr,3),show(r.gain_frais),r.fills-r.fills_net,total-r.heures_egales,r.above_two,r.rejets]));
}
for(const k of ['period','case','kind','route','count'])el(k).onchange=render;
el('query').oninput=render;el('ci').onchange=bounds;
el('dates').innerHTML=table(['Mode','Minimum','Médiane','Maximum','Devant Duo','Médiane stress','Devant sous stress'],data.stability.filter(r=>r.scenario==='standard').sort((a,b)=>b.median-a.median).map(r=>{
 const other=data.stability.find(t=>t.mode===r.mode&&t.scenario==='stress');
 return [r.mode==='duo'?'selected':'',r.mode,show(r.low),show(r.median),show(r.high),r.mode==='duo'?'—':r.ahead+'/17',show(other.median),r.mode==='duo'?'—':other.ahead+'/17'];
}));
render();bounds();
</script></body></html>"""


if __name__=="__main__":
    print(build())
