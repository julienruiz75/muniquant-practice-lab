"""Rapport autonome. Pas de requête distante, aucun secret ni prix du live."""
import argparse
import json
from pathlib import Path
import pandas as pd
from moteur import ROOT

def rows(f):
    return json.loads(f.to_json(orient="records",double_precision=7))

def build(out):
    from .diagnostic import examine,Unavailable
    meta=json.loads((out/"selection.json").read_text(encoding="utf-8"))
    count=meta["blocks"]
    df=pd.read_csv(out/"scenarios.csv")
    if len(df)!=meta["scenarios"]:
        raise ValueError("Étude incomplète")
    old=ROOT/"resultats/validation"
    if (old/"audit.json").exists() and json.loads((old/"audit.json").read_text())["hashes"]==meta["hashes"]:
        other=pd.read_csv(old/"scenarios.csv").rename(columns={"model":"mode"})
        df=pd.concat([df,other[other["mode"]=="s17"][df.columns]])
    demo=[]
    for i in range(1,count+1):
        block=pd.read_csv(out/f"bloc_{i:02d}.csv.gz").iloc[11::12]
        demo.append(rows(pd.DataFrame({"date":block.stamp.str[:10],**{
            mode:100*(block[mode+"_capital"]/1e6-1)
            for mode in ("duo","rotation","selection","structure_intra","consensus","adaptatif")}})))
    rng=pd.read_csv(out/"perturbations.csv.gz")
    risk={}
    for n in {count,min(3,count)}:
        gr=rng[rng.bloc>count-n].groupby("mode")
        means=gr.sr.mean()
        risk[n]={k:round(float(v),3) for k,v in means.items()}
    ci=pd.read_csv(out/"intervalles.csv")
    diag={}
    try:
        attr,ctrl=examine(out)
        for n in {count,min(3,count)}:
            sub=attr[attr.bloc>count-n].groupby("expert").sum().reset_index()
            test=ctrl[(ctrl.bloc>count-n)&(ctrl.semaines>0)]
            avg=test.groupby(["decalage","semaines"]).sr.mean().groupby(level=0).agg(["median","max"])
            diag[n]=dict(attr=rows(sub),check=rows(avg.reset_index()))
    except Unavailable as e:
        print(e)
    data=dict(meta={k:meta[k] for k in ("mode","first","last","news","hours","blocks","scenarios","disturbances")},
              sims=rows(df),pairs=rows(pd.read_csv(out/"compensation.csv")),diag=diag,
              choices=pd.read_csv(out/"choix.csv").choice.tolist(),risk=risk,paths=demo,
              ci=rows(ci[(ci.model=="duo")&(ci.jours==5)&ci.ref.isin(["consensus","s17"])]))
    html=PAGE.replace("__JSON__",json.dumps(data,ensure_ascii=True,allow_nan=False).replace("<",r"\u003c"))
    dest=out/"Rapport_V4.html"
    dest.write_text(html,encoding="utf-8")
    return dest

