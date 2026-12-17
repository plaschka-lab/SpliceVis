# Comparing spliceosome structures

Select up to five atlas rows, then choose **Compare selected**. Selection is retained
when filtering. The compact atlas basket shows selected PDB IDs, individual remove
buttons and Clear all. Remove individual entries or clear the set in the comparison
workspace. **Aligned 3D** opens first. Choose **Proteins** to inspect component
presence and copy-count differences. Chain-ID changes alone are not differences. Component colours match
the structure viewer; colours are not used to establish identity.

**RNA & substrate** compares annotated RNA, construct assignments and feature
coverage. Missing annotation does not establish biological absence. Deposited
residue numbers are labels, not aligned positions. **Overview** compares state,
species, resolution, publication year and chain/entity counts. **Evidence & links**
keeps confidence, validation context and source links available without ranking
structures by a single quality score.

## Aligned 3D

Opening Aligned 3D automatically loads all selected structures side by side (up
to five). Each model is fitted to the chosen reference; changing the reference or
view reloads the comparison. Cameras synchronize from any viewer, with an option
to disable synchronization. The blue reload button also allows retrying failures.
Overlay compares two selected entries. Shared-protein isolation applies across all
active structures and preserves component colours. Columns defaults to Auto, which wraps on smaller screens; choose 1–5 to
control the grid. Changing columns preserves loaded models, selections and views. A missing supported fit identifies the affected structure; choose another
reference or remove that structure before retrying. Changing tabs releases models.

Fits use sequence-aligned, modelled Cα atoms from a unique PRPF8 anchor, with SF3B1
as a fallback. They do not use author residue numbers as homology evidence. The
current acceptance criteria require at least 100 matched atoms, 35% sequence
identity, 60% sequence coverage, 25% modelled coverage, 60% retained fit positions,
core RMSD at most 3 Å. If the standard fit fails, a converged partial-core fit is
accepted when it contains at least 200 positions and 40% of matched residues; the
viewer flags this narrower fit and reports its counts. All-matched RMSD above 12 Å is reported as a warning about
displacement outside the fitted core, rather than rejecting an otherwise sound
core alignment. Existing accepted fits are preserved. If the initial monotone-trimmed fit is rejected, refinement retries and re-evaluates
all matched residues so positions displaced by the initial fit can rejoin the core.
The 60% retained fraction is checked after convergence, not during intermediate
fits in this retry. Retry refinement stops after at most 60 iterations. If borderline residues repeat a membership cycle, the fit retains the intersection of that cycle and finishes with monotone trimming. All coverage and RMSD thresholds still apply; other non-convergent fits are rejected.
If whole-anchor starts still fail, the fitter tries sequence-contiguous windows
of 200, 400 and 800 matched positions, at half-window strides. Each seed is refined
over all matched positions; the largest converged acceptable core is selected,
with core RMSD as the tie-breaker. This fallback keeps the 200-residue, 40% retained
and 3 Å core-RMSD gates and displays a region-seeded/core-only warning. It changes
the starting fit, not the sequence correspondences. For example, 7ABG–9S2F uses
859 of 1,877 matched PRPF8 Cα atoms at 1.1751 Å core RMSD (26.1473 Å across all
matched positions). Large domain motions outside that core remain visible.

Reported fit/core counts,
identity and both RMSDs make trimmed fits visible. The fitted anchor does not imply
that every other protein or domain shares the same conformation.

Sampled raw-coordinate probes check the downloaded model against the fitted
coordinate frame before displaying it. A mismatch, insufficient coverage or a
missing shared anchor leaves the alignment unavailable with a reason. Probes are
not an atom-for-atom model checksum. Errors identify the affected PDB entry.
After a deposition revision, update the original and canonical-chain coordinate
caches and rebuild every comparison involving that entry, together with its probes.
Changing probes alone would leave stale alignment matrices.
Use ChimeraX for custom anchors, local-domain fits, map inspection and advanced
representation control.

## Sharing a view

