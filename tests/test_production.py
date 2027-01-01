"""UC-003. Offline namespace migration contract."""
import unittest

from deploy.e2 import render
from deploy.installation import WORKERS
from deploy.promote import check_stopped, project


class Production(unittest.TestCase):
    def test_standby_is_private_and_preserves_client(self):
        sts = render("geoip", WORKERS[0], standby=True)
        self.assertEqual(sts["metadata"]["namespace"], "bmcal")
        self.assertEqual(sts["spec"]["replicas"], 0)
        self.assertEqual(sts["spec"]["template"], render("geoip", WORKERS[0])["spec"]["template"])
        self.assertEqual([c["name"] for c in sts["spec"]["template"]["spec"]["containers"]],
                         ["joc", "controller", "agent"])
        for r in render("foundation", WORKERS[0])["items"]:
            self.assertEqual(r["metadata"]["namespace"], "bmcal")

    def test_termination_and_previous_writer_block_activation(self):
        stopped = {"spec": {"replicas": 0}}
        check_stopped(stopped, {"items": []}, stopped)
        with self.assertRaises(ValueError):
            check_stopped(stopped, {"items": [{"metadata": {"deletionTimestamp": "now"}}]}, stopped)
        with self.assertRaises(ValueError):
            check_stopped({"spec": {"replicas": 1}}, {"items": []}, stopped)

    def test_secret_copy_excludes_source_metadata_and_unknown_names(self):
        old = dict(kind="Secret", metadata=dict(name="journal", namespace="bmcal-dev",
                   uid="old", annotations={"example": "private"}), immutable=True, data={"key": "eA=="})
        new = project(old)
        self.assertEqual(new["metadata"], {"name": "journal", "namespace": "bmcal"})
        self.assertEqual(new["data"], old["data"])
        self.assertTrue(new["immutable"])
        old["metadata"]["name"] = "installer"
        with self.assertRaises(ValueError):
            project(old)
