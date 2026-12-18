"""Attribution des gains et contrôle négatif par décalage calendaire."""
import argparse
from pathlib import Path
import json
import numpy as np
import pandas as pd
from moteur import CAPITAL,LOT,ROOT
from competition import evaluate

class Unavailable(ValueError):
    """Contrainte active empêchant de ventiler proprement le résultat."""

def examine(out):
    n=json.loads((out/"selection.json").read_text(encoding="utf-8"))["blocks"]
    contributions=[]
    shifts=[]
    for block in range(1,n+1):
        f=pd.read_csv(out/f"bloc_{block:02d}.csv.gz")
        op,cl=f.mid.to_numpy(),f.close.to_numpy()
        a,b=f.duo_A.to_numpy(),f.duo_B.to_numpy()
        # Des cibles déjà arrêtées ou rejetées ne sont pas décomposables ainsi.
        if not np.array_equal(a+b,f.duo_lots.to_numpy()):
            raise Unavailable("Écart de portefeuille, attribution indisponible")
        arms={"annonces":a,"prix":b,"ensemble":a+b}
        actual={}
        for name,q in arms.items():
            for week in range(len(q)//60):
                # Permutation circulaire non négociable, uniquement pour le contrôle.
                # Décaler un spécialiste à la fois, sans déplacer l'autre.
                changed=np.roll(q,60*week)
                changed[0]=0
                t=changed+(a+b-q)
                s=evaluate(op,cl,t)[0]
                shifts.append(dict(bloc=block,decalage=name,semaines=week,sr=s["sr"],
                                   net_pct=s["net_pct"],trades=s["trades"],arret=s["arret"]))
            actual[name]=evaluate(op,cl,q)[0]
            if actual[name]["rejets"] or actual[name]["arret"]:
                raise Unavailable("Arrêt ou refus sur une composante de Duo")
        np.testing.assert_allclose(f.duo_capital.iloc[-1],CAPITAL*(1+actual["ensemble"]["net_pct"]/100),
                                   rtol=0,atol=.00001)
        solo=sum(actual[k]["fees"] for k in ("annonces","prix"))
        # Les coûts économisés sont partagés à parts égales (Shapley, deux joueurs).
        bonus=(solo-actual["ensemble"]["fees"])/2
        total=0.
        for name,q in (("annonces",a),("prix",b)):
            gross=q*(cl-op)*LOT
            fees=actual[name]["fees"]-bonus
            total+=gross.sum()-fees
            contributions.append(dict(bloc=block,expert=name,brut=gross.sum(),
                brut_long=gross[q>0].sum(),brut_short=gross[q<0].sum(),frais_attribues=fees,
                economie=bonus,net=gross.sum()-fees,heures_long=(q>0).sum(),heures_short=(q<0).sum()))
        np.testing.assert_allclose(total,f.duo_capital.iloc[-1]-CAPITAL,rtol=0,atol=.00001)
    attr=pd.DataFrame(contributions)
    ctrl=pd.DataFrame(shifts)
    attr.to_csv(out/"attribution.csv",index=False)
    ctrl.to_csv(out/"placebos.csv",index=False)
    print(attr[attr.bloc>n-3].groupby("expert").sum().round(2).to_string())
    for name,g in ctrl[ctrl.bloc>n-3].groupby("decalage"):
        sr=g.groupby("semaines").sr.mean()
        print(name,"Sharpe initial, médiane et maximum décalés",sr[0],sr.iloc[1:].median(),sr.iloc[1:].max())
    return attr,ctrl

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,default=ROOT/"resultats/desk")
    examine(cli.parse_args().out)