Copy the browser address to share the current atlas page. It records atlas filters and the selected PDB, component searches, the RNA split view, and comparison models and tabs. Back and Forward navigate between views. Camera orientation and transient 3D selections are local to the session.

## Focused viewing and proximity

In **Protein proximity**, choose **View** on a result to inspect the representative PDB beside the table. The viewer shows the two residues responsible for the reported minimum distance as sticks. Range searches initially frame the searched author-number range on the matching chain together with the nearby residue. **Focus closest contact** zooms to just the pair. Whole-protein searches go directly to the pair. The URL includes the submitted search, species/grouping settings and the open hit. On narrow screens the model opens below the table.


**Open in new tab** gives the selected structure its own tab with RNA/protein controls.
Protein search accepts canonical names and aliases. Check several protein boxes to
build a display selection, then use Hide selection or Show only selection. Filtering
the protein list retains the checked set. Clicking a protein or RNA name zooms without changing that set or applied highlights.
The shared **Clear selection** control shared by both tabs clears both protein and RNA
checkboxes without changing visibility or transparency. **Show all** restores full
visibility and opacity; **Reset view** resets the camera and clears the selection,
but leaves visibility unchanged. Feature labels are clickable;
when several chains match, choose a chain explicitly. A compact tooltip appears immediately on hover, keyboard focus or touch.
It shows the deposited residue number (when available), modelled status and features
at that aligned position. Feature bars inherit the sequence font so their coordinate
scale matches the nucleotide cells.
Selection outlines preserve
the component colours. Display options can hide or isolate a selection, restore all
components and toggle depth cue. Ordinary scrolling over the embedded atlas viewer
moves the page. To zoom the structure, hold **⌥ Option** on Mac or **Alt** on
other keyboards while scrolling, pinch on the trackpad, or use the + and −
buttons. The standalone, comparison and proximity viewers also accept ordinary
scrolling to zoom.

Proximity search offers **Whole protein** or a required integer residue range.
Only indexed modelled heavy-atom coordinates are searched. Unresolved regions and
unindexed structures are excluded. Ranges use deposited author numbering, which
can differ between species. Grouped results show the closest contact and retain all
associated PDB IDs in CSV. Distances are geometric observations; clashes can produce
very short distances and do not imply strong interactions.

The **ChimeraX scripts** menu offers a model-only script. Other options include
a primary map, systematic chain IDs and official usage links. Large maps take longer
to load. ChimeraX assigns the lowest free group number to each opened structure.
For the first structure in an empty session, type `select #1/A` to select chain A.
The coordinates are `#1.1`, RNA labels are under `#1.2`, and the optional primary
map is `#1.3.1`. Opening another structure uses the next free number. Saved
sessions retain the IDs they were saved with.

Use **Open alignment** at the top of the component panel to choose a pre-mRNA or snRNA sequence alignment for that structure. If there is only one alignment, the button opens it directly. Clicking a modelled residue focuses it in the associated structure.

The component panel searches proteins and RNA annotations together.
Tick a box to select residues in ChimeraX. Click a component name or magnifier to
zoom with thin ribbons. **Highlight selected** fades the surrounding structure.
**Clear selection** clears the checked components and their highlighting.
The footer groups **Thick** and **Thin** ribbons, **RNA labels**, and **Fit structure**.
Fitting restores the whole-model view and thick ribbons while keeping the selection.

Each aligned model has a searchable **Proteins / RNA elements** panel. Click a
name to focus its deposited chains or annotated residues; tick multiple entries
and choose **Highlight selected** to keep them fully visible while fading the rest
of the structure to 15% opacity. Matching components are highlighted across all
active viewers (including overlay models). Proteins match by curated component
identity, preserving distinctions such as Sm-ring context; RNA elements match by
annotation identifier and use each model’s own residue ranges. Matching does not
use colours, display labels or deposited chain IDs. Multiple selections are
combined. Partial matches highlight what is available; models with no match remain
unchanged and are named in the status message. The selection checkboxes update in
each affected panel. **Clear selection** restores that panel’s model; **Reset views**
restores the whole comparison. Name clicks and ordinary checkbox selections still
act locally. Camera synchronization also applies when focusing selections.

