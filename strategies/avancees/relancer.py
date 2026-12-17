"""Run the historical analysis without network or credentials."""
from pathlib import Path
import subprocess
import sys
home=Path(__file__).resolve().parent
for job in ("etude.py","sensibilite.py","verifier.py","publication.py"):
    res=subprocess.run([sys.executable,"-X","utf8",job],cwd=home,
                       stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    print(res.stdout.decode("utf8"))
    res.check_returncode()
    if job=="verifier.py":
        (home/"resultats"/"tests.txt").write_bytes(res.stdout)
