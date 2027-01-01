# BMCal development

Start each task in this checkout with `dl start` (or `/opt/prod/devlog/bin/dl start`).
Follow [DevLog](.agents/skills/bmforge-dl/SKILL.md) through completion.
Read [the scenario index](docs/up/README.md) and use the pinned
[Unified Process](.agents/skills/bmforge-up-docs/SKILL.md),
[engineering contract](.agents/skills/bmforge-project/SKILL.md) and
[test guidance](.agents/skills/bmforge-testing/SKILL.md).
Run `python3 .agents/bmforge/manage.py check --project .` before BMForge-derived edits.
Keep the scenario, test observations and unreleased changelog in step.

This is a JS7 extension. Keep the upstream revision explicit and upstream edits
small and reviewable. Use isolated fixtures. Never put real credentials in the
tree. Publication, deployment and changes to shared infrastructure require
separate authorization.
