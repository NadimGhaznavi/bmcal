# Deneb · UC-001 private worker trial

[Results](up/evaluation.md#deneb) · [Use case](up/UC-001.md) · [Source build](../README.md#run-the-experiment)

Set up the [private site configuration](up/UC-003.md#production-identity)
first. Replace worker1 and worker2 with your actual worker names.

**Active client** — follow [BMGeoIP operations](geoip.md) for the live
pod. The fresh E2 installation below predates the BMGeoIP mounts.

**Existing installation** — use the move section below. This experiment has
one StatefulSet in `bmcal`. Cockpit, Controller and Agent
share one pod. The Controller and Agent listen on loopback. The headless
Service provides pod identity. Ingress is denied and the only egress
allowed by the policy is TCP 3306 to the lab Galera VIP. Use an operator
workstation with authorized Kubernetes, SSH, FreeIPA and BMOps access.

## Move and verify

Check the current worker, active tasks and schedules. Use a maintenance
window with no executing jobs. Keep a loopback forward in a separate
terminal. Stop and reopen it after each pod replacement. Run commands
from the BMCal checkout.

```bash
k() { kubectl --context "$(python3 -B -m deploy.installation context)" -n bmcal "$@"; }
k get pods -o wide
k port-forward --address=127.0.0.1 pod/bmcal-0 19446:4446
```

The operator can open [Cockpit](http://127.0.0.1:19446/joc/) through
that tunnel. The following REST checks read the dedicated operator vault.
Use only the tunnel you started. Choose fresh order names for each trial.

```bash
python3 -B -m deploy.probe submit deneb-baseline2 0
# Verify the returned ID in Cockpit, then schedule a one-shot order.
python3 -B -m deploy.probe submit deneb-move2 180
python3 -B -m deploy.probe pending
```

Record both full IDs, the workflow version and scheduled epoch milliseconds.
Verify the pending order is attached in Cockpit. Stop the forward. Select
the other worker, either `worker2` or `worker1`.

```bash
scripts/move-e2 worker2
```

The script checks worker readiness and compares cached image IDs with all
three running images. Restage missing images before retrying. It scales to
zero, waits for deletion, then selects the destination and scales to one.
It never drains a host or force-deletes a pod. If deletion stalls, inspect
the original pod before proceeding. If placement fails after deletion,
restore the images or set the selector back to the original worker while
scaled to zero. Keep one writer.

Reopen the tunnel, run `python3 -B -m deploy.probe pending` and confirm the
same ID, time and version. Let it start automatically. History may take
about two minutes to catch up after startup. Verify both IDs with
`python3 -B -m deploy.probe verify 'FULL-ID-1' 'FULL-ID-2'`. Compare the
task start to the recorded deadline. A zero count needs investigation or
a later read. Never resubmit to repair missing history. The check uses the
default history window for this small same-day trial. Stop the tunnel.

## Build and stage

Use the patched checkout and driver from the E1 procedure. The Deneb
build used JDK 17 for assembly and the vendor Java runtime in each image.
Use the checked engine digest in [the renderer](../deploy/e2.py).
If a rebuild produces another digest, review the build and update the
renderer and staging tags together. Use `nextrel` once per new candidate.
Deneb already has its name.

```bash
(cd "$work/js7" && sbt 'js7-engine/assembly')
for role in controller agent joc; do podman pull "docker.io/sosberlin/js7:$role-2-9-2"; done
scripts/build-e2 "$work/js7" "$work/driver.jar"
test "$(podman image inspect --format '{{.Id}}' docker.io/sosberlin/js7:joc-2-9-2)" = \
  0b9ac97cf09c45cf4d65f1e0b6ce02bccb7602769a01fc2e479772151caad88a
```

The build checks both upstream engine image digests. Stage the same
local artifacts on each worker. Use the following for each missing
image on the target and check `sudo -n k3s crictl images` there.

```bash
set -o pipefail
worker=worker2
for image in localhost/bmcal-{controller,agent}:deneb-05b610fa887e7ab5 docker.io/sosberlin/js7:joc-2-9-2; do
    podman save "$image" | gzip -1 | ssh -o BatchMode=yes -o StrictHostKeyChecking=yes \
      "$(python3 -B -m deploy.installation worker "$worker")" 'sudo -n k3s ctr images import -'
done
```

## Fresh lab installation only

BMOps operators own the dedicated schemas and delivery. The
[bootstrap](../deploy/database.py) is specific to these workers, the
lab writer and the BMOps workstation helper under `/opt/dev/bmops`.
Confirm the selected Kerberos principal and Kubernetes context first.
The database helper checks for occupied names. Investigate partial
creation before retrying. Keep the FreeIPA vaults on pod removal.
Do not run this sequence against the existing installation.

```bash
k() { kubectl --context "$(python3 -B -m deploy.installation context)" -n bmcal "$@"; }
k create namespace bmcal
k label namespace bmcal pod-security.kubernetes.io/enforce=restricted
python3 -B -m deploy.e2 foundation | k create -f -
k create configmap galera-ca --from-file=ca.pem=/etc/ipa/ca.crt
python3 -B -m deploy.database create
python3 -B -m deploy.e2 install | k create -f -
k wait --for=jsonpath='{.status.phase}'=Succeeded pod/install-joc --timeout=600s
python3 -B -m deploy.database finish
python3 -B -m deploy.e2 run | k apply -f -
k wait --for=create pod/bmcal-0 --timeout=45s
k wait --for=condition=Ready pod/bmcal-0 --timeout=180s
```

The vendor installer creates seven views. Cleanup preserves their SELECT
definitions and uses SQL SECURITY INVOKER before retiring the temporary
account. The two TLS-required runtime users have only row-level operations
on their respective schemas. Credentials come from `bmcal-e2-db` and
read-only Secret mounts. `bmcal-e2-joc` holds the separate administrative
login. The pod receives no operator vault credentials or Kubernetes token.

Start the loopback forward and promptly rotate the fresh JOC-INITIAL
account. Complete each registration once and wait for coupling before
deploying. Confirm the successful deployment in Cockpit because its
request is asynchronous.

```bash
python3 -B -m deploy.probe rotate
python3 -B -m deploy.probe register
python3 -B -m deploy.probe agent
python3 -B -m deploy.probe deploy
```

**Trial scope** — the images use the bundled SOS signing chain and
internal service accounts. Only the trusted echo workflow was tested.
Scripts run under the Agent user and can access its mounted journal
credentials. Provision site-owned signing material and isolate application
jobs before admitting other authors or production work. The worker selector,
image preloading and restricted network are deliberate lab settings.
There is no automatic worker failover or public client endpoint here.
