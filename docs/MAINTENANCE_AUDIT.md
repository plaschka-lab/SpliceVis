# Conservative maintenance audit — 11 December 2026

This pass reviewed the maintained public dashboard, viewer lifecycle and selection
adapters, scene export integration, script-copy actions, navigation and user-facing
documentation. It targeted confirmed defects and obsolete paths rather than changing
scientific results or restructuring the application wholesale.

## Changes

- Removed seven unused public-dashboard helpers: obsolete sidebar collapse, search
  shortcuts, the old feature-selection entry point, unused RNA-consistency rendering
  and badge code, and an unused systematic-chain-ID helper. Removed their dead state
  and an unused abstract-section allocation. The curation workspace's separate RNA
  consistency audit and its data remain intact.
- Moved selection count and Clear selection into the shared RNA/protein sidebar.
  RNA-only selections can now be cleared without switching to Proteins. Counts omit
  irrelevant zero categories and use singular/plural labels correctly.
- Consolidated RNA/protein name focus through one guarded helper. Missing modelled
  atoms and loading errors now report a message instead of an unhandled rejection;
  stale requests cannot overwrite a newer structure's status.
- Restricted main-viewer active-chip updates to its own protein list, preserving
  the comparison panels' independently managed state.
- Fixed repeated clipboard actions retaining a permanent Copied label, preserved
  original button labels and help after retry, and reported clipboard or missing
  script failures. Missing structures cannot produce an empty successful copy.
- Prevented cancelled model requests from starting a render and cleaned up
  subscriptions that complete synchronously.
- Corrected stale selection and Open in new tab documentation, documented group
  colour dots, reset/clear/show-all semantics and scene cartoon presets, included
  documentation in offline installations, and replaced a machine-specific setup
  example with a portable path.

Tests formerly exercising the unused feature-selection helper now exercise the
live sequence/alignment selection entry point, retaining cancellation and stale-load
coverage. New regressions cover focus errors, clipboard retries and loader cleanup.

## Validation

- 152 JavaScript tests and 27 Python release tests pass; release invariant validator
  reports no errors. Syntax and whitespace checks pass.
- Local desktop and 390-pixel viewport checks: RNA selection/clear, whole protein
  groups, expansion and camera-only protein focus.
- Local 8I0W/9FMD comparison: automatic alignment, shared NTC highlighting in both
  viewers, and actual ChimeraX scene download.
- Native ChimeraX integration check of that downloaded comparison scene.

## Deliberate boundaries

Alignment thresholds, deposited-coordinate validation, annotations, protein/RNA
colours, model transforms and ChimeraX representations were not changed. The
separate curation generators were not treated as dead code merely because the public
web UI does not call them. Generated root HTML remains built from web/index.html.

The large dashboard module and layered CSS could benefit from a later staged
reorganisation, with DOM-based integration tests preceding component extraction.
This audit does not establish that every browser, deposition or offline network
condition is defect-free. Transformed biological-assembly scene exports and native
ChimeraX panel persistence retain their documented limitations.
