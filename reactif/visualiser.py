"""Crée un rapport autonome en HTML à partir du dernier rejeu historique."""
import json, argparse
from moteur import pd,Path,ROOT,PRACTICE,load,events
from html import escape

def build(data,out):
    frame=pd.read_csv(out/"dernier_bloc.csv")
    results=pd.read_csv(out/"blocs.csv")
    h,batches=load(data)
    if list(frame.timestamp)!=list(h.timestamp.tail(len(frame))):
        raise ValueError("Le dossier de résultats ne correspond pas au marché")
    labels={"reactif":"Réactif","jour":"Quotidien","s17":"S17","s17_filtre":"S17 avec filtre",
        "selectif":"Sélectif","socle":"Socle du sélectif","sans_news_intra":"Sans nouvelles en séance",
        "sans_risque_intra":"Sans seuil de volatilité"}
    cols={k:v for k,v in labels.items() if k+"_lots" in frame}
    keys=['timestamp','mid','day_bp','news_bp','market_bp','vol_ratio','volume_z','reactif_lots']
    rows=[]
    for r in frame[keys].itertuples(index=False):
        items=[]
        for n in batches.get(r.timestamp,[]):
            if events(r.timestamp,[n]).sum()>0:
                items.append([str(n['category']),str(n["sentiment"]),round(n['strength'],3)])
        rows.append([r.timestamp]+[round(v,5) for v in r[1:]]+[items])
    series={k:((frame[k+'_equity_close']/1e6-1)*100).round(5).tolist() for k in cols}
    def fmt(x):
        return f"{x:.2f}".replace(".",",")
    table=[]
    for k in cols:
        stats=results[results.model==k].tail(3)
        stress=results[results.model==k+"_stress"].tail(3)
        row=[escape(cols[k]),fmt(stats.sharpe.mean()),fmt(stats.net_pct.mean())+" %",fmt(stats.dd_pct.mean())+" %",
             fmt(stats.intraday_changes.mean()),fmt(stress.sharpe.mean()) if len(stress) else "—"]
        table.append("<tr>"+"".join("<td>"+cell+"</td>" for cell in row)+"</tr>")
    payload=json.dumps([rows,series,cols],ensure_ascii=False,allow_nan=False).replace("<",r"\u003c")
    html=PAGE.replace("@TABLE","".join(table)).replace("@DATA",payload).replace("@N",str(min(3,results.start.nunique())))
    (out/"Analyse.html").write_text(html,encoding="utf-8")

