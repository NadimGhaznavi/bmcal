# BMGeoIP weekly refresh

[UC-002 and observations](up/UC-002.md) · [Scheduler operations](deneb.md)

BMCal owns the weekly trigger. In Cockpit, inspect `/BMGeoIPWeekly`,
`/BMGeoIPSundays` and `/BMGeoIPRefresh`. The workflow requests the
latest eligible Sunday slot at 01:00 America/Toronto and waits for the
native publisher. Both existing workers poll about every five minutes.
The start of a provider download can lag the scheduled request by one poll.
The read-only lookup pods have no scheduling or import role.

## Verify service

Use the [private forward](deneb.md#move-and-verify) to the current pod
and the authorized operator identity. From BMCal run
`python3 -B -m deploy.geoip status`. Check the released configuration and
the next order in the Controller. The JS7 Daily Plan service on this
installation plans seven days and submits three days ahead at 23:30 UTC.
The initial orders were explicitly seeded from the released schedule.
Do not add another timer or manually submit a replacement for an order
that is already queued.

Use the authorized database console to compare the latest request,
completed week and published families.

```sql
SELECT slot, requested_at FROM bmprodbmgeoip.BmCalRequest ORDER BY slot DESC LIMIT 2;
SELECT completed_slot, completed_at, owner, expires, epoch FROM bmprodbmgeoip.GeoIpRefresh;
SELECT version, records, epoch FROM bmprodbmgeoip.GeoIpImport ORDER BY version;
```

On both workers inspect `systemctl status bmgeoip-refresh.timer`,
`systemctl show -p DropInPaths bmgeoip-refresh.service` and
`journalctl -u bmgeoip-refresh.service`. Both workers check the request.
The existing claim allows one publisher. Only a committed publication
advances the completed slot. Compare both lookup pods' `/ready` and
`/api/data-status` responses with the published counts. Unchanged data
can reuse a previous generation.

## Recovery and scope

The Agent waits up to seven hours, checking every 30 seconds. A failed
import leaves the request pending. The existing ten-minute lease and
worker polls govern the retry. Check publication before retrying a failed
JS7 order. An order for a completed week is a successful no-op. A new
request for that week cannot force a reload. Delayed work coalesces to the
latest eligible week. If JS7 is down at the deadline, inspect the actual
queue and latest request after recovery. No new week can start without
its request. The 01:00 boundary is part of the BMGeoIP slot contract.
Change the corresponding slot logic and tests together if that changes.

This uses the existing private `bmcal` installation and
Deneb images. Keep the Agent restricted to trusted workflows. Client
code and credentials are mounted only there, but all jobs in that
Agent share its OS identity. Use the client-enabled manifest
`python3 -B -m deploy.e2 geoip --worker WORKER` for reinstalls.
The original E2 `run` manifest lacks the client. Planned moves using
`scripts/move-e2` preserve the existing mounts. Avoid moving during imports.

## Installation record

The following steps are for a new installation on the same infrastructure.
The current installation already has them. Check worker addresses, database
names, user grants, the active operator identity and the existing JOC
inventory before applying changes. Do not overwrite an occupied path.

1. Use the [BMOps operator helper](../deploy/geoip_database.py) with
   `python3 -B -m deploy.geoip_database`. It creates the
   [request table](../sql/geoip.sql), grants the native writers read
   access and provisions a TLS-only login. The Agent can insert and read
   slot keys and read only the completion column of the existing claim table.
   FreeIPA owns the `bmcal-geoip-db` vault. The Agent receives the
   `geoip-request` Secret as a read-only file.
2. Run `scripts/stage-geoip` with JDK 17 to compile the
   [client](../clients/geoip/GeoIpRequest.java). It uses the existing JDBC
   driver. Apply the client-enabled StatefulSet during an idle window.
   For an existing pod, scale to zero and wait for deletion before applying
   the manifest on the current worker. Verify 3/3 readiness.
3. With the Cockpit forward active, run `python3 -B -m deploy.geoip`
   with each action separately in this order — `calendar`, `workflow`,
   then `schedule`. Wait for asynchronous workflow deployment.
   Check the released schedule. Seed upcoming Sundays with
   `python3 -B -m deploy.geoip seed YYYY-MM-DD YYYY-MM-DD`. This is
   scoped to BMGeoIP and disables overwrite. Verify with `status`.
4. Run `scripts/install-geoip-poller WORKER`, check the logs,
   then repeat on the other worker. The [drop-in](../clients/geoip/bmcal.conf)
   selects [the poller](../clients/geoip/poll.py) using the installed
   BMGeoIP virtual environment, service credentials, scratch directory
   and sandbox. It leaves both upstream unit files unchanged.
5. Rehearse with an already published week, then observe the next due
   publication. Keep both timers active. After upgrading BMGeoIP,
   verify that the adapter still imports the installed refresh interfaces.

For rollback, stop new JS7 submissions for this client and review
already submitted orders. Do not interrupt an active import. On each
idle worker move only `bmcal.conf` out of
`/etc/systemd/system/bmgeoip-refresh.service.d/`, reload systemd and
check the effective service entry point and next timer. The original
native schedule then owns the weekly trigger again. Preserve the
request table, publication data, credentials and history. Retire the
drop-in before uninstalling the native refresh role.
