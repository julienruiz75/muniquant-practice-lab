"""Le gérant construit une cible nette unique. Les experts ne tradent jamais seuls."""
from math import copysign
from moteur import CAPITAL,LOT
from v3 import decision as decision_v3

PAIRS={"duo":("calendar_bp","anchor_bp"),"duo_arbres":("calendar_bp","boost_bp"),
       "duo_ia":("boost_bp","mlp_bp")}
SINGLE={"calendrier":"calendar_bp","ancre":"anchor_bp","ridge":"ridge_bp",
        "boost":"boost_bp","reseau":"mlp_bp"}
JOINT=("moyenne_ia","mixte","mixte_intra","structure","structure_intra","vote","accord",
       "structure_sans_vol","dominante","rotation","rotation_intra","rotation_ia","duo_intra")
REFERENCE=("consensus","consensus_intra")
ADAPTIVE=("adaptatif","adaptatif_intra","adaptatif_prudent")
POLICIES=REFERENCE+tuple(SINGLE)+tuple(PAIRS)+JOINT+ADAPTIVE
# Études de sensibilité et contrôles négatifs exclus de la sélection.
ELIGIBLE=tuple(m for m in POLICIES if "_sans_" not in m)
def clamp(v,lo,hi):
    return min(hi,max(lo,v))

def sleeves(row,pair):
    """Deux budgets distincts d'un lot, plafonnés à 10 % chacun."""
    if row["mid"]*LOT*1.00025>.10*CAPITAL:
        return (0,0)
    return tuple(int(copysign(1,row[k])) if abs(row[k])>=5 else 0 for k in PAIRS[pair])

def directional(row,mode):
    if mode in SINGLE:
        return row[SINGLE[mode]]
    # Les modèles statistiques partagent les mêmes observations : une seule voix.
    ml=(row["ridge_bp"]+row["mlp_bp"]+row["boost_bp"])/3.
    anchor=row["anchor_bp"]
    news=row["calendar_bp"]
    if mode=="moyenne_ia":
        return ml
    if mode.startswith("mixte"):
        return .65*(anchor+news)+.35*ml
    if mode=="vote":
        votes=sum(1 if x>5 else -1 if x<-5 else 0 for x in (ml,anchor,news))
        return 12.*votes
    if mode=="accord" and anchor*news<0:
        return 0.
    return anchor+news

def decide(row,old,mode,remaining,capital=CAPITAL):
    if mode=="cash":
        return 0,"abstention"
    if mode in REFERENCE:
        return decision_v3(row,old,mode,remaining,capital)
    if mode not in POLICIES:
        raise ValueError("Politique inconnue")
    if remaining<=0 or capital<=.96*CAPITAL:
        return 0,"pause"
    k=row["hour"]
    cap=min(2,int(.20*min(CAPITAL,capital)/(LOT*row["mid"]*1.00025)))
    if mode in PAIRS:
        return clamp(sum(sleeves(row,mode)),-cap,cap),"compensation"
    ratio=row["vol_ratio"]
    if mode in ADAPTIVE:
        if k:
            if mode=="adaptatif_intra":
                # Une réduction intrajour reste en place jusqu'à demain.
                pulse=row["pulse_bp"]
                if ratio>=2.2:
                    return 0,"choc"
                if ratio>=1.55:
                    cap=min(1,cap)
                if abs(pulse)>=7.5 and pulse*old<0 and pulse*row["impulse_news_bp"]>0:
                    old-=int(copysign(1,old))
            return int(clamp(old,-cap,cap)),"suivi"
        scale=clamp((125./max(1.,row["sigma_day"]))**2,.45,1.35)
        tilt=clamp(row["tilt"],-2,2)
        news=clamp(row["effect_bp"]/18.,-2,2)
        if row["specialist"]:
            tilt*=.25
        if mode=="adaptatif_prudent" and tilt*news<0:
            cap=min(1,cap)
        return int(clamp(round(scale*(tilt+news)),-cap,cap)),"effet estimé"
    if mode in ("rotation","rotation_intra","dominante","rotation_ia","duo_intra"):
        a,b=sleeves(row,"duo")
        base=a+b
        reason="deux experts"
        if mode!="duo_intra" and row["specialist"]:
            base=2*a
            reason="spécialiste actif"
        elif mode.startswith("rotation") and row["active_days"]:
            # Moins de risque sur les jours faibles lorsque des motifs nets
            # sont actuellement identifiés ailleurs dans la semaine.
            base=clamp(base,-1,1)
            reason="réserve"
        if mode=="rotation_ia" and not row["specialist"]:
            ml=directional(row,"moyenne_ia")
            if ml*base<0 and abs(ml)>20:
                base-=int(copysign(1,base))
                reason="désaccord IA"
        if k and mode.endswith("_intra"):
            if ratio>=2.2:
                return 0,"choc"
            if ratio>=1.55:
                cap=min(1,cap)
            # Un choc ne déclenche pas d'aller-retour de rattrapage.
            base=old
            pressure=row["pulse_bp"]
            if abs(pressure)>=7.5 and pressure*row["impulse_news_bp"]>0 and pressure*old<0:
                base-=int(copysign(1,old))
                reason="réduction intrajour"
        return int(clamp(base,-cap,cap)),reason
    intra=mode.endswith("_intra")
    if k and (not intra or (abs(row["pulse_bp"])<5 and ratio<1.55)):
        return int(clamp(old,-cap,cap)),"maintien"
    if intra and ratio>=2.2:
        return 0,"choc"
    if intra and ratio>=1.55:
        cap=min(1,cap)
    horizon=(12-k)/12
    raw=directional(row,mode)*horizon
    risk=clamp((row["sigma_day"]/140.)**2,.5,2.4) if mode!="structure_sans_vol" else 1.
    if intra:
        raw+=row["pulse_bp"]*min(1.,(12-k)/3.)
        risk*=clamp(ratio**2,1.,2.25)
    # Maximisation exacte sur les cinq positions entières possibles.
    def score(lots):
        quality=raw*lots-5*risk*horizon*lots*lots-4*abs(lots-old)
        if remaining==1:
            quality-=2.5*abs(lots)
        return quality,-abs(lots-old),-abs(lots)
    want=max(range(-cap,cap+1),key=score)
    return int(want),"maintien" if want==old else ("intrajour" if k else "ouverture")

def trajectory(rows,mode):
    import numpy as np
    if mode in PAIRS:
        pos=np.asarray([sleeves(r,mode) for r in rows],dtype=int)
        pos[0]=0
        return pos
    out=np.zeros(len(rows),int)
    for i in range(1,len(rows)):
        out[i]=decide(rows[i],int(out[i-1]),mode,len(rows)-i)[0]
    return out
