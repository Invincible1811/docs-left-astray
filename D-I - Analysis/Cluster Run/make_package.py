"""Build the package sent to the cluster: locked tool, scripts, and a database without results.

    python make_package.py      writes readme_study.tar.gz
"""
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
STUDY = HERE.parents[1]
NEEDED = ["GitPython", "gitdb", "smmap", "bashlex", "markdown-it-py", "mdurl", "tree-sitter", "tree-sitter-python",
          "tree-sitter-javascript", "tree-sitter-typescript", "requests", "certifi", "charset-normalizer", "idna",
          "urllib3"]

if subprocess.run([sys.executable, "lock.py"], cwd=STUDY / "C - Tool").returncode:
    sys.exit(1)
with tempfile.TemporaryDirectory() as t:
    top = Path(t) / "readme_study"
    tool, data = top / "project" / "C - Tool", top / "project" / "B - Collection" / "database"
    data.mkdir(parents=True)
    ignore = shutil.ignore_patterns("__pycache__", ".DS_Store")
    for folder in ("readme_drift", "prompts"):
        shutil.copytree(STUDY / "C - Tool" / folder, tool / folder, ignore=ignore)
    for name in ("detect.py", "lock.py", "test_detector.py", "Lock Record.json"):
        shutil.copy(STUDY / "C - Tool" / name, tool)
    shutil.copytree(HERE / "scripts", top / "scripts", ignore=ignore)
    (top / "zips").mkdir()
    pins = (STUDY / "requirements.txt").read_text().splitlines()
    (top / "requirements.txt").write_text("\n".join(p for p in pins if p.split("==")[0] in NEEDED) + "\n")
    with sqlite3.connect(f"file:{STUDY / 'B - Collection' / 'database' / 'study.db'}?mode=ro", uri=True) as source, \
            sqlite3.connect(data / "study.db") as target:
        source.backup(target)
    target.execute("PRAGMA foreign_keys = OFF")
    for table in ("drift_event", "check_result", "claim", "readme_piece", "readme_version", "readme_flag", "link_request"):
        target.execute(f"DELETE FROM {table}")
    target.commit()
    target.isolation_level = None
    target.execute("VACUUM")
    target.close()
    out = HERE / "readme_study.tar.gz"
    with tarfile.open(out, "w:gz") as tar:
        tar.add(top, arcname="readme_study", filter=lambda m: setattr(m, "uname", "") or setattr(m, "gname", "") or m)
print(f"Saved: {out.name}, {out.stat().st_size / 1e6:.1f} MB")
