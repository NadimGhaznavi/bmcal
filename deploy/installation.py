"""Private production placement. Keep site.json untracked and credential-free."""
from ipaddress import IPv4Address
import json
from pathlib import Path
import re
import sys

NS = "bmcal"
PATH = Path(__file__).with_name("site.json")
SITE = json.loads((PATH if PATH.exists() else PATH.with_name("site.example.json")).read_text())
WORKERS = tuple(SITE["workers"])
if len(WORKERS) != 2 or any(not re.fullmatch("[a-z][a-z0-9_]*", w) for w in WORKERS):
    raise ValueError("Expected two worker names")
for key in ("context", "domain", "writer", "database"):
    if not re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9.-]*", SITE[key]):
        raise ValueError(f"Invalid {key}")
HOSTS = [str(IPv4Address(SITE["workers"][w])) for w in WORKERS]
DB = str(IPv4Address(SITE["vip"]))
DB_HOST = SITE["database"] + "." + SITE["domain"]
WRITER = SITE["writer"] + "." + SITE["domain"]


def require_site():
    if not PATH.is_file():
        raise SystemExit("Configure deploy/site.json from site.example.json before operating BMCal")


if __name__ == "__main__":
    require_site()
    if sys.argv[1] == "context":
        print(SITE["context"])
    elif sys.argv[1] == "worker" and sys.argv[2] in WORKERS:
        print(sys.argv[2] + "." + SITE["domain"])
    else:
        raise SystemExit("Expected context or worker NAME")
