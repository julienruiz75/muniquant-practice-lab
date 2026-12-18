"""Reproduire le graphique et la page statique du Practice à partir des agrégats."""
import csv
import json
from pathlib import Path
import sys
import shutil

DOCS = Path(__file__).resolve().parent
PROJECT = DOCS.parent
DATA = PROJECT/"reactif/resultats/v5"
sys.path.insert(0,str(PROJECT))
from analyser import EXPECTED

MODELS = [
    ("calendar_bp_rank_w6_s18_f5","Calendrier et rang"),
    ("duo","Duo V4"),
    ("calendar_bp+revert+band_15","Trio centralisé"),
    ("band_12","Prix seul"),
    ("roulant","Choix glissant"),
    ("fixe","Choix fixé à l’avance"),
]


def chart():
    manifest = json.loads((DATA/"selection.json").read_text(encoding="utf-8"))
    if manifest["hashes"]!=EXPECTED or manifest["hold"]!=3:
        raise ValueError("Graphique réservé au Practice S01")
    with (DATA/"classement.csv").open(encoding="utf-8") as f:
        scores = {r["mode"]:r for r in csv.DictReader(f) if r["period"]=="controle"}
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 470" role="img">',
           '<title>Sharpe moyen des trois blocs de contrôle du Practice S01</title>',
           '<rect width="960" height="470" rx="18" fill="#102c40"/>',
           '<g font-family="Segoe UI,Arial,sans-serif" fill="#fff">',
           '<text x="35" y="46" font-weight="700" font-size="26">Sharpe moyen sur les trois blocs de contrôle</text>',
           '<text x="35" y="76" font-size="16" fill="#c6dae4">Practice S01    /    510 séances historiques    /    1 million USD par bloc</text>',
           '<text x="35" y="116" fill="#74dfca" font-size="16">Standard · 2,5 pb par côté</text>',
           '<text x="358" y="116" fill="#ffbc85" font-size="16">Stress · 5 pb par côté et 1 h de retard</text>']
    for i,(mode,label) in enumerate(MODELS):
        y = 148+49*i
        svg.append(f'<text x="35" y="{y+14}" font-size="18">{label}</text>')
        for key,dy,color in (("sr",0,"#74dfca"),("stress",18,"#ffbc85")):
            v = float(scores[mode][key])
            w = round(212*v,1)
            assert 0<w<625
            number = f"{v:.2f}".replace(".",",")
            svg.append(f'<rect x="273" y="{y+dy-9}" width="{w}" height="12" rx="4" fill="{color}"/>')
            svg.append(f'<text x="{283+w}" y="{y+dy+3}" font-size="15" fill="{color}">{number}</text>')
    svg += ['<text x="35" y="444" font-size="15" fill="#c6dae4">Les quatre premières lignes sont sélectionnées après lecture des résultats. Les deux autres simulent un choix antérieur.</text>',
            '</g></svg>']
    (DOCS/"Sharpe_V5.svg").write_text("\n".join(svg)+"\n",encoding="utf-8",newline="\n")
    shutil.copyfile(DATA/"Rapport_V5.html",DOCS/"Rapport_V5.html")


if __name__=="__main__":
    chart()
