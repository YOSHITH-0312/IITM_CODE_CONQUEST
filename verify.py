"""Verify the release without third-party dependencies."""
from pathlib import Path
import hashlib
import subprocess
import sys
import zipfile

root = Path(__file__).resolve().parent
source = (root / "submission" / "bot.py").read_bytes()
parts = sorted((root / "sections").glob("*.part"))
assert len(parts) == 11
assert b"".join(p.read_bytes() for p in parts) == source
compile(source, "bot.py", "exec")
with zipfile.ZipFile(root / "ZERO_DAY_FINAL_SUBMISSION.zip") as archive:
    assert sorted(archive.namelist()) == ["bot.cmd", "bot.py"]
    for name in archive.namelist():
        assert archive.read(name) == (root / "submission" / name).read_bytes()

init = "INIT 0 2 8 8 100\nCONFIG 0\nVAULTS 2\n0 1 1\n1 6 6\nEND\n"
turn = ("TURN 1\nPLAYERS 2\n0 500 1 0 0 0 0\n1 500 1 0 0 0 0\n"
        "ROVERS 1\n1 0 1 1 100 0 STANDARD 0\nCELLS 1\n1 1 . 20 0\n"
        "PORTALS 0\nWARNINGS 0\nEND\n")
result = subprocess.run([sys.executable, str(root / "submission" / "bot.py")],
                        input=init + turn, text=True, capture_output=True, timeout=10)
assert result.returncode == 0, result.stderr
lines = result.stdout.splitlines()
assert len(lines) == 2 and lines[0] == "READY"
assert lines[1] == "1" or lines[1].startswith("1;")
bad = subprocess.run([sys.executable, str(root / "submission" / "bot.py")],
                     input="INIT bad\nEND\n", text=True, capture_output=True, timeout=10)
assert "READY" not in bad.stdout and "FATAL INIT" in bad.stderr
print("PASS: source compilation, section parity, ZIP parity, protocol, invalid INIT")
print("SHA-256:", hashlib.sha256(source).hexdigest())
