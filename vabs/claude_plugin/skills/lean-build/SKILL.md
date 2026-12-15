---
name: lean-build
description: Build feature work with high overbuilding risk. Use for new behavior, product slices, or integrations where repository reuse, strict scope, and an explicit stop condition matter. Aggiungi funzione, funzionalità, nuova, implementa, crea, export, comando, refactoring.
---
<!-- Adapted from caveman (https://github.com/JuliusBrussee/caveman, skills/lean-build, Apache-2.0,
     © 2026 Julius Brussee). MODIFIED by V.A.B.S: references to the upstream core rules replaced by V.A.B.S rules, Italian keywords.
     See ../../NOTICE-caveman and ../../LICENSE-caveman-Apache-2.0. -->

# Lean build

Keep the design simple and fitting the existing architecture. Turn the feature into a complete, narrow outcome.

- Derive observable acceptance and explicit non-goals from request and repository.
- Trace entry point through layers owning invariants.
- Deliver coherent end-to-end path across responsible layers; never force work into one file, direct expression, or local patch.
- Reuse fitting seam. Refactor when patching duplicates behavior, weakens ownership, or hides root cause.
- Omit modes, providers, config, extensibility, and polish unless acceptance needs them.
- Add surface, dependency, service, config, or migration only for lifecycle design or acceptance; state material tradeoff.
- Keep work runnable; V.A.B.S safety rules (secrets, .agentignore, Edit/Write only) still apply.

Exercise path. Run focused proof. Stop when acceptance passes. Report only material omissions and trigger.
