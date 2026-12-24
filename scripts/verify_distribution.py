"""Verify a standalone Windows release from outside the source checkout."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile


def verify(app: Path) -> None:
    app = app.resolve()
    with tempfile.TemporaryDirectory(prefix="SV Studio installed smoke ") as folder:
        cwd = Path(folder)
        app = Path(shutil.copytree(app, cwd / "Installed SV Studio"))
        exe = app / "svstudio.exe"
        env = dict(os.environ)
        env.pop("PYTHONPATH", None)
        env.pop("PYTHONHOME", None)
        # No Python or source directory on PATH: the application must be standalone.
        env["PATH"] = os.pathsep.join((str(app), str(Path(os.environ["SystemRoot"]) / "System32")))

        def run(*args):
            result = subprocess.run(args, cwd=cwd, env=env, capture_output=True,
                                    text=True, timeout=60)
            if result.returncode:
                raise RuntimeError(f"{args}: {result.stdout}\n{result.stderr}")
            print(result.stdout.strip())
            return result.stdout

        run(str(exe), "--version")
        assert "VCS_HOME" in run(str(exe), "doctor", "--desktop")
        assert "count=6" in run(str(exe), "demo")
        run(str(exe), "examples", str(cwd / "counter project"))
        run(str(app / "vcs.cmd"), "-f", str(cwd / "counter project" / "files.f"),
            "-s", "tb", "-o", str(cwd / "compiled design"), "--stats")
        assert "count=6" in run(str(cwd / "compiled design.cmd"))
        run(str(app / "simv.cmd"), "--help")
        run(str(app / "dve.cmd"), "--help")
        assert "vlogan" in run(str(app / "vlogan.cmd"), "--help")
        assert "urg" in run(str(app / "urg.cmd"), "--help")
        assert "not implemented" in run(str(app / "vcd2vpd.cmd"), "--help")
        assert "not implemented" in run(str(app / "vpd2vcd.cmd"), "--help")
        assert not list(cwd.glob("*.html"))
        print("Standalone installation smoke tests passed.")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
