"""UC-001 / T5. Operate only through a local kubectl port-forward to bmcal."""
import argparse
import base64
from getpass import getpass
from http.client import HTTPConnection
import json
import secrets

CID = {"controllerId": "bmcal"}
WORKFLOW = {"path": "/BMCalMove", "objectType": "WORKFLOW"}
VAULT = "bmcal-e2-joc"


def post(endpoint, body=None, *, token=None, password=None):
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if password:
        value = base64.b64encode(("root:" + password).encode()).decode()
        headers["Authorization"] = "Basic " + value
    else:
        headers["X-Access-Token"] = token
    connection = HTTPConnection("127.0.0.1", 19446, timeout=30)
    try:
        connection.request("POST", "/joc/api/" + endpoint, json.dumps(body or {}), headers)
        response = connection.getresponse()
        if response.status != 200:
            raise SystemExit(f"{endpoint} returned HTTP {response.status}. Check Cockpit before retrying.")
        return json.load(response)
    finally:
        connection.close()


def rotate():
    from deploy.database import command, vault_data
    initial = getpass("Initial Cockpit password for the new installation: ")
    login = post("authentication/login", password=initial)
    if not login.get("forcePasswordChange") or login["identityService"] != "JOC:JOC-INITIAL":
        raise SystemExit("Expected the fresh JOC-INITIAL account")
    password = secrets.token_hex(20) + "!3Qm"
    command(["ipa", "vault-add", VAULT, "--shared", "--type", "standard",
             "--desc", "BMCal E2 private JOC administrative login"])
    vault_data(VAULT, password.encode())
    result = post("iam/account/changepassword", dict(
        identityServiceName="JOC-INITIAL", accountName="root", password=password,
        repeatedPassword=password, oldPassword=initial, forcePasswordChange=False),
        token=login["accessToken"])
    if not result.get("ok"):
        raise SystemExit("Verify Cockpit account and vault before continuing")


def deploy(call):
    executable = dict(TYPE="ShellScriptExecutable", script="#!/bin/sh\necho BMCal-Deneb-move\n")
    workflow = dict(instructions=[dict(TYPE="Execute.Named", jobName="Probe", label="probe")],
                    jobs=dict(Probe=dict(agentName="bmcalagent", executable=executable)))
    result = call("inventory/store", dict(**WORKFLOW, configuration=workflow))
    if not result.get("valid"):
        raise SystemExit("Invalid probe workflow")
    call("inventory/deployment/deploy", dict(controllerIds=["bmcal"],
         store=dict(draftConfigurations=[dict(configuration=WORKFLOW)])))
    print("Deployment requested. Verify completion in Cockpit before submitting work.")


def check(rows, order_id, task=False):
    matches = [row for row in rows if row["orderId"] == order_id]
    if len(matches) != 1:
        raise ValueError(f"{order_id} has {len(matches)} {'task' if task else 'order'} records")
    row = matches[0]
    if row["state"]["_text"] != "SUCCESSFUL" or (task and row["exitCode"] != 0):
        raise ValueError(f"{order_id} did not succeed")
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["rotate", "register", "agent", "deploy", "submit",
                                          "pending", "verify"])
    parser.add_argument("args", nargs="*")
    options = parser.parse_args()
    args = options.args
    action = options.action
    if action == "rotate":
        rotate()
    from deploy.database import vault_data
    login = post("authentication/login", password=vault_data(VAULT).decode())
    if login.get("forcePasswordChange") or not login.get("isAuthenticated"):
        raise SystemExit("Check Cockpit identity")

    def call(endpoint, body=None):
        return post(endpoint, body, token=login["accessToken"])

    if action == "register":
        call("controller/register", dict(controllers=[
            dict(url="http://127.0.0.1:4444", title="BMCal", role="STANDALONE")]))
    elif action == "agent":
        agent = dict(agentId="bmcalagent", agentName="bmcalagent", url="http://127.0.0.1:4445")
        call("agents/inventory/store", dict(**CID, agents=[agent]))
        call("agents/inventory/deploy", dict(**CID, agentIds=["bmcalagent"]))
    elif action == "deploy":
        deploy(call)
    elif action == "submit":
        name, delay = args
        if not name.startswith("deneb-") or not delay.isdigit():
            parser.error("submit requires deneb-NAME and nonnegative seconds")
        order = dict(orderName=name, workflowPath=WORKFLOW["path"],
                     scheduledFor="now + " + delay if int(delay) else "now")
        print(call("orders/add", dict(**CID, orders=[order]))["orderIds"][0])
    elif action == "pending":
        for order in call("orders", CID)["orders"]:
            if order["workflowId"]["path"] == WORKFLOW["path"]:
                print(order["orderId"], order["state"]["_text"], order.get("scheduledFor"),
                      order["workflowId"]["versionId"])
    elif action == "verify":
        if not args:
            parser.error("verify requires the full order IDs")
        orders = call("orders/history", CID)["history"]
        tasks = call("tasks/history", CID)["history"]
        for order_id in args:
            order = check(orders, order_id)
            task = check(tasks, order_id, task=True)
            print(order_id, order["historyId"], task["taskId"], task["startTime"], task["exitCode"])


if __name__ == "__main__":
    try:
        main()
    except ValueError as error:
        raise SystemExit(str(error)) from None
