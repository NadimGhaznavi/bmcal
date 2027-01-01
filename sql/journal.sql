-- One catalog for one BMCal instance. The owner applies this once.
CREATE TABLE bmcal_segment (
    component VARCHAR(16) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    segment VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    length_bytes BIGINT NOT NULL CHECK (length_bytes > 0),
    PRIMARY KEY (component, segment)
) ENGINE=InnoDB;

CREATE TABLE bmcal_chunk (
    component VARCHAR(16) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    segment VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    byte_offset BIGINT NOT NULL CHECK (byte_offset >= 0),
    payload MEDIUMBLOB NOT NULL,
    PRIMARY KEY (component, segment, byte_offset),
    FOREIGN KEY (component, segment) REFERENCES bmcal_segment (component, segment)
) ENGINE=InnoDB;
