"""Read only the just-created test data, local log files and scoped cache directories."""
import json, os, sys
from pathlib import Path

workspace = Path(__file__).resolve().parents[1]
folder = Path(sys.argv[1]).resolve()
assert folder.parent == workspace / "independent" and folder.name.startswith("evidence-")
count = 0
residuals = []
for top in [folder, workspace / "out/home", workspace / "out/tmp"]:
    assert top.resolve().is_relative_to(workspace)
    for root, dirs, files in os.walk(top, followlinks=False):
        for filename in files:
            path = Path(root) / filename
            if path.is_symlink() or not path.is_file():
                continue
            assert path.resolve().is_relative_to(workspace)
            data = path.read_bytes()
            count += 1
            if any("INCOG-".encode(fmt) in data for fmt in ("utf8","utf-16-le","utf-16-be")):
                residuals.append(str(path.relative_to(workspace)))
print("Private session marker search", count, "files scanned. Hits", residuals)
assert not residuals
def rows(label):
    return [json.loads(p.read_bytes()) for p in (folder / label / "Records").glob("*.json")]
private = rows("incognito")
print("Ordinary records alongside explicit private session", [r["request"]["input"] for r in private])
print("Earlier draft on automatic privacy switch", [r["request"]["input"] for r in rows("partial")])
print("Ordinary history on explicit no-retention wording", len(rows("wording")))
print("Mid-edit drafts and results", [(len(r["drafts"]), "result" in r) for r in rows("rollback")])
assert len(private)==1 and private[0]["request"]["input"]=="普通记录 I-0"
checks = (folder / "checks.log").read_text().splitlines() + (folder / "restart.log").read_text().splitlines()
p = sum(line.startswith("PASS ") for line in checks)
f = sum(line.startswith("FAIL ") for line in checks)
print("Independent observations", p+f, "pass", p, "deviations", f)
print("Deviation IDs", ", ".join(line.split()[1].split("-")[0] for line in checks if line.startswith("FAIL ")))