PAGE="""<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Fat Fingers | Laboratoire horaire</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f2f5f7;color:#122937;font:16px/1.5 'Segoe UI',sans-serif}main{max-width:1070px;margin:auto;padding:28px 18px}
header{background:#102b3b;color:white;padding:25px 0}header main{padding-block:12px}
h1,h2,p{margin:0 0 12px}h1{font:36px Georgia}h2{font-size:20px}p,small{color:#496173}header p{color:#c8dee9}
b{color:#007261}header b{color:#78dbbf;letter-spacing:2px;font-size:12px}
section{padding:24px;background:white;border:1px solid #d5e0e6;margin-bottom:20px;border-radius:12px}
.flex{display:flex;gap:12px;flex-wrap:wrap;align-items:center;justify-content:space-between}
input{width:100%;accent-color:#07816d}button,select{font:inherit;font-size:14px;color:#15394a;border:1px solid #c1d4de;padding:7px 12px;background:white;border-radius:6px;cursor:pointer}
button:hover{background:#e2f5f0}svg{width:100%;display:block;cursor:crosshair}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px;margin:18px 0}.grid div{background:#f1f6f7;border-radius:6px;padding:12px}.grid strong{display:block;font-size:20px}
table{width:100%;border-collapse:collapse;white-space:nowrap}td,th{text-align:right;font-size:14px;padding:10px;border-bottom:1px solid #e1eaef}td:first-child,th:first-child{text-align:left}
tbody tr:first-child{background:#e4f6ee}#events{color:#465f72;font-size:14px;margin:6px 0}#why{font-weight:600}li{margin:3px 0}#stamp{font-size:17px}
</style>
<header><main><b>FAT FINGERS &nbsp; / &nbsp; REJEU HISTORIQUE</b><h1>À quel moment changer de position ?</h1>
<p>2 040 bougies simulées sur le dernier bloc de 170 jours. Données du fichier d’entraînement, hors session live.</p></main></header>
<main><section><div class="flex"><h2>Rendement net cumulé</h2><label>Comparer au modèle <select id="other"></select></label></div>
<p><b>● Réactif</b> &nbsp; <span style="color:#4266b3" id="legend"></span> &nbsp; · &nbsp; Après frais de 2,5 points de base par côté</p>
<svg id="plot" viewBox="0 0 960 222" role="img" aria-label="Rendement des deux modèles en pourcentage"></svg>
<input type="range" id="cursor" min="0" max="2039" aria-label="Bougie à examiner">
<div class="flex"><strong id="stamp"></strong><div><button id="prev">← Décision</button> <button id="next">Décision →</button> <button id="shock">Pic de volatilité</button></div></div>
<small>La courbe inclut la clôture de la bougie sélectionnée. Les signaux ci-dessous précèdent son mouvement.</small></section>
<section><h2>Décision du modèle réactif à l’ouverture</h2><div class="grid" id="cards"></div>
<div id="why"></div><p id="why2"></p><b id="count"></b><ul id="events"></ul>
<small>Le score sur trois heures additionne un quart de la prévision journalière, l’effet des nouvelles en séance et le signal de marché. Les annonces d’ouverture passent par la prévision journalière. Les effets passés diminuent à chaque bougie. Le score reste une estimation.</small></section>
<section><h2>Moyennes des @N derniers blocs historiques</h2><div style="overflow:auto"><table><thead><tr><th>Modèle</th><th>Sharpe</th><th>Rendement</th><th>Recul max.</th><th>Ajustements en séance</th><th>Sharpe stress</th></tr></thead><tbody>@TABLE</tbody></table></div>
<p style="margin-top:16px">Le test de résistance double les frais et retarde l’exécution d’une heure. Le tiret indique un scénario non testé. Les résultats décrivent des portefeuilles simulés séparés. Les règles ont été explorées sur cet historique et doivent être validées sur de nouvelles données.</p>
<small>Usage interne • Aucune connexion au serveur ni transmission d’ordre</small></section></main>
<script>
const [rows,series,names]=@DATA;
const el=id=>document.getElementById(id),cur=el('cursor'),sel=el('other'),n=rows.length;
const fmt=(x,k=2)=>Number(x).toLocaleString('fr-FR',{minimumFractionDigits:k,maximumFractionDigits:k});
const changes=rows.map((r,i)=>i&&r[7]!=rows[i-1][7]?i:-1).filter(x=>x>=0);
for(let k in names){if(k!=='reactif')sel.add(new Option(names[k],k))}
sel.value=names.s17?'s17':'jour';cur.max=n-1;cur.value=changes[0]||0;
const X=i=>54+i*892/(n-1);
function draw(){
 let a=series.reactif,b=series[sel.value],lo=Math.min(0,...a,...b),hi=Math.max(.1,...a,...b),Y=v=>192-(v-lo)*170/(hi-lo);
 let svg='';
 for(let i=0;i<5;i++){let v=lo+i*(hi-lo)/4,y=Y(v);svg+='<path stroke="#dbe5e8" d="M54 '+y+'H946"/><text x="49" y="'+(y+4)+'" text-anchor="end" fill="#415b6e" font-size="12">'+fmt(v)+'%</text>'}
 for(const [vals,col] of [[b,'#4266b3'],[a,'#007261']]){
  svg+='<polyline stroke="'+col+'" fill="none" stroke-width="1.7" points="'+vals.map((v,i)=>X(i).toFixed(2)+','+Y(v).toFixed(2)).join(' ')+'"/>'}
 svg+='<path id="mark" stroke="#d66336" stroke-width="2"/>';
 el('plot').innerHTML=svg;el('legend').textContent='● '+names[sel.value];update()
}
function update(){
 let i=+cur.value,[t,p,d,h,m,v,z,l,events]=rows[i],old=i?rows[i-1][7]:0,score=d/4+h+m;
 el('mark').setAttribute('d','M'+X(i)+' 6V204');
 el('stamp').textContent=t+'   ·   '+fmt(p)+' $/t   ·   '+fmt(series.reactif[i])+' % cumulés';
 let items=[['Jour ÷ 4',fmt(d/4)+' pb'],['Nouvelles',fmt(h)+' pb'],['Marché',fmt(m)+' pb'],['Volatilité',fmt(v)+' ×'],['Volume',fmt(z)+' σ'],['Score',fmt(score)+' pb']];
 el('cards').innerHTML=items.map(([a,b])=>'<div><small>'+a+'</small><strong>'+b+'</strong></div>').join('');
 el('why').textContent='Position simulée de '+old+' à '+l+' lot(s) · '+(l>0?'acheteur':l<0?'vendeur':'à plat');
 el('why2').textContent=(i===0?'Pas d’exécution avant la première clôture. ':v>=2.1?'Pause de volatilité. ':v>1.35?'Exposition limitée à un lot. ':'')+'Seuil d’entrée de '+fmt(5*Math.max(1,v))+' pb. Le maintien suit un seuil plus bas de 1 pb.';
 el('count').textContent=events.length+' annonce(s) nouvellement exploitable(s)';
 el('events').replaceChildren(); for(const [c,s,x] of events){let li=document.createElement('li');li.textContent=c.replaceAll('_',' ')+' · '+(s==='positive'?'positive':'négative')+' · intensité '+fmt(x,3);el('events').append(li)}
}
function go(i){cur.value=i;update()}
el('prev').onclick=()=>go(changes.filter(x=>x<+cur.value).pop()??0);
el('next').onclick=()=>go(changes.find(x=>x>+cur.value)??n-1);
el('shock').onclick=()=>go(rows.reduce((j,r,i)=>r[5]>rows[j][5]?i:j,0));
el('plot').onclick=e=>{let q=el('plot').getBoundingClientRect();go(Math.round(((e.clientX-q.left)/q.width*960-54)/892*(n-1)))};
cur.oninput=update;sel.onchange=draw;draw();
</script></html>"""
if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--data",type=Path,default=PRACTICE)
    cli.add_argument("--out",type=Path,default=ROOT/"resultats/practice")
    a=cli.parse_args()
    build(a.data,a.out)
