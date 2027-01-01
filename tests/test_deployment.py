"""Offline checks for the Deneb deployment and recorded job results."""
import unittest

from deploy.e2 import render
from deploy.installation import DB, WORKERS


class Deployment(unittest.TestCase):
    def test_move_changes_only_worker(self):
        first = render("run", WORKERS[0])
        second = render("run", WORKERS[1])
        pod = first["spec"]["template"]["spec"]
        self.assertEqual(first["spec"]["replicas"], 1)
        self.assertEqual(first["spec"]["updateStrategy"]["type"], "OnDelete")
        self.assertEqual(pod["nodeSelector"]["kubernetes.io/hostname"], WORKERS[0])
        pod["nodeSelector"]["kubernetes.io/hostname"] = WORKERS[1]
        self.assertEqual(first, second)
        self.assertFalse(pod["automountServiceAccountToken"])
        self.assertTrue(pod["securityContext"]["runAsNonRoot"])
        self.assertEqual(pod["securityContext"]["runAsGroup"], 100)
        self.assertTrue(all("secret" in v or "configMap" in v for v in pod["volumes"]))

    def test_credentials_and_endpoints(self):
        containers = render("run", WORKERS[0])["spec"]["template"]["spec"]["containers"]
        self.assertEqual([c["name"] for c in containers], ["joc", "controller", "agent"])
        for c in containers:
            mounts = {m["name"] for m in c["volumeMounts"]}
            self.assertNotIn("installer", mounts)
            self.assertTrue(all(m["readOnly"] for m in c["volumeMounts"]))
            env = {e["name"]: e["value"] for e in c["env"]}
            if c["name"] == "joc":
                self.assertEqual(c["image"], "docker.io/sosberlin/js7:joc-2-9-2")
                self.assertEqual(mounts, {"cockpit", "trust"})
            else:
                self.assertIn("journal", mounts)
                self.assertNotIn("cockpit", mounts)
                self.assertTrue(env["RUN_JS_HTTP_PORT"].startswith("127.0.0.1:"))
                self.assertEqual(env["BMCAL_JOURNAL_PROPERTIES"], "/journal/journal.properties")

    def test_install_is_separate(self):
        spec = render("install", WORKERS[0])["spec"]
        self.assertEqual(spec["restartPolicy"], "Never")
        self.assertEqual([v["name"] for v in spec["volumes"]], ["installer", "trust"])
        self.assertEqual(len(spec["containers"]), 1)
        self.assertIn("--install", spec["containers"][0]["command"])

    def test_network(self):
        resources = {r["kind"]: r for r in render("foundation", WORKERS[0])["items"]}
        self.assertEqual(resources["Service"]["spec"]["clusterIP"], "None")
        policy = resources["NetworkPolicy"]["spec"]
        self.assertEqual(policy["ingress"], [])
        self.assertEqual(policy["egress"], [
            {"to": [{"ipBlock": {"cidr": DB + "/32"}}],
             "ports": [{"port": 3306, "protocol": "TCP"}]}])

class History(unittest.TestCase):
    def test_one_successful_task(self):
        from deploy.probe import check
        task = dict(orderId="sample", state={"_text": "SUCCESSFUL"}, exitCode=0)
        self.assertEqual(check([task], "sample", task=True), task)
        for records in ([], [task, task], [dict(task, exitCode=1)],
                        [dict(task, state={"_text": "FAILED"})]):
            with self.subTest(records=records), self.assertRaises(ValueError):
                check(records, "sample", task=True)
