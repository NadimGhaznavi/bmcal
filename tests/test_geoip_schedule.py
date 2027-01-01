"""Offline UC-002 deployment and scheduling contract."""
from datetime import date
import unittest

from deploy import geoip
from deploy.e2 import render
from deploy.installation import WORKERS


class Client(unittest.TestCase):
    def test_agent_only(self):
        spec = render("geoip", WORKERS[0])["spec"]["template"]["spec"]
        self.assertEqual(len(spec["containers"]), 3)
        for c in spec["containers"]:
            mounts = {m["name"] for m in c["volumeMounts"] if m["readOnly"]}
            for name in ("geoip-client", "geoip-request"):
                self.assertEqual(name in mounts, c["name"] == "agent")

    def test_weekly_slot(self):
        self.assertEqual(geoip.SUNDAYS["includes"]["weekdays"], [{"days": [0]}])
        self.assertTrue(geoip.WEEKLY["planOrderAutomatically"])
        self.assertTrue(geoip.WEEKLY["submitOrderToControllerWhenPlanned"])
        self.assertEqual(geoip.ASSIGNMENT["timeZone"], "America/Toronto")
        self.assertEqual(geoip.ASSIGNMENT["periods"][0]["singleStart"], "01:00:00")
        self.assertEqual(geoip.JOB["processLimit"], 1)

    def test_seed_is_narrow_and_does_not_replace(self):
        sunday = date(2027, 1, 3)
        plan = geoip.generate([sunday, sunday])
        self.assertEqual(plan["dailyPlanDates"], ["2027-01-03"])
        self.assertEqual(plan["schedulePaths"], {"singles": ["/BMGeoIPWeekly"]})
        self.assertFalse(plan["overwrite"])
        with self.assertRaises(ValueError):
            geoip.generate([date(2027, 1, 4)])

    def test_wait_for_deployment(self):
        calls = []

        def call(endpoint, body):
            calls.append(endpoint)
            return {"deployed": False}

        with self.assertRaises(SystemExit):
            geoip.operate(call, "schedule", [])
        self.assertEqual(calls, ["inventory/read/configuration"])
