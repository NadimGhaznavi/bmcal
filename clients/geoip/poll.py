"""Use the installed BMGeoIP importer, with BMCal authorization at claim time."""
import argparse
from pathlib import Path
from socket import gethostname

from bmgeoip.activity.Refresh import refresh
from bmgeoip.interface.DbMgr import DbMgr
from bmgeoip.interface.GeoIpSource import GeoIpSource
from bmgeoip.interface.RefreshDb import RefreshDb


class RequestedRefresh(RefreshDb):
    def claim(self, owner, slot):
        rows = self.db.query("SELECT slot FROM BmCalRequest WHERE slot=%s", (slot,))
        if not rows:
            print(f"No BMCal request for {slot}", flush=True)
            return None
        print(f"Checking BMCal request for {slot}", flush=True)
        return super().claim(owner, slot)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-env", type=Path, required=True)
    parser.add_argument("--scratch", type=Path, required=True)
    args = parser.parse_args()
    db = DbMgr(args.database_env, cluster=True)
    try:
        db.require_primary()
        if refresh(RequestedRefresh(db), GeoIpSource(), gethostname(), args.scratch, "America/Toronto"):
            print("Published both GeoIP families.", flush=True)
    finally:
        db.close()


if __name__ == "__main__":
    main()
