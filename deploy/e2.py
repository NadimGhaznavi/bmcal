#!/usr/bin/env python3
"""Render the private scheduler. No Kubernetes API credentials in the pod."""
import argparse
import json

from deploy.installation import DB, DB_HOST, NS, WORKERS, require_site
from bmcal.constants.DBMCal import DBMCal

JOC = "docker.io/sosberlin/js7:joc-2-9-2"
ENGINE = "05b610fa887e7ab5"
LABELS = {"app": "bmcal"}
CONFIG = "/var/sos-berlin.com/js7/joc/resources/joc/hibernate.cfg.xml"


def resource(kind, name, spec, api="v1"):
    return dict(apiVersion=api, kind=kind, metadata=dict(name=name, namespace=NS), spec=spec)


def foundation():
    yield dict(apiVersion="v1", kind="ConfigMap", metadata=dict(name="agent-config", namespace=NS),
               data={"private.conf": 'js7.configuration.trusted-signature-keys.X509='
                     '${js7.config-directory}"/private/trusted-x509-keys"\n'
                     'js7.job.execution.signed-script-injection-allowed=yes\n'})
    yield resource("NetworkPolicy", "private", dict(
        podSelector={}, policyTypes=["Ingress", "Egress"], ingress=[],
        egress=[{"to": [{"ipBlock": {"cidr": DB + "/32"}}],
                 "ports": [{"port": 3306, "protocol": "TCP"}]}]), "networking.k8s.io/v1")
    yield resource("Service", "bmcal", dict(clusterIP="None", selector=LABELS,
        ports=[dict(port=4446, name="joc", targetPort=4446)]))


def container(role, setup=False, geoip=False):
    joc = role == "joc"
    port = dict(joc=4446, controller=4444, agent=4445)[role]
    heap, memory = dict(joc=(448, 856), controller=(224, 480), agent=(192, 416))[role]
    env = dict(RUN_JS_USER_ID="1000:100", RUN_JS_HTTP_PORT=str(port),
               RUN_JS_JAVA_OPTIONS=f"-Xmx{heap}m -XX:ActiveProcessorCount=2")
    mounts = [dict(name="trust", mountPath="/trust", readOnly=True)]
    if joc:
        mounts.append(dict(name="installer" if setup else "cockpit", mountPath=CONFIG,
                           subPath="hibernate.cfg.xml", readOnly=True))
    else:
        env["RUN_JS_HTTP_PORT"] = f"127.0.0.1:{port}"
        env["BMCAL_JOURNAL_PROPERTIES"] = "/journal/journal.properties"
        mounts.append(dict(name="journal", mountPath="/journal", readOnly=True))
        private = f"/var/sos-berlin.com/js7/{role}/config/private"
        if role == "agent":
            mounts.append(dict(name="verification", subPath="private.conf", readOnly=True,
                               mountPath=private + "/private.conf"))
            if geoip:
                mounts.extend([dict(name="geoip-request", mountPath="/geoip", readOnly=True),
                               dict(name="geoip-client", mountPath="/clients/geoip", readOnly=True)])
        if role == "controller":
            env["RUN_JS_ID"] = "bmcal"
    result = dict(name=role, image=JOC if joc else f"localhost/bmcal-{role}:deneb-{ENGINE}",
                  imagePullPolicy="Never", env=[dict(name=k, value=v) for k, v in env.items()],
                  volumeMounts=mounts, resources=dict(requests=dict(cpu="100m", memory=f"{memory//2}Mi"),
                                                      limits=dict(memory=f"{memory}Mi")),
                  securityContext=dict(allowPrivilegeEscalation=False, capabilities={"drop": ["ALL"]}))
    if setup:
        result["command"] = ["/opt/sos-berlin.com/js7/joc/install/joc_install_tables.sh", "--install"]
    else:
        result["ports"] = [dict(name=role, containerPort=port)]
        probe = dict(httpGet=dict(port=port, path="/joc/")) if joc else {
            "exec": dict(command=["/bin/bash", "-c", f"exec 3<>/dev/tcp/127.0.0.1/{port}"])}

        result["readinessProbe"] = dict(**probe, periodSeconds=5, timeoutSeconds=3, failureThreshold=3)
    return result


def pod(worker, setup=False, geoip=False):
    secrets = ["installer"] if setup else ["cockpit", "journal"]
    if geoip:
        secrets.append("geoip-request")
    volumes = [dict(name=s, secret=dict(secretName=s, defaultMode=0o440)) for s in secrets]
    volumes.append(dict(name="trust", configMap=dict(name="galera-ca")))
    if not setup:
        volumes.append(dict(name="verification", configMap=dict(name="agent-config")))
    if geoip:
        volumes.append(dict(name="geoip-client", configMap=dict(name="geoip-client")))
    return dict(automountServiceAccountToken=False, enableServiceLinks=False,
                nodeSelector={"kubernetes.io/hostname": worker},
                hostAliases=[dict(ip=DB, hostnames=[DB_HOST])],
                securityContext=dict(runAsNonRoot=True, runAsUser=1000, runAsGroup=100,
                                     fsGroup=1000, seccompProfile=dict(type="RuntimeDefault")),
                terminationGracePeriodSeconds=150, volumes=volumes,
                containers=[container("joc", setup)] if setup else
                [container(role, geoip=geoip) for role in ("joc", "controller", "agent")])


def render(mode, worker, standby=False):
    if mode == "foundation":
        return dict(apiVersion="v1", kind="List", items=list(foundation()))
    if mode == "install":
        return resource("Pod", "install-joc", dict(**pod(WORKERS[0], True), restartPolicy="Never",
                                                  activeDeadlineSeconds=600))
    return resource("StatefulSet", "bmcal", dict(serviceName="bmcal", replicas=0 if standby else 1,
        selector=dict(matchLabels=LABELS), updateStrategy=dict(type="OnDelete"),
        template=dict(metadata=dict(labels={**LABELS, "app.kubernetes.io/version": DBMCal.VERSION},
                                    annotations={"bmcal/release": DBMCal.CMDB_CODENAME}), spec=pod(worker, geoip=mode == "geoip"))), "apps/v1")


if __name__ == "__main__":
    require_site()
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["foundation", "install", "run", "geoip"])
    parser.add_argument("--worker", choices=WORKERS, default=WORKERS[0])
    parser.add_argument("--standby", action="store_true", help="Create a zero-replica destination")
    args = parser.parse_args()
    print(json.dumps(render(args.mode, args.worker, args.standby), indent=2))
