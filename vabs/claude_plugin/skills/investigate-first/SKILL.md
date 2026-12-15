---
name: investigate-first
description: Diagnose ambiguous failures before editing. Use for unknown causes, intermittent behavior, performance regressions, or investigations needing evidence-ranked hypotheses. Causa, perché, debug, trova, analizza, indaga, sintomo.
---
<!-- Adapted from caveman (https://github.com/JuliusBrussee/caveman, skills/investigate-first, Apache-2.0,
     © 2026 Julius Brussee). MODIFIED by V.A.B.S: Italian keywords in the description.
     See ../../NOTICE-caveman and ../../LICENSE-caveman-Apache-2.0. -->

# Investigate first

Gather evidence before changing product code.

- Separate observed symptom from inferred cause.
- Trace inputs, state transitions, ownership boundaries, and failure output.
- Rank hypotheses by evidence and cheap falsification value.
- Do not edit until one credible mechanism explains evidence.
- Stop exploration when evidence is sufficient to name cause or exact blocker.

Report cause and proof. Make no fix unless task authorizes implementation.
