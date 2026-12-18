"""Import local sans exécuter de programme provenant de l'archive."""
import argparse
import hashlib
from pathlib import Path
import zipfile
from moteur import ROOT

NAMES=("news.csv","prices_daily.csv","prices_hourly.csv")
LIMIT=64*1024**2

def ingest(archive,root):
    files={}
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            name=info.filename.replace("\\","/").split("/")[-1]
            if name not in NAMES:
                continue
            if name in files or info.file_size>LIMIT or info.flag_bits&1:
                raise ValueError("CSV dupliqué, surdimensionné ou chiffré")
            with z.open(info) as stream:
                raw=stream.read(LIMIT+1)
            if not raw or len(raw)>LIMIT:
                raise ValueError("CSV vide ou surdimensionné")
            files[name]=raw
    if set(files)!=set(NAMES):
        raise ValueError("Le ZIP doit contenir les deux CSV de prix et news.csv")
    key=hashlib.sha256(b"".join(hashlib.sha256(files[n]).digest() for n in NAMES)).hexdigest()[:16]
    base=root/key
    data=base/"data"
    data.mkdir(parents=True,exist_ok=True)
    for name,payload in files.items():
        dest=data/name
        if dest.exists():
            if dest.read_bytes()!=payload:
                raise ValueError("Données déjà présentes mais modifiées")
        else:
            with dest.open("xb") as f:
                f.write(payload)
    return data,base/"validation"

def main():
    from .study import run
    from .report import build
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    args=parser.parse_args()
    data,out=ingest(args.archive,ROOT/"prive")
    info=run(data,out)
    print("Rapport local",build(out))
    print("Rejeu hors ligne")
    print(f'python -m desk.bot --data "{data}" --validation "{out}"')
    if info["blocks"]<3:
        print("Moins de trois blocs, historique trop court pour comparer les régimes.")

if __name__=="__main__":
    main()
