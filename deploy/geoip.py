"""UC-002. BMGeoIP inventory for a BMCal Cockpit connected by local port-forward."""
import argparse
from datetime import date, datetime
from zoneinfo import ZoneInfo

from deploy.probe import CID, VAULT, post

ZONE = "America/Toronto"
CALENDAR = dict(path="/BMGeoIPSundays", objectType="WORKINGDAYSCALENDAR")
WORKFLOW = dict(path="/BMGeoIPRefresh", objectType="WORKFLOW")
SCHEDULE = dict(path="/BMGeoIPWeekly", objectType="SCHEDULE")
SUNDAYS = dict(type=CALENDAR["objectType"], includes=dict(weekdays=[dict(days=[0])]))
ASSIGNMENT = dict(calendarName=CALENDAR["path"][1:], calendarPath=CALENDAR["path"],
                  timeZone=ZONE, periods=[dict(singleStart="01:00:00", whenHoliday="SUPPRESS")])
WEEKLY = dict(workflowNames=[WORKFLOW["path"][1:]], calendars=[ASSIGNMENT],
              planOrderAutomatically=True, submitOrderToControllerWhenPlanned=True)
SCRIPT = """#!/bin/sh
exec java -XX:ActiveProcessorCount=1 -Xms8m -Xmx40m -cp '/clients/geoip:/opt/sos-berlin.com/js7/agent/lib/user_lib/mariadb-java-client-3.5.0.jar' GeoIpRequest
"""
JOB = dict(agentName="bmcalagent", processLimit=1,
           executable=dict(TYPE="ShellScriptExecutable", script=SCRIPT))
FLOW = dict(timeZone=ZONE, jobs=dict(Refresh=JOB), instructions=[
    dict(TYPE="Execute.Named", label="refresh", jobName="Refresh")])


def generate(days):
    if not days or any(day.weekday() != 6 for day in days):
        raise ValueError("Use explicit Sunday dates")
    return dict(**CID, dailyPlanDates=sorted({day.isoformat() for day in days}),
                schedulePaths=dict(singles=[SCHEDULE["path"]]), overwrite=False, withSubmit=True)


def operate(call, action, days):
    def store(item, config):
        result = call("inventory/store", dict(**item, configuration=config))
        if not result.get("valid"):
            raise SystemExit(f"Invalid inventory draft for {item['path']}")

    if action == "calendar":
        store(CALENDAR, SUNDAYS)
        return call("inventory/release", dict(update=[CALENDAR]))
    if action == "workflow":
        store(WORKFLOW, FLOW)
        return call("inventory/deployment/deploy", dict(
            controllerIds=[CID["controllerId"]],
            store=dict(draftConfigurations=[dict(configuration=WORKFLOW)])))
    if action == "schedule":
        if not call("inventory/read/configuration", WORKFLOW).get("deployed"):
            raise SystemExit("Wait for signed workflow deployment")
        store(SCHEDULE, WEEKLY)
        return call("inventory/release", dict(update=[SCHEDULE], includeLate=False))
    if action == "seed":
        return call("daily_plan/orders/generate", generate(days))
    inventory = call("inventory/read/configuration", SCHEDULE)
    if not inventory.get("released") or not inventory.get("valid"):
        raise SystemExit("Check schedule release")
    print(inventory["configuration"])
    for order in call("orders", CID)["orders"]:
        if order["workflowId"]["path"] == WORKFLOW["path"]:
            when = datetime.fromtimestamp(order["scheduledFor"] / 1000, ZoneInfo(ZONE))
            print(order["orderId"], order["state"]["_text"], when.isoformat())


def main():
    from deploy.database import vault_data
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["calendar", "workflow", "schedule", "seed", "status"])
    parser.add_argument("dates", nargs="*", type=date.fromisoformat)
    args = parser.parse_args()
    if args.action == "seed" and any(d <= datetime.now(ZoneInfo(ZONE)).date() for d in args.dates):
        parser.error("Only seed future dates")
    login = post("authentication/login", password=vault_data(VAULT).decode())

    def call(endpoint, body):
        return post(endpoint, body, token=login["accessToken"])

    result = operate(call, args.action, args.dates)
    if result is not None:
        if not result.get("ok"):
            raise SystemExit("Verify Cockpit result before continuing")
        print("Request accepted. Check Cockpit for completion.")


if __name__ == "__main__":
    main()
