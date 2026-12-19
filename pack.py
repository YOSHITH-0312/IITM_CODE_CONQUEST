"""Build the submission ZIP from the two release files."""
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
with ZipFile(ROOT / "ZERO_DAY_FINAL_SUBMISSION.zip", "w", compression=ZIP_DEFLATED) as archive:
    for name in ("bot.py", "bot.cmd"):
        entry = ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
        entry.compress_type = ZIP_DEFLATED
        entry.external_attr = 0o100644 << 16
        archive.writestr(entry, (ROOT / "submission" / name).read_bytes())
print("Built ZERO_DAY_FINAL_SUBMISSION.zip")