PAGE="""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Fat Fingers | Laboratoire V4</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#142d44;background:#eff3f6;font:15px/1.5 "Segoe UI",sans-serif}main,header>div{max-width:1180px;margin:auto;padding:20px}
header{background:#09263c;color:#fafcff;border-bottom:5px solid #08ac9c}header>div{padding-block:34px}
h1{font-size:clamp(28px,5vw,46px);margin:8px 0;letter-spacing:-.04em}h2{font-size:22px;letter-spacing:-.02em;margin:0 0 6px}
aside{font-size:12px;font-weight:bold;letter-spacing:.14em;color:#67ddcc}header p{margin:4px 0;color:#cfe1f2}
section{background:white;border:1px solid #dee5ec;border-radius:14px;padding:22px;margin-bottom:16px;break-inside:avoid}
.bar,.cards{display:flex;gap:14px;flex-wrap:wrap;align-items:end;margin:0 0 16px}
label,small,p{color:#516579}label,small{font-size:13px}select{display:block;font:inherit;font-weight:600;max-width:100%;margin-top:4px;padding:9px;color:#0c314d;background:white;border:1px solid #bbcdd8;border-radius:8px}
.cards>div{background:#e8f7f4;padding:14px;border-radius:10px;flex:1;min-width:145px}.cards b{display:block;font-size:23px;color:#006e65;font-variant-numeric:tabular-nums}
.scroll{overflow:auto}table{width:100%;border-collapse:collapse;white-space:nowrap;font-size:14px;font-variant-numeric:tabular-nums}
th,td{text-align:right;border-bottom:1px solid #e6ecf0;padding:8px}th{font-size:12px;text-transform:uppercase;letter-spacing:.03em;color:#4f6272;background:#f3f6f9}
td:first-child,th:first-child{text-align:left}tr.chosen{background:#e7f7f4;color:#00685e;font-weight:600}tr.legacy{background:#fff6e6}
tr:hover{background:#e9f1fb}#plot{width:100%;height:auto;max-height:350px}.cyan{color:#007e75}.orange{color:#b3440c}
#readout{background:#eef3f8;border-radius:6px;padding:10px;text-align:center;font-variant-numeric:tabular-nums}input{width:100%;accent-color:#008779}
.warn{border-left:4px solid #d88a26;background:#fff8e9;padding:12px 16px}
@media print{body{background:white}header{background:white;color:#09263c}header p,aside{color:#143858}section{padding:9px}.scroll{overflow:visible}th,td{font-size:10px;padding:4px}}
</style></head>
<body><header><div><aside>FAT FINGERS &nbsp; / &nbsp; MUNICH QUANT CHAMPIONSHIP &nbsp; / &nbsp; V4</aside>
<h1>Un compte, plusieurs spécialistes</h1>
<p id="meta"></p><p>Simulation locale sur l’historique fourni • aucun résultat de la session en direct</p>
</div></header><main>
<div class="bar"><label>Échantillon<select id="n"></select></label>
<label>Exécution par côté et délai en heures simulées<select id="scenario">
<option value="normal">Standard · 2,5 pb</option><option value="cout">Double coût · 5 pb</option>
<option value="retard">2,5 pb + 1 h</option><option value="stress">5 pb + 1 h</option>
<option value="retard2">2,5 pb + 2 h</option><option value="extreme">7,5 pb + 2 h</option></select></label>
<label>Deux spécialistes à comparer<select id="pair"><option value="duo">Annonces et prix</option>
<option value="duo_arbres">Annonces et arbres</option><option value="duo_ia">Arbres et réseaux</option></select></label></div>
<section><h2>Faut-il envoyer les ordres séparément ?</h2>
<p>Chaque spécialiste propose jusqu’à un lot dans chaque sens. Le pilote unique additionne les cibles avant de passer un ordre. Les deux pilotes exécutent chacun leur variation de position sur le même compte.</p>
<div id="metrics" class="cards"></div><div class="scroll" id="versus"></div>
<p id="detail"></p><small>Les totaux portent sur les blocs choisis. Le Sharpe et le rendement sont des moyennes par bloc. Un ordre exécuté et un aller-retour terminé sont deux mesures différentes.</small></section>
<section><h2>Duo • d’où viennent les gains ?</h2>
<p>Scénario standard uniquement, sur les blocs choisis. Le spécialiste des annonces et celui des prix se partagent à égalité les frais économisés. Le profit brut est ventilé par sens avant compensation des positions.</p>
<div class="scroll" id="attr"></div><p id="control"></p>
<small>Contrôle de calendrier • on décale les décisions de 1 à 33 semaines dans chaque bloc, en rebouclant à la fin. Chaque décalage conserve les jours de semaine. Ce contrôle artificiel n’est ni une stratégie exécutable ni un test de significativité.</small></section>
<section><h2>Choisir avant de connaître le résultat</h2>
<p id="pick" class="warn"></p><div id="folds" class="scroll"></div>
<p id="band"></p><small>Écarts de Sharpe moyens avec intervalles descriptifs à 95 % par rééchantillonnage apparié de segments de cinq jours. Les variantes ont été développées sur cet historique. Aucun intervalle ne corrige entièrement ce biais.</small></section>
<section><h2>Trajectoires nettes sur 170 séances</h2><p>Graphique indépendant des filtres précédents, toujours en exécution standard. Rendements cumulés à la clôture de chaque journée, en % du million de dollars initial.</p>
<div class="bar"><label>Bloc<select id="block"></select></label>
<label class="cyan">Courbe verte<select id="lineA"></select></label><label class="orange">Courbe orange<select id="lineB"></select></label></div>
<svg viewBox="0 0 960 295" role="img" aria-label="Rendement net par jour" id="plot"></svg>
<input type="range" min="0" max="169" value="169" id="day" aria-label="Séance à lire"><div id="readout"></div></section>
<section><h2>Classement des stratégies</h2><p>Moyennes par bloc pour le scénario choisi. Le recul maximal est le pire des blocs et le nombre de trades est le minimum observé. La dernière colonne mesure le Sharpe moyen sous perturbations aléatoires, indépendamment du scénario choisi.</p>
<div class="scroll" id="ranking"></div><p><b>selection</b> suit la règle de choix chronologique. <b>consensus</b> reprend la V3. Les modèles <b>_intra</b> peuvent modifier le risque en séance. <b>_separe</b> simule deux pilotes. <b>s17</b>, si affiché, est le repère historique spécifique au Practice, hors sélection V4.</p>
<small>Sharpe annualisé sur les rendements horaires nets, heures à plat incluses. Le classement du jeu dépend aussi des autres équipes et du nombre d’allers-retours terminés. En dessous de huit, le coefficient de participation est réduit. Les perturbations réutilisent les mêmes prix et ne constituent pas des marchés indépendants.</small></section>
</main><script>
const data=__JSON__, meta=data.meta, N=meta.blocks, el=id=>document.getElementById(id);
const fmt=(x,n=2)=>x==null?'—':Number(x).toLocaleString('fr-FR',{minimumFractionDigits:n,maximumFractionDigits:n});
const sum=(a,k)=>a.reduce((s,r)=>s+r[k],0), avg=(a,k)=>sum(a,k)/a.length;
const table=(heads,rows)=>'<table><thead><tr>'+heads.map(h=>'<th>'+h+'</th>').join('')+'</tr></thead><tbody>'+rows.map(([style,...cells])=>'<tr class="'+style+'">'+cells.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
const option=(v,t)=>'<option value="'+v+'">'+t+'</option>';
el('meta').textContent=meta.first.slice(0,10)+' au '+meta.last.slice(0,10)+'  ·  '+fmt(meta.hours,0)+' heures  ·  '+fmt(meta.news,0)+' annonces  ·  '+fmt(meta.scenarios,0)+' simulations  ·  '+fmt(meta.disturbances,0)+' perturbations';
el('n').innerHTML=(N>3?option(3,'3 derniers blocs'):'')+option(N,'Ensemble des '+N+' blocs');
function render(){
 const n=Number(el('n').value),pair=el('pair').value, filter=r=>r.bloc>N-n&&r.scenario===el('scenario').value;
 const all=data.sims.filter(filter),matches=data.pairs.filter(r=>filter(r)&&r.mode===pair);
 const group=m=>all.filter(r=>r.mode===m), a=group(pair), b=group(pair+'_separe');
 el('metrics').innerHTML=[[fmt(sum(matches,'saved_fees'))+' $','Frais évités'],[fmt(sum(matches,'saved_fills'),0),'Exécutions évitées'],[fmt(sum(matches,'same_hours'),0)+' / '+fmt(n*2040,0),'Heures à position identique'],[fmt(sum(matches,'opposite'),0),'Heures de désaccord ±1']].map(([value,label])=>'<div><b>'+value+'</b><small>'+label+'</small></div>').join('');
 el('versus').innerHTML=table(['Architecture','Sharpe','Net moyen','Frais totaux','Exécutions','Trades terminés'],[a,b].map((r,i)=>[i?'':'chosen',i?'Deux pilotes':'Pilote unique',fmt(avg(r,'sr'),3),fmt(avg(r,'net_pct'))+' %',fmt(sum(r,'fees'))+' $',sum(r,'fills'),sum(r,'trades')]));
 el('detail').textContent='Écart net cumulé en faveur du pilote unique sur des comptes réinitialisés à chaque bloc de 170 jours • '+fmt(sum(matches,'gain_usd'))+' $. '+(sum(matches,'same_hours')===n*2040?'Les positions nettes sont identiques à chaque heure.':'Les expositions diffèrent, attribuer tout le gain aux frais serait incorrect.');
 const selected=group('selection');
 const diag=data.diag[n];
 el('attr').innerHTML=diag?table(['Expert','Brut long $','Brut short $','Frais imputés $','Net cumulé $'],diag.attr.map(r=>['',r.expert,fmt(r.brut_long),fmt(r.brut_short),fmt(r.frais_attribues),fmt(r.net)])):'Décomposition indisponible après arrêt ou écart de position.';
 el('control').textContent=diag?'Sharpe moyen de Duo sans décalage • '+fmt(avg(data.sims.filter(r=>r.bloc>N-n&&r.mode==='duo'&&r.scenario==='normal'),'sr'))+'. En décalant les décisions, médiane puis maximum des Sharpes moyens • '+diag.check.map(r=>r.decalage+' '+fmt(r.median)+' / '+fmt(r.max)).join(' • '):'';
 el('pick').textContent='Pour la suite, la règle retient '+meta.mode+' sur cet historique. Lorsqu’on simule le choix avant chaque bloc, son Sharpe moyen vaut '+fmt(avg(selected,'sr'),3)+'. Une stratégie fixe choisie après lecture du tableau bénéficie du recul.';
 el('folds').innerHTML=table(['Période','Choix antérieur','Sharpe du choix','Duo','Rotation','Adaptatif','S17'],selected.map(r=>['',r.debut+' → '+r.fin,data.choices[r.bloc-1],fmt(r.sr),...['duo','rotation','adaptatif','s17'].map(m=>fmt(group(m).find(t=>t.bloc===r.bloc)?.sr))]));
 el('band').textContent='Scénario standard uniquement • '+data.ci.filter(r=>r.blocs===n).map(r=>'Duo moins '+r.ref+' = '+fmt(r.delta)+' ['+fmt(r.bas95)+' à '+fmt(r.haut95)+']').join('   /   ');
 const series=Array.from(new Set(all.map(r=>r.mode))).map(m=>[m,group(m)]).sort((u,v)=>avg(v[1],'sr')-avg(u[1],'sr'));
 el('ranking').innerHTML=table(['Modèle','Sharpe','Net %','Recul %','Trades min.','Long %','Short %','Frais $','Perturbé'],series.map(([m,r])=>[m===meta.mode?'chosen':m==='s17'?'legacy':'',m,fmt(avg(r,'sr'),3),fmt(avg(r,'net_pct')),fmt(Math.max(...r.map(x=>x.dd_pct))),Math.min(...r.map(x=>x.trades)),fmt(avg(r,'long_pct'),1),fmt(avg(r,'short_pct'),1),fmt(avg(r,'fees'),0),fmt(data.risk[n][m])]));
}
el('block').innerHTML=data.paths.map((r,i)=>option(i,'B'+(i+1)+' · '+r[0].date+' → '+r.at(-1).date)).join('');
el('block').value=N-1;
for(const k of ['lineA','lineB'])el(k).innerHTML=Object.keys(data.paths[0][0]).filter(m=>m!=='date').map(m=>option(m,m)).join('');
el('lineA').value='duo'; el('lineB').value='selection';
function plot(){
 const series=data.paths[el('block').value],i=Number(el('day').value), names=['lineA','lineB'].map(k=>el(k).value);
 const values=names.flatMap(name=>series.map(r=>r[name]));
 const low=Math.min(0,...values),high=Math.max(0,...values),sep=(high-low||1)/4,x=j=>76+855*j/169,y=v=>252-(v-low)*56/sep;
 let svg='';
 for(let k=0;k<=4;k++){
   let v=low+k*sep;
   svg+='<path stroke="#d8e3ee" d="M76 '+y(v)+'H931"/><text fill="#526777" font-size="14" x="65" text-anchor="end" y="'+(y(v)+4)+'">'+fmt(v,2)+'</text>';
 }
 for(let j of [0,39,79,119,169])svg+='<text x="'+x(j)+'" y="280" text-anchor="middle" fill="#526777" font-size="14">J'+(j+1)+'</text>';
 svg+='<path stroke="#55738a" d="M76 '+y(0)+'H931"/><path stroke="#8394a7" stroke-dasharray="4 3" d="M'+x(i)+' 12V254"/>';
 names.forEach((key,k)=>{
   const color=k?'#c45317':'#007e75';
   svg+='<polyline stroke="'+color+'" stroke-width="2.6" fill="none" points="'+series.map((r,j)=>x(j)+','+y(r[key])).join(' ')+'"/><circle fill="'+color+'" r="5" cx="'+x(i)+'" cy="'+y(series[i][key])+'"/>';
 });
 el('plot').innerHTML=svg;
 el('readout').textContent=series[i].date+'   •   '+names.map(key=>key+'  '+fmt(series[i][key],3)+' %').join('   /   ');
}
for(const key of ['n','scenario','pair'])el(key).onchange=render;
for(const key of ['block','lineA','lineB','day'])el(key).oninput=plot;
render();plot();
</script></body></html>"""

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,default=ROOT/"resultats/desk")
    print(build(cli.parse_args().out))
