import {Workbook,SpreadsheetFile} from '@oai/artifact-tool';
import {execFileSync} from 'node:child_process';
import fs from 'node:fs';
const wb=Workbook.create();
const data = file => JSON.parse(execFileSync('python',['-c',
 'import sys,pandas as pd; print(pd.read_csv(sys.argv[1]).to_json(orient="split",index=False))',file],{encoding:'utf8',maxBuffer:24e6})).data;
const windows=data('../results/windows.csv');
const sheets=[];
function tab(name,title,comment,headers,rows,widths,formats={}){
 const s=wb.worksheets.add(name);
 sheets.push(s);
 s.showGridLines=false;
 const end=String.fromCharCode(64+headers.length),last=4+rows.length;
 const line=(i)=>s.getRange('A'+i+':'+end+i);
 for (const [i,v] of [[1,title],[2,comment]]) {
   line(i).merge();
   s.getRange('A'+i).values=[[v]];
   line(i).format={fill:i===1?'#102F4A':'#E3F5F1',font:{name:'Calibri',bold:i===1,size:i===1?15:10,color:i===1?'#FFFFFF':'#124639'},rowHeight:i===1?30:22,verticalAlignment:'center'};
 }
 line(4).values=[headers];
 line(4).format={fill:'#12635D',font:{bold:true,color:'#FFFFFF'},rowHeight:24,horizontalAlignment:'center',verticalAlignment:'center'};
 for(let i=0;i<rows.length;i+=2000){
  const block=rows.slice(i,i+2000);
  s.getRangeByIndexes(i+4,0,block.length,headers.length).values=block;
 }
 widths.forEach((v,i)=>{s.getRangeByIndexes(3,i,1,1).format.columnWidth=v});
 for(const [col,fmt] of Object.entries(formats))s.getRange(col+'5:'+col+last).setNumberFormat(fmt);
 s.freezePanes.freezeRows(4);
 console.log(name,rows.length);
 return s
}
const headers=['Début','Fin','Modèle','Sharpe','Borné','Gain (%)','Repli (%)','Trades','Gagnants (%)','Facteur','Frais USD','Arrêt'];
const widths=[15,15,24,12,12,13,13,10,16,11,15,10];
const fmt={D:'0.00',E:'0.00',F:'0.00',G:'0.00',I:'0.0',J:'0.00',K:'#,##0.00'};
const s=tab('Bilan','Fat Fingers    /    Practice S01     •     Stratégie hybride','Huit tests indépendants de 170 jours, capital réinitialisé à 1 M USD. Les dates sont simulées. Les résultats incluent les frais.',headers,windows.filter(r=>r[2]==='hybrid'),widths,fmt);
s.getRange('A12:L12').format.fill='#D5F3EA';
s.getRange('A14:C14').merge(); s.getRange('A14').values=[['Moyenne des 8 tests']];
for(const c of 'DEFGHIJK')s.getRange(c+'14').formulas=[['=AVERAGE('+c+'5:'+c+'12)']];
s.getRange('D14:K14').setNumberFormat('#,##0.00');
s.getRange('A14:L14').format.fill='#DCE7F4';
for (const [i,t] of [[16,'Règle • Stocks avant ouverture le lundi, le mercredi et le jeudi. Ajustement quotidien par rapport aux moyennes de 60, 120 et 180 séances.'],[17,'Univers • Un actif synthétique. Un lot vaut 25 tonnes. De −3 à +2 lots, plafonnés à 20 % du capital à chaque décision.'],[18,'Lecture • Le repli est la baisse maximale depuis un sommet. Le facteur vaut 1 dès 8 trades clôturés. Les pourcentages sont en points.'],[19,'Source • Archive practice_s01 et résultats locaux du simulateur. Aucune opération sur le compte. Sélection sur historique, sans validation live.']]){
 s.getRange('A'+i+':L'+i).merge();s.getRange('A'+i).values=[[t]];s.getRange('A'+i+':L'+i).format.rowHeight=20
}
fs.writeFileSync('../results/apercu.png',new Uint8Array(await (await wb.render({sheetName:'Bilan',range:'A1:L19',scale:1,format:'png'})).arrayBuffer()));
tab('Comparatif','17 stratégies    /    8 périodes','Source • results/windows.csv. Chaque ligne représente un compte indépendant. Sharpe brut et Sharpe borné entre −10 et +10.',headers,windows,widths,fmt);
tab('Stress','Coûts et latence    /    3 périodes récentes','Source • results/stress.csv. Le retard décale les entrées et sorties. Le coût unitaire est exprimé en points de base par côté.', ['Début','Retard (h)','Coût (pb)',...headers.slice(3)],data('../results/stress.csv'),widths,fmt);
tab('Ordres','Journal des variations de position    /    dernier bloc','Ordres simulés. Une inversion peut clôturer une position et en ouvrir une autre au même instant.', ['Exécution','Prix médian','Avant (lots)','Après (lots)','Écart (lots)','Frais USD'],data('../results/orders_replay.csv'),[24,17,17,17,18,18],{B:'0.00',F:'0.00'});
tab('Portefeuille','Dernière simulation    /    2 040 heures','Source • results/last_replay.csv. Capital après frais. La position de clôture s’applique à la bougie suivante.', ['Début de bougie','Capital USD','Rendement horaire','Lots suivants'],data('../results/last_replay.csv'),[27,26,27,25],{B:'#,##0.00',C:'0.0000%'});
const raw=['Ouverture','Haut','Bas','Clôture','Volume (lots)'];
tab('Jours','Marché synthétique    /    1 566 jours','Source • prices_daily.csv. Prix en USD par tonne, dates fictives au format AAAA-MM-JJ.', ['Date','Jour',...raw],data('prices_daily.csv'),[17,10,16,16,16,16,18]);
tab('Heures','Prix    /    18 792 bougies horaires','Source • prices_hourly.csv. Le spread historique est descriptif. Le simulateur applique 2,5 points de base par côté.', ['Début','Fin','Jour',...raw,'Spread USD'],data('prices_hourly.csv'),[22,22,10,16,16,16,16,18,15]);
tab('Actualités','Actualités    /    23 200 publications','Source • news.csv. La dernière colonne indique la première bougie négociable. Les deux dernières annonces dépassent la fin de l’historique.', ['Identifiant','Publication','Jour','Fenêtre','Catégorie','Sentiment','Intensité','Titre','Négociable dès'],data('news.csv'),[22,22,10,18,27,14,12,54,23],{G:'0.000'});
await (await SpreadsheetFile.exportXlsx(wb)).save('../Practice_S01.xlsx');
