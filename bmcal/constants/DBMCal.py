"""Release identity for the BMCal pod and native client integration."""


class DBMCal:
    VERSION = "1.0.0"
    CMDB_TYPE = "application"
    CMDB_SUBTYPE = "Enterprise scheduler"
    CMDB_SUPPLIER = "Nadim-Daniel"
    CMDB_CODENAME = "Gacrux"
    BASE_DIR = "/opt/prod/bmcal"
    CMDB_COMPONENTS = (("Client", "/clients/geoip"),)
    CMDB_DATABASES = (("Cockpit", "bmcaljocdev"), ("Journal", "bmcaljournaldev"))
    CMDB_NETWORK = (
        ("cockpit", "0.0.0.0", 4446),
        ("cockpit-https", "0.0.0.0", 4443),
        ("controller", "127.0.0.1", 4444),
        ("agent", "127.0.0.1", 4445),
    )
