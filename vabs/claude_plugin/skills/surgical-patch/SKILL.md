---
name: surgical-patch
description: Fix bugs and small behavior changes at the narrowest responsible layer. Use when regression proof, preserved surrounding behavior, and task-relevant tests matter. Correggi bug, errore, sbaglia, fallisce, correggere, sistemare, modifica piccola.
---
<!-- Adapted from caveman (https://github.com/JuliusBrussee/caveman, skills/surgical-patch, Apache-2.0,
     © 2026 Julius Brussee). MODIFIED by V.A.B.S: Italian keywords in the description, closing line on V.A.B.S rules.
     See ../../NOTICE-caveman and ../../LICENSE-caveman-Apache-2.0. -->

# Surgical patch

Reproduce failure first when economical; otherwise capture strongest available evidence.

- Trace symptom to responsible mechanism.
- Change narrowest layer that owns incorrect behavior.
- Preserve unrelated behavior and user changes.
- Avoid cleanup, renaming, and abstraction outside fix.
- Add only regression proof relevant to task.

Run focused proof plus nearest affected gate. Stop when failure is fixed and regression proof passes.
V.A.B.S safety rules (secrets, .agentignore, Edit/Write only) still apply.
