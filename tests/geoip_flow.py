"""UC-002 synthetic two-family publication on scripts/test's disposable socket."""
from pathlib import Path
import os
import subprocess
from unittest import TestCase, main

from bmgeoip.activity.Refresh import due_slot, refresh
from bmgeoip.interface.DbMgr import DbMgr
from clients.geoip.poll import RequestedRefresh
from test_shared_refresh import Source, ZONE


class Handoff(TestCase):
    def test_gate_and_completion(self):
        settings = Path(os.environ["BMCAL_FIXTURE"])
        db = DbMgr(settings)
        self.addCleanup(db.close)
        store = RequestedRefresh(db)
        source = Source()

        def tick():
            return refresh(store, source, "fixture", settings.parent, ZONE)

        def java(state):
            subprocess.run(["java", "-cp", os.environ["BMCAL_CLASSPATH"], "GeoIpTest",
                            os.environ["BMCAL_JOURNAL_PROPERTIES"], state], check=True)

        self.assertFalse(tick())
        self.assertEqual(db.query("SELECT epoch FROM GeoIpRefresh")[0]["epoch"], 0)
        java("pending")
        self.assertEqual(len(db.query("SELECT slot FROM BmCalRequest")), 1)
        source.break_v6 = True
        with self.assertRaises(ValueError):
            tick()
        self.assertEqual(db.query("SELECT version FROM GeoIpImport"), [])
        self.assertIsNone(db.query("SELECT completed_slot FROM GeoIpRefresh")[0]["completed_slot"])
        db.execute("UPDATE GeoIpRefresh SET expires=UTC_TIMESTAMP()-INTERVAL 1 SECOND")
        source.break_v6 = False
        self.assertTrue(tick())
        java("complete")
        self.assertFalse(tick())
        self.assertEqual(db.query("SELECT completed_slot FROM GeoIpRefresh")[0]["completed_slot"],
                         due_slot(store.now(), ZONE))
        self.assertEqual(db.query("SELECT version,records FROM GeoIpImport ORDER BY version"),
                         [{"version": 4, "records": 1}, {"version": 6, "records": 1}])


if __name__ == "__main__":
    main()
