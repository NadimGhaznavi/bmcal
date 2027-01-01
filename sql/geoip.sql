-- UC-002. Run once on the lab writer. No changes to the existing publication tables.
USE bmprodbmgeoip;
CREATE TABLE BmCalRequest (
    slot DATE NOT NULL PRIMARY KEY,
    requested_at DATETIME(6) NOT NULL DEFAULT (UTC_TIMESTAMP(6)),
    CHECK (DAYOFWEEK(slot) = 1)
) ENGINE=InnoDB;
