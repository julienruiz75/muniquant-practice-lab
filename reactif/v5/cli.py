"""V5 • étude hors ligne et pilote de simulation muniQuant."""
import argparse
import json
from pathlib import Path
from desk.prepare import ingest
from donnees import audit
from moteur import PRACTICE,ROOT
from .plans import PLANS
from .pilot import connected,replay
from .study import OUT,analyse,hashes


def verify(meta,out,requested):
    if not (out/"selection.json").exists():
        raise ValueError("Lancer d’abord --v5 --analyser avec les données choisies")
    result=json.loads((out/"selection.json").read_text(encoding="utf-8"))
    if meta["hashes"]!=result["hashes"] or hashes()!=result["code"]:
        raise ValueError("Les données ou le code ont changé. Relancer --v5 --analyser")
    name={"auto":result["mode"],"fixe":result["fixed"]}.get(requested,requested)
    if name not in PLANS and name!="cash":
        raise ValueError("Mode inconnu. Consulter --v5 --liste")
    return name


def main():
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument("zip",type=Path,nargs="?")
    parser.add_argument("--mode",default=None,help="duo par défaut, auto et fixe sont expérimentaux")
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--analyser",action="store_true")
    group.add_argument("--liste",action="store_true")
    group.add_argument("--observer",action="store_true")
    group.add_argument("--ordres-simules",action="store_true")
    opt=parser.parse_args()
    if opt.liste:
        print("auto\nfixe\n"+"\n".join(PLANS))
        return
    if (opt.observer or opt.ordres_simules) and not opt.zip:
        parser.error("Mode connecté réservé au ZIP validé explicitement")
    if opt.analyser and opt.mode is not None:
        parser.error("Tous les modèles sont testés ensemble. Retirer --mode pour analyser.")
    folder,out=PRACTICE,OUT
    if opt.zip:
        folder,val=ingest(opt.zip,ROOT/"prive")
        out=val.parent/"validation_v5"
    if opt.analyser:
        from .report import build
        analyse(folder,out)
        print("Rapport",build(out))
        return
    h,b,meta=audit(folder)
    mode=verify(meta,out,opt.mode or "duo")
    if opt.observer or opt.ordres_simules:
        connected(h,b,mode,opt.ordres_simules,meta)
    else:
        replay(h,b,mode)
