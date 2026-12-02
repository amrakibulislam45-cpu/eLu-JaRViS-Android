"""Run every test module in its own process (they share one SQLite/env sandbox each).

    PYTHONPATH=app/src/main/python python tests/run_all.py
"""
import glob
import os
import subprocess
import sys

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
env = dict(os.environ, PYTHONPATH=os.path.join(root, "app", "src", "main", "python") + os.pathsep + root)
failed = []
for f in sorted(glob.glob(os.path.join(root, "tests", "test_*.py"))):
    mod = "tests." + os.path.basename(f)[:-3]
    r = subprocess.run([sys.executable, "-m", "unittest", mod], cwd=root, env=env, capture_output=True, text=True)
    tail = (r.stderr.strip().splitlines() or ["?"])[-1]
    print(f"{'PASS' if r.returncode == 0 else 'FAIL'}  {mod}  ({tail})")
    if r.returncode:
        failed.append(mod)
        print(r.stderr[-2000:])
sys.exit(1 if failed else 0)
