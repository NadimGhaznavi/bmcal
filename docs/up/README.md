# BMCal project model

BMCal gives application owners a shared schedule across hosts and pods.
Operators can sequence work across applications and move the scheduling service
during maintenance. The architect accepts an interruption during relocation.

## Inception

Use JS7 Open Source. One K3s pod runs JOC Cockpit, Controller and Agent.
JOC uses the existing MariaDB service. The Controller and Agent each have their
own durable journal. BMOps owns infrastructure actions and credential delivery.
Application owners define the work. BMCal owns sequencing and scheduling.

**D-01 · Infrastructure boundary.** The architect guarantees healthy K3s,
FreeIPA and Galera. Hardware repair, quorum and infrastructure failover belong
to the platform. BMCal runs a single instance. The old writer stops before
its replacement starts. There is no application-level clustering or election.

| Actor and goal | Status |
| --- | --- |
| Operator moves the scheduler without losing scheduled work | [UC-001](UC-001.md) · [E1 and E2 passed](evaluation.md#deneb) |
| Application owner schedules recurring work | [UC-002](UC-002.md) · BMGeoIP schedule live |
| Operator promotes the existing schedule and history | [UC-003](UC-003.md) · production handoff |
| Operator sequences disruptive maintenance | Subsequent BMOps integration |

## Elaboration

The first two iterations test whether stock JS7 replay can recover the two
journals from MariaDB alone. [E1](UC-001.md#acceptance) exercises that path.
Keep the standard files as disposable working data. Revisit this decision if
the test needs a second event engine. Deployment and publication are outside E1.

[E2 · Deneb](evaluation.md#deneb) tested the physical move in both directions.
The operator controls placement, and the application owner verifies job
history. Use the [private deployment procedure](../deneb.md). [E3 · BMGeoIP](UC-002.md) puts the first weekly client schedule in
Cockpit. The existing native workers consume its requests through Galera.

Method — [project iteration guide](../../.agents/skills/bmforge-up-docs/references/specification.md#how-to-run-an-iteration).
The source reference is *The Unified Software Development Process*, chapters
13 and 14, especially sections 14.3 and 14.6 in BMForge's local reference library.