### Whole RNAs and annotated regions

The RNA elements list groups annotated regions beneath their whole RNA (for
example, U6 snRNA). Use the arrow to expand regions; the parent checkbox selects
all deposited chains belonging to that RNA, including modelled residues outside
annotated regions. Whole RNAs remain selectable even without feature annotations.
Highlight selected matches whole RNAs by curated component identity and regions
by feature identity, using each target's own chains and residue ranges. U6 and
U6atac remain distinct. Search includes all regions, automatically expands matching
groups, and retains the parent for context. Clearing search restores the previous
expansion state. The same hierarchy is available in the main and standalone 3D
viewers, where clicking an RNA name focuses its complete modelled chain.

### Zoom without replacing highlights

Checkboxes stage the components to highlight; press **Highlight selected** to apply
that set across matching viewers. Protein and RNA checks are retained when
switching categories and can be combined in one highlight set. Clicking a name
only zooms the camera and keeps the current highlights, opacity and checked items.
Expanding/collapsing groups and searching do not change the selection. With camera
synchronization enabled, the other cameras follow that zoom in the common aligned
coordinate frame.

Each viewer reports requested components or zoom targets that were not found or
not annotated. This is not a claim of biological absence. Partial matches still
highlight the available components; a viewer with no matches is left unchanged.
**Clear selection** restores one viewer and clears its checks and messages;
**Reset views** restores all viewers.

### Align on a selected shared protein

Choose **Shared protein**, then press **Align on selected protein** to replace the
current alignment using that protein's sequence-matched Cα atoms. Every active
mobile structure is fitted independently to the reference. This works in side-by-side
and overlay views. **Default alignment** restores the precomputed anchor fit.
The current alignment protein is shown next to the button. Repeated fitting uses
original deposited coordinates, so rotations do not accumulate; highlight/display
selections are reapplied after the transform changes. Reset views clears selections
and resets cameras, but does not change the alignment protein.

Interactive fitting uses Mol* 5.8.0 sequence alignment (BLOSUM62, gap opening −10,
extension −0.5) and minimum-RMSD rotation/translation routines. Modelled Cα atoms
are mapped through deposited polymer sequence positions, never author residue
numbers. Iterative outlier rejection includes residue re-entry and alternative
sequence-window starts. Fits require at least 10 matched modelled residues, 35%
sequence identity, 25% shared modelled coverage, a converged core retaining at least
40% of matched positions, and core RMSD ≤3 Å. Core counts, RMSD and all-matched
RMSD are reported; partial cores and large displaced domains receive warnings.
These interactive limits allow small proteins and deliberately differ from the
stricter default-anchor minimum counts. Every fit must pass before any model moves.

Only uniquely assigned single-copy proteins can be used as interactive anchors.
If a selected protein has multiple chains in any structure, alignment is disabled
with an explanation; the selection/show-only controls remain available. Use
ChimeraX for choosing particular copies or fitting custom domains. No other protein
is silently substituted when the requested fit is unavailable.

The small math bundle is built separately from the existing PDBe viewer, with
pinned versions and an MIT licence in `web/vendor/alignment-manifest.json` and
`web/vendor/molstar-alignment.LICENSE`. Rebuild with
`sh tools/build_alignment_math.sh` (Node/npm and curl required).

### Window order

Side-by-side windows default to the atlas splicing-cycle order (earlier states
first, left to right and then top to bottom). Entries in the same state keep
their basket order; unassigned states appear last. This is the atlas stage
grouping, not a claim that isolated particles or discard branches form one
linear reaction trajectory.

Use the left/right arrows in a viewer header to move that structure. This
switches Window order to Custom order. Choose Cycle order to restore the
default. Reordering moves the existing viewer and its component controls: it
does not reload models, change the reference, refit coordinates, or clear
highlights. The reference label stays with its structure in any position.
Custom order is retained across comparison tabs and view modes within the
current basket; clearing the basket resets it.

### Export a comparison scene to ChimeraX

