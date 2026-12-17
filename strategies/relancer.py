"""Reproduce the whole Practice lab, offline."""
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parent

def run(*args, tests=False):
    result=subprocess.run([sys.executable,"-X","utf8",*args],cwd=ROOT,
                          stdout=subprocess.PIPE if tests else None,
                          stderr=subprocess.STDOUT if tests else None)
    if tests:
        (ROOT/"resultats"/"tests.txt").write_bytes(result.stdout)
        print(result.stdout.decode("utf8"))
    result.check_returncode()

if __name__=="__main__":
    run("comparer.py")
    run("duos.py")
    run("duo_80_20/rejouer.py")
    run("-m","unittest","-v","test_methodes",tests=True)
    run("rapport.py")
    print(ROOT/"Comparatif.html")
