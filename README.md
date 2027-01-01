# BMCal

[Project model](docs/up/README.md) · [Move the scheduler](docs/up/UC-001.md) · [Test evidence](docs/up/evaluation.md)

BMCal is Bear & Moose's scheduling service. One private K3s pod runs stock
JS7 Cockpit and a modified Controller and Agent together. It assumes
the platform provides healthy K3s, FreeIPA and MariaDB Galera services.

[Private deployment and worker move](docs/deneb.md) · [Deneb evidence](docs/up/evaluation.md#deneb)

Run offline deployment checks with `python3 -B -m unittest discover -s tests -v`.

## Production

Use the [production handoff](docs/up/UC-003.md) for the existing
scheduler. Retain the live databases and queued orders. Configure the
untracked site file before any operator command.

## Active client

[BMGeoIP](docs/geoip.md) runs weekly through BMCal. Use the `geoip`
manifest for the live pod. The original Deneb `run` manifest is for
the E2 trial only. [Schedule acceptance](docs/up/UC-002.md).

## Run the experiment

Use a trusted Linux development machine with Git, JDK 17, sbt 1.12.15,
MariaDB server and client tools, Python 3, Bash and OpenSSL. Run as a
regular user. JS7's integration tests open local ports. Use an isolated
account or build environment. The initial Scala build downloads dependencies
and takes several minutes.

The [overlay script](scripts/apply-js7) only accepts a clean checkout of
[SOS JS7 v2.9.2](https://github.com/sos-berlin/js7/tree/73062af43ed7d3b4e75d1630b5381aba630db721).
It modifies that test checkout. Run these commands from BMCal.

```bash
work=$(mktemp -d)
curl -fsSL https://repo.maven.apache.org/maven2/org/mariadb/jdbc/mariadb-java-client/3.5.0/mariadb-java-client-3.5.0.jar -o "$work/driver.jar"
echo "10b777716f1597aed6612abf1985987089fa5446c3bdea2fa4f48a326929f3f5  $work/driver.jar" | sha256sum -c -
git clone --depth 1 --branch v2.9.2 https://github.com/sos-berlin/js7.git "$work/js7"
scripts/apply-js7 "$work/js7"
scripts/test "$work/driver.jar" "$work/js7"
```

Set `SBT` to a launcher path if sbt is outside PATH. To run the storage checks
alone, omit the second argument to [scripts/test](scripts/test). The script
starts and removes a private test database on loopback, creates a temporary
login, and does not use a lab database or the current Kubernetes context.
Keep the scratch checkout for incremental builds or discard it after testing.

For the default filesystem regression checks, run in the patched checkout
without the properties variable.

```bash
cd "$work/js7"
unset BMCAL_JOURNAL_PROPERTIES
sbt 'js7-journal/Test/testOnly js7.journal.file.FileJournalTest js7.journal.recover.JournalReaderTest js7.journal.watch.JournalEventWatchTest' \
    'js7-controller/Test/testOnly js7.controller.web.controller.api.JournalRouteTest'
```

## How the prototype works

With `BMCAL_JOURNAL_PROPERTIES` unset, the JS7 code uses its file backend.
The variable selects a protected Java properties file containing `url`,
`user` and `password`. JDBC uses a MariaDB URL. The test harness generates
the file. Keep credentials outside this repository.

The [JS7 changes](js7/journal.patch) call [MariaJournal](js7/MariaJournal.java)
when starting recovery, opening a snapshot generation, flushing event data,
releasing history and resetting an Agent. One [database schema](sql/journal.sql)
serves one Controller and one Agent. The two components use separate keys.
JOC retains its own schema. The E1 checks below the application layer use a disposable database.

Each batch updates the expected file length and inserts byte ranges in one
transaction. New processes reconstruct the retained generations in local
scratch space before JS7 replays them. The instance starts with an empty
catalog only for a new installation. Do not point this experiment at an
existing deployment. No import of existing filesystem journals is provided.

The service design permits interruption while relocating. Stop the old
instance before starting a replacement. Use fresh scratch storage and keep
the same database. Production uses the same verified Deneb artifacts.