Use **Export to ChimeraX** after loading Aligned 3D. Open the downloaded `.py`
script with **File → Open** in desktop ChimeraX. No separate Python installation
is needed. It loads the deposited models, checks coordinate-version probes and
uses the current alignment matrices directly, including a selected-protein fit.

The export retains component/feature colours, applied selected residues,
show-only visibility, highlight transparency and per-view camera poses. Ticked
boxes that have not yet been applied with Highlight selected are not exported.
It opens an aligned overlay using the reference camera. **Next model** cycles
through the structures in browser window order; **Show all models** shows them together.
Both buttons change only visibility, keeping the current camera, zoom, model
positions and highlights. The current model name appears below the buttons.
This avoids the empty-space zoom problem of placing models in a tiled scene.
The links in ChimeraX's Log restore the original overlay or individual camera
views, including each panel's original orientation and horizontal framing.
Canvas aspect ratio, ribbons, lighting, clipping and selection outlines differ
between renderers.
Existing models remain open, and the saved comparison views do not reposition
them. Internet access is required, or put original deposited `pdb/<id>.cif`
files alongside the exported script. Renamed-chain files are not suitable.

The component panel provides searchable Protein and hierarchical RNA lists with
selection checkboxes. Click a component name to zoom. **Highlight selected**
can apply matching annotated components across all compared models; missing or
unmodelled features are reported. Expanding groups and zooming do not change
highlights. **Clear selection** restores component visibility and colours.
The **Ribbons** menu switches between **Thin ribbons** and **Thick ribbons** for
all exported models without changing the camera, colours or transparency.
Nucleotide bases use filled rings with stick edges, retaining component colours
and transparency when highlights change. Explicit show-only selections still hide
unselected residues.

Save a `.cxs` ChimeraX session to retain models, native named views and command
aliases. The temporary button panel is not saved; use the aliases after reopening
(the Log lists their names, such as `sv1_overlay` and `sv1_7aav`).

Development: `tests/chimerax_scene_smoke.py` runs inside graphical ChimeraX.
Set `SPLICEVIS_TEST_SCENE` to a generated export and `SPLICEVIS_TEST_REPORT` to
an output JSON path, then run `ChimeraX --exit tests/chimerax_scene_smoke.py`.
The fixture should include an applied selection in each model. It checks exact
alignment restoration, selection/opacity, toggling without camera changes, individual
cameras, preservation of existing models and coordinate-mismatch cleanup.

Export regression tests execute scripts in the order declared by the page, verify late dependency loading, and validate component metadata for every published structure. The 8C6J/8I0W coordinate fixture covers borderline-residue convergence in both fitting directions.

Protein lists in the main viewer, comparison panels and exported ChimeraX controls are grouped by curated complex membership (including U5 snRNP and NTC/PRP19). Context-specific Sm proteins remain in their corresponding snRNP. Unassigned proteins remain visible under Other / unclassified. Group expansion is independent of selection; search reveals matching proteins within collapsed groups. Individual protein colours and cross-model identity matching are unchanged.

Single-structure viewers (including standalone tabs) offer Highlight selected,
Hide selection, Show only selection, Show all, and Export to ChimeraX. Protein
and RNA checkboxes can be combined; clicking a name only focuses the camera.
Protein group checkboxes select the entire group, including members hidden by a
search, and show a mixed state for partial selections. Small dots show each member protein’s colour; hover over a dot for its name. These group controls are
also present in comparisons and exported ChimeraX component panels.

Single-scene exports preserve camera framing, component colours, filled bases,
current selection and ordered visibility/highlight operations. Coordinate probes
come from the actually loaded model, so RNA-only entries do not require a protein
alignment anchor. Exports currently require one deposited model without transformed
assembly copies; unsupported assemblies report a clear message instead of exporting
incorrect coordinates. ChimeraX uses its ribbon representation, not arbitrary
representations added through the advanced Mol* controls.

YJU2B is classified as a disassembly factor (user-curated correction, 2026-12-11);
its established chain identifier and colour are unchanged.
