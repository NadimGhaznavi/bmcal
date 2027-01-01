"""One-time BMOps operator setup for the BMCal to BMGeoIP request interface."""
from pathlib import Path
import secrets

from deploy.installation import WORKERS, WRITER
from deploy.database import HOSTS, K, URL, command, secret, sql, vault_data

VAULT = "bmcal-geoip-db"
USER = "bmcal_geoip"


def provision():
    if sql("""SELECT @@hostname, @@read_only, @@wsrep_on;
        SELECT COUNT(*) FROM bmprodbmgeoip.GeoIpRefresh WHERE singleton=1;
        SELECT COUNT(*) FROM mysql.user WHERE User='bmcal_geoip';
        SELECT COUNT(*) FROM information_schema.tables
            WHERE table_schema='bmprodbmgeoip' AND table_name='BmCalRequest';"""
           ) != [f"{WRITER}\t0\t1", "1", "0", "0"]:
        raise SystemExit("Verify the writer and existing GeoIP objects")
    if command(K + ["get", "secret", "geoip-request", "--ignore-not-found", "-o", "name"]):
        raise SystemExit("Existing request Secret")
    password = secrets.token_hex(32)
    command(["ipa", "vault-add", VAULT, "--shared", "--type", "standard",
             "--desc", "BMCal weekly BMGeoIP request login"])
    vault_data(VAULT, password.encode())
    ddl = (Path(__file__).resolve().parents[1] / "sql/geoip.sql").read_text()
    for worker, host in zip(WORKERS, HOSTS):
        ddl += f"GRANT SELECT ON bmprodbmgeoip.BmCalRequest TO 'bmgeoip_{worker}'@'{host}';\n"
        login = f"'{USER}'@'{host}'"
        ddl += f"CREATE USER {login} IDENTIFIED BY '{password}' REQUIRE SSL;\n"
        ddl += f"GRANT INSERT(slot), SELECT(slot) ON bmprodbmgeoip.BmCalRequest TO {login};\n"
        ddl += f"GRANT SELECT(completed_slot) ON bmprodbmgeoip.GeoIpRefresh TO {login};\n"
    sql(ddl)
    secret("geoip-request", "database.properties",
           f"url={URL.format('bmprodbmgeoip')}\nuser={USER}\npassword={password}\n")


if __name__ == "__main__":
    provision()
