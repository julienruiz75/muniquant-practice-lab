"""Fat Fingers. Rejeu V4 sans argument, laboratoire V5 avec --v5."""
import argparse
import os
from pathlib import Path
import sys
import zipfile

HERE = Path(__file__).resolve().parent
ENGINE = HERE / "reactif"
sys.dont_write_bytecode = True
sys.path.insert(0, str(ENGINE))


def main():
    if sys.argv[1:2] == ["--v5"]:
        for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
            os.environ[key] = "1"
        from v5.cli import main as v5_main
        del sys.argv[1]
        return v5_main()
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("zip", type=Path, nargs="?", help="ZIP officiel du round")
    parser.add_argument("--mode", default="auto", help="auto, duo, structure_intra, rotation…")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--analyser", action="store_true", help="Calcule les backtests du ZIP hors ligne")
    action.add_argument("--observer", action="store_true", help="Connexion en lecture seule")
    action.add_argument("--ordres-simules", action="store_true",
                        help="Autorise les ordres du jeu sur le compte partagé")
    opt = parser.parse_args()
    if (opt.observer or opt.ordres_simules or opt.analyser) and not opt.zip:
        parser.error("Indiquer le ZIP du round. Exemple : python Bot.py round.zip --analyser")
    if opt.analyser and opt.mode != "auto":
        parser.error("L'analyse compare tous les modèles. Réserver --mode au rejeu ou au pilote.")
    if opt.zip and not opt.zip.is_file():
        parser.error("ZIP introuvable. Vérifier le chemin du fichier.")
    from desk.prepare import ingest
    from desk.study import run, PATH
    from moteur import PRACTICE
    from desk.bot import main as launch
    args = [str(HERE / "Bot.py"), "--mode", opt.mode]
    if opt.zip:
        data, validation = ingest(opt.zip, ENGINE / "prive")
        from analyser import prepare, EXPECTED
        from hashlib import sha256
        if all(sha256((data / f).read_bytes()).hexdigest() == h for f, h in EXPECTED.items()):
            # Seul le ZIP Practice officiel peut initialiser les anciens modèles.
            prepare(opt.zip)
            data, validation = PRACTICE, PATH
        if opt.analyser:
            from desk.report import build
            info = run(data, validation)
            print("Rapport hors ligne", build(validation))
            print("Choix sur cet historique", info["mode"])
            print(f'Pour rejouer sans connexion : python Bot.py "{opt.zip}"')
            return
        if not (validation / "selection.json").exists():
            parser.error(f'Analyser ce ZIP au préalable avec python Bot.py "{opt.zip}" --analyser')
        args.extend(["--data", str(data), "--validation", str(validation)])
    if opt.observer:
        args.append("--observer")
    if opt.ordres_simules:
        args.append("--ordres-simules")
    if not opt.zip and not (PATH / "selection.json").exists():
        parser.error("Premier lancement : python Bot.py practice.zip --analyser")
    sys.argv = args
    launch()


if __name__ == "__main__":
    try:
        main()
    except ModuleNotFoundError as e:
        sys.exit(f"Module manquant ({e.name}). Exécuter python -m pip install -r strategies/requirements.txt")
    except (ValueError, zipfile.BadZipFile, FileNotFoundError) as e:
        sys.exit(f"Arrêt du pilote. {e} En mode connecté, vérifier les positions dans My bots.")
    except (Exception, KeyboardInterrupt) as e:
        sys.exit(f"Arrêt du pilote ({type(e).__name__}). En mode connecté, "
                 "vérifier My bots. Quitter ne ferme pas une position.")
