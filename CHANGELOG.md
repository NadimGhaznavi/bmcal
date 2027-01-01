# Changelog

## [Unreleased]

## [1.0.0] - 2027-01-01 @ 07:01

### Summary

BMCal schedules weekly BMGeoIP updates in JS7. A controlled handoff
moves the scheduler into the private bmcal namespace while retaining
the existing Galera journals, Cockpit configuration and job history.

### Added

- Added a production manifest, configuration transfer and checks for
  zero active writers before startup. Added a comparison of scheduled
  work and completed tasks across the move.

- Released the BMGeoIP Sunday schedule in Cockpit. Both native workers
  check for the requested week before claiming a refresh. The Agent
  waits for publication and repeated requests reuse one slot.
- Added an isolated two-family import and recovery test, the live
  handoff observations and a rollback procedure.

- Built private Deneb Controller and Agent images and a single-pod
  deployment with stock JS7 Cockpit, isolated runtime accounts and
  Galera persistence. Added a repeatable move and result check.
- Recorded the two worker moves, the missing-image delay and the
  Cockpit history replay timing in the UC-001 evaluation.

- Pinned project, UP, testing, DevLog, credentials, containerization and
  checkpoint skills from BMForge 0.40.1.
- Documented the operator's relocation scenario and the assumption that
  K3s, FreeIPA and Galera remain healthy.
- Added an optional MariaDB store and a patch for JS7 2.9.2 that keeps
  JS7's normal event format and readers.
- Added a disposable database fixture, byte and retention checks, a missing
  chunk test and a Controller and Agent relocation test.
