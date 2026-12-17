"""Only read the three expected CSVs. Never load code from an archive."""
import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import zipfile

HOME = Path(__file__).resolve().parent
DATA = HOME / "muniquant_qualifier_history"
EXPECTED = {
    "news.csv": "f31c492d867a8368ca32715791a5eeb7d55bb30e2ae101850c72ff14e3d4b85a",
    "prices_daily.csv": "84b5f399b593dd62d87bf1d346a0fe6e694258e32438ec374dfb5befc08645d5",
    "prices_hourly.csv": "295b5a40e0559b4a53a3f8e191062600ec8fd768e2230b28362f760fd49b1233",
}

def prepare(archive):
    pending = {}
    if archive:
        with zipfile.ZipFile(archive) as z:
            for name in EXPECTED:
                item = z.getinfo("muniquant_qualifier_history/" + name)
                if item.file_size > 8_000_000:
                    raise ValueError(name)
                pending[name] = z.read(item)
    for name, digest in EXPECTED.items():
        dest = DATA / name
        raw = pending[name] if archive else dest.read_bytes()
        if sha256(raw).hexdigest() != digest:
            raise ValueError(f"{name} ne correspond pas au Practice S01.")
        if dest.exists() and dest.read_bytes() != raw:
            raise FileExistsError(f"Fichier différent déjà présent : {dest}")
    for name, raw in pending.items():
        if not (DATA/name).exists():
            with (DATA/name).open("xb") as file:
                file.write(raw)

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="Rejeu local du Practice S01")
    cli.add_argument("archive", nargs="?", type=Path, help="ZIP officiel du Practice S01")
    cli.add_argument("--rapide", action="store_true", help="Dernier bloc de la stratégie S00")
    args = cli.parse_args()
    try:
        prepare(args.archive)
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as exc:
        cli.error(f"Vérifier le ZIP officiel du Practice S01. {exc}")
    jobs = [DATA/"bot.py"] if args.rapide else [
        HOME/"rejouer.py", HOME/"strategies/relancer.py", HOME/"strategies/avancees/relancer.py"]
    for script in jobs:
        subprocess.run([sys.executable, "-X", "utf8", str(script)], cwd=HOME, check=True)
    if not args.rapide:
        print("Comparatif global", HOME/"strategies/avancees/Comparatif.html")
