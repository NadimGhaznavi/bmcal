"""Promote only the existing BMCal runtime configuration, never bootstrap a new DB."""
import argparse
import json
import subprocess

from deploy.installation import NS, SITE, require_site

SOURCE = "bmcal-dev"
INPUTS = (("Secret", "cockpit"), ("Secret", "journal"), ("Secret", "geoip-request"),
          ("ConfigMap", "galera-ca"), ("ConfigMap", "geoip-client"),
          ("ConfigMap", "agent-config"))


def kube(namespace, *args, resource=None):
    # No client-side apply annotations or command-line values on Secrets.
    result = subprocess.run(["kubectl", "--context", SITE["context"], "-n", namespace,
                             *args, "-o", "json"], capture_output=True, timeout=40,
                            input=json.dumps(resource).encode() if resource else None)
    if result.returncode:
        raise SystemExit(f"Check {namespace} {args[:2]} (diagnostic suppressed)")
    return json.loads(result.stdout) if result.stdout.strip() else None


def project(source):
    name = source["metadata"]["name"]
    kind = source["kind"]
    if (kind, name) not in INPUTS or source["metadata"]["namespace"] != SOURCE:
        raise ValueError("Unexpected source")
    item = dict(apiVersion="v1", kind=kind, metadata=dict(name=name, namespace=NS))
    for key in ("type", "data", "binaryData", "immutable"):
        if key in source:
            item[key] = source[key]
    return item


def stage():
    for kind, name in INPUTS:
        desired = project(kube(SOURCE, "get", kind, name))
        existing = kube(NS, "get", kind, name, "--ignore-not-found")
        if not existing:
            existing = kube(NS, "create", "-f", "-", resource=desired)
        for key in ("type", "data", "binaryData", "immutable"):
            if desired.get(key) != existing.get(key):
                raise SystemExit(f"Destination differs for {kind}/{name}. No overwrite.")
        print("Verified", kind, name)


def check_stopped(source, pod_list, destination):
    for sts in (source, destination):
        if sts["spec"]["replicas"] != 0 or sts.get("status", {}).get("replicas", 0) != 0:
            raise ValueError("Both StatefulSets must be at zero")
    if pod_list["items"]:
        raise ValueError("Wait for the previous writer to terminate")


def activate():
    check_stopped(kube(SOURCE, "get", "sts", "bmcal"),
                  kube(SOURCE, "get", "pods"), kube(NS, "get", "sts", "bmcal"))
    stage()
    subprocess.run(["kubectl", "--context", SITE["context"], "-n", NS, "scale",
                    "sts/bmcal", "--current-replicas=0", "--replicas=1"], check=True)


if __name__ == "__main__":
    require_site()
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("stage", "activate"))
    options = parser.parse_args()
    {"stage": stage, "activate": activate}[options.action]()
