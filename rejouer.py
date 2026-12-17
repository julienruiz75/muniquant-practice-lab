"""Rebuild historical results without any authentication or network access."""
from pathlib import Path
import subprocess
import sys

home = Path(__file__).resolve().parent
src = home / "muniquant_qualifier_history"

def run(*args, capture=False):
    return subprocess.run([sys.executable, "-X", "utf8", *args], cwd=src,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.STDOUT if capture else None, check=not capture)

if __name__ == "__main__":
    for job in ("research.py", "diagnostics.py", "bot.py"):
        run(job)
    tests = run("-m", "unittest", "-v", "test_practice", capture=True)
    (home / "results/tests.txt").write_bytes(tests.stdout)
    print(tests.stdout.decode("utf8"))
    tests.check_returncode()
    run("report.py")
    print("Rapport disponible dans", home / "Rapport.html")
