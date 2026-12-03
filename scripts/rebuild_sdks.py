"""Compare both wheel hashes with independent builds of the locked upstream Git trees."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from sdk import ROOT, verify

def main():
    # Match the release runner so wheel member permissions are reproducible.
    os.umask(0o022)
    locks = json.loads((ROOT / "sdk-lock.json").read_text())
    with tempfile.TemporaryDirectory() as tmp:
        for role in ("tools", "host"):
            pin = locks[role]
            source = Path(tmp) / role
            out = Path(tmp) / "wheels"
            subprocess.run(["git","init","-q",source], check=True)
            subprocess.run(["git","-C",source,"fetch","--depth=1",
                            f"https://github.com/{pin['repository']}.git",pin["commit"]], check=True)
            subprocess.run(["git","-C",source,"checkout","--quiet","--detach","FETCH_HEAD"], check=True)
            commit = subprocess.check_output(["git","-C",source,"rev-parse","HEAD"], text=True).strip()
            if commit != pin["commit"]:
                raise ValueError(f"Wrong source revision for {role}")
            subprocess.run([sys.executable,"-m","pip","wheel","--no-deps",source,"-w",out],check=True,
                           env=dict(os.environ,SOURCE_DATE_EPOCH=str(pin["source_date_epoch"])))
            verify(out/pin["wheel"],pin["sha256"])

if __name__ == "__main__":
    main()
