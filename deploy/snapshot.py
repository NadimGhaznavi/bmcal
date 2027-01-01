"""Read-only Cockpit evidence for a planned scheduler move. Use a private operator file."""
import hashlib
import json

from deploy.geoip import CALENDAR, SCHEDULE, WORKFLOW
from deploy.probe import CID, VAULT, post


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def snapshot(call):
    agents = call("agents", CID)["agents"]
    if len(agents) != 1 or agents[0]["state"]["_text"] != "COUPLED" or agents[0]["runningTasks"]:
        raise ValueError("Wait for a coupled idle Agent")
    result = {"agent": agents[0]["agentId"]}
    for obj in (CALENDAR, SCHEDULE, WORKFLOW):
        current = call("inventory/read/configuration", obj)
        state = "deployed" if obj == WORKFLOW else "released"
        if not current["valid"] or not current[state]:
            raise ValueError("Inventory item inactive")
        result[obj["path"]] = [current["id"], fingerprint(current["configuration"])]
    pending = call("orders", CID)["orders"]
    if not pending or any(o["state"]["_text"] != "SCHEDULED" for o in pending):
        raise ValueError("Check queued work before continuing")
    result["pending"] = sorted([
        [o["orderId"], o["workflowId"]["path"], o["workflowId"]["versionId"],
         o["scheduledFor"], o["attachedState"]] for o in pending])
    for kind, key in (("orders", "historyId"), ("tasks", "taskId")):
        rows = call(kind + "/history", dict(**CID, limit=10000, dateFrom="2026-01-01T00:00:00Z"))["history"]
        if not rows or len(rows) == 10000:
            raise ValueError("Check the history window")
        result[kind] = sorted([[o[key], o["orderId"], o["state"]["_text"], o.get("exitCode"),
                                o["startTime"], o.get("endTime")] for o in rows])
    return result


def main():
    from deploy.database import vault_data
    login = post("authentication/login", password=vault_data(VAULT).decode())
    def call(endpoint, body):
        return post(endpoint, body, token=login["accessToken"])
    print(json.dumps(snapshot(call), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
