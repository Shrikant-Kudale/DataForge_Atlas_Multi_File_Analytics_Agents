import subprocess
import sys


def test_release_audit_passes():
    r = subprocess.run([sys.executable, "scripts/audit_release.py"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
