#!/usr/bin/env python3
"""E2 operator procedure. Fresh installs only. Preserve the existing catalogs during a move."""
import json
import secrets
import sys
from pathlib import Path
from xml.sax.saxutils import escape

# Reuse the operator's in-memory FreeIPA delivery helper on the workstation.
sys.path.insert(0, "/opt/dev/bmops")
from scripts.credentials import command, vault_data

from deploy.installation import DB_HOST, HOSTS, NS, SITE, WRITER, require_site

require_site()
K = ["kubectl", "--context", SITE["context"], "-n", NS]
SQL = ["ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
       WRITER, "sudo -n mariadb --batch --skip-column-names"]
VAULT = "bmcal-e2-db"
URL = (f"jdbc:mariadb://{DB_HOST}:3306/{{}}?sslMode=verify-full"
       "&serverSslCert=/trust/ca.pem&enabledSslProtocolSuites=TLSv1.3"
       "&transactionIsolation=READ-COMMITTED&sessionVariables=wsrep_sync_wait=1")


def sql(statement):
    return command(SQL, data=statement.encode()).decode().splitlines()


def hibernate(user, password):
    props = {"connection.driver_class": "org.mariadb.jdbc.Driver",
             "connection.url": URL.format("bmcaljocdev"), "connection.username": user,
             "connection.password": password, "connection.autocommit": "false",
             "dialect": "org.hibernate.dialect.MySQLInnoDBDialect",
             "temp.use_jdbc_metadata_defaults": "false",
             "connection.provider_class": "org.hibernate.hikaricp.internal.HikariCPConnectionProvider",
             "hikari.maximumPoolSize": "10"}
    fields = "".join(f'<property name="hibernate.{k}">{escape(v)}</property>' for k, v in props.items())
    return "<hibernate-configuration><session-factory>" + fields + "</session-factory></hibernate-configuration>"


def secret(name, key, value):
    record = dict(apiVersion="v1", kind="Secret", metadata=dict(name=name, namespace=NS),
                  immutable=True, stringData={key: value})
    command(K + ["create", "-f", "-"], data=json.dumps(record).encode())


def create():
    if sql("""SELECT @@hostname, @@read_only, @@wsrep_on;
    SELECT COUNT(*) FROM INFORMATION_SCHEMA.SCHEMATA WHERE SCHEMA_NAME IN ('bmcaljocdev','bmcaljournaldev');
    SELECT COUNT(*) FROM mysql.user WHERE User IN ('bmcal_joc','bmcal_journal','bmcal_install');
    SELECT COUNT(*) FROM mysql.db WHERE 'bmcaljournaldev' LIKE Db OR 'bmcaljocdev' LIKE Db;
    """) != [f"{WRITER}\t0\t1", "0", "0", "0"]:
        raise SystemExit("Unexpected writer or occupied E2 names")
    if command(K + ["get", "secrets", "-o", "name"]):
        raise SystemExit("Namespace already contains Secrets")
    command(K + ["get", "networkpolicy", "private"])
    if command(["ipa", "vault-find", "--shared", "--name", VAULT], find=True) is not None:
        raise SystemExit("Existing vault")
    passwords = {k: secrets.token_hex(32) for k in ("journal", "joc")}
    command(["ipa", "vault-add", VAULT, "--shared", "--type", "standard",
             "--desc", "BMCal E2 database logins"])
    vault_data(VAULT, json.dumps(passwords).encode())
    ddl = "CREATE DATABASE bmcaljocdev CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;\n"
    ddl += "CREATE DATABASE bmcaljournaldev CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;\n"
    ddl += "USE bmcaljournaldev;\n" + (Path(__file__).resolve().parents[1] / "sql/journal.sql").read_text()
    passwords["install"] = secrets.token_hex(32)
    for role, password in passwords.items():
        schema = "bmcaljournaldev" if role == "journal" else "bmcaljocdev"
        grants = "SELECT,INSERT,UPDATE,DELETE"
        if role == "install":
            grants += ",CREATE,ALTER,INDEX,DROP,REFERENCES,CREATE VIEW,SHOW VIEW,CREATE TEMPORARY TABLES"
        for host in (HOSTS[:1] if role == "install" else HOSTS):
            login = f"'bmcal_{role}'@'{host}'"
            ddl += f"CREATE USER {login} IDENTIFIED BY '{password}' REQUIRE SSL;\n"
            ddl += f"GRANT {grants} ON {schema}.* TO {login};\n"
    sql(ddl)
    secret("journal", "journal.properties",
           f"url={URL.format('bmcaljournaldev')}\nuser=bmcal_journal\npassword={passwords['journal']}\n")
    secret("cockpit", "hibernate.cfg.xml", hibernate("bmcal_joc", passwords["joc"]))
    secret("installer", "hibernate.cfg.xml", hibernate("bmcal_install", passwords["install"]))
    print("Dedicated catalogs and restricted runtime logins ready")


def configure_views():
    # The stock installer creates DEFINER views. Keep their SELECTs and use
    # the caller's schema rights after the temporary installer is removed.
    views = sql(f"""SELECT TABLE_NAME, HEX(VIEW_DEFINITION) FROM information_schema.VIEWS
        WHERE TABLE_SCHEMA='bmcaljocdev' AND DEFINER='bmcal_install@{HOSTS[0]}'
        AND SECURITY_TYPE='DEFINER' AND ALGORITHM='UNDEFINED' AND CHECK_OPTION='NONE'
        ORDER BY TABLE_NAME='DEP_CONFIGURATIONS_JOIN' DESC, TABLE_NAME""")
    for view in views:
        name, definition = view.split("\t")
        if not name.replace("_", "").isalnum():
            raise SystemExit("Unexpected JOC view name")
        sql("SET NAMES utf8mb4 COLLATE utf8mb4_uca1400_ai_ci; USE bmcaljocdev; "
            f"ALTER DEFINER=`bmcal_joc`@`{HOSTS[0]}` SQL SECURITY INVOKER VIEW `{name}` AS "
            + bytes.fromhex(definition).decode() + ";")
    if sql("""SELECT COUNT(*) FROM information_schema.VIEWS WHERE TABLE_SCHEMA='bmcaljocdev'
              AND SECURITY_TYPE='INVOKER'""") != ["7"]:
        raise SystemExit("Check the seven JS7 2.9.2 views before retiring installer access")


def finish():
    phase = command(K + ["get", "pod/install-joc", "-o", "jsonpath={.status.phase}"])
    if phase != b"Succeeded":
        raise SystemExit("Verify installer completion first")
    tables = sql("SELECT COUNT(*) FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA='bmcaljocdev';")
    if int(tables[0]) < 1:
        raise SystemExit("JOC schema missing")
    configure_views()
    sql(f"DROP USER 'bmcal_install'@'{HOSTS[0]}';")
    command(K + ["delete", "secret/installer", "pod/install-joc"])
    print("Removed installer access after creating", tables[0], "Cockpit tables")


if __name__ == "__main__":
    {"create": create, "finish": finish}[sys.argv[1]]()
