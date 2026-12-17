# SpliceVis comparison scene. Open this .py file in UCSF ChimeraX (File > Open).
# Loads deposited coordinates, checks their version, and restores the exact fits.
# No matchmaker is run. Overlay is the default; toggle models without changing the camera.
# Internet required unless pdb/<pdb_id>.cif is next to this script.
# Ribbons, lighting and selection outlines differ between Mol* and ChimeraX.
import json
from pathlib import Path
import numpy as np
from chimerax.core.commands import run, create_alias
from chimerax.core.errors import UserError
from chimerax.atomic import AtomicStructure
from chimerax.geometry import Place
from chimerax.graphics import MonoCamera, OrthographicCamera

SCENE = json.loads(__SPLICEVIS_SCENE_JSON__)


def _place(matrix):
    # Mol*: column-major 4x4; ChimeraX: row-major 3x4.
    return Place(matrix=np.asarray(matrix, dtype=float).reshape((4, 4), order='F')[:3])


def _camera_place(camera):
    eye = np.asarray(camera['position'], dtype=float)
    back = eye - np.asarray(camera['target'], dtype=float)
    back /= np.linalg.norm(back)
    right = np.cross(np.asarray(camera['up'], dtype=float), back)
    right /= np.linalg.norm(right)
    up = np.cross(back, right)
    return Place(matrix=np.column_stack((right, up, back, eye)))


def _set_camera(session, camera):
    view = session.main_view
    if camera['mode'] == 'orthographic':
        native = OrthographicCamera(field_width=camera['fieldWidth'])
    else:
        native = MonoCamera()
        native.field_of_view = camera['horizontalFov']
    native.position = _camera_place(camera)
    view.camera = native
    view.center_of_rotation = np.asarray(camera['target'], dtype=float)
    view.clip_planes.clear()


def _save_view(session, name, models):
    run(session, 'view name ' + name, log=False)
    # A comparison view must not reset positions of unrelated open models.
    session._named_views.views[name].positions = {m: m.positions for m in models}


def _matches(residue, query):
    if residue.chain_id != query['auth_asym_id']:
        return False
    lo, hi = query.get('beg_auth_seq_id'), query.get('end_auth_seq_id')
    return (lo is None or residue.number >= lo) and (hi is None or residue.number <= hi)


def _check_coordinates(model, probes):
    residues = {}
    for residue in model.residues:
        residues.setdefault((residue.chain_id, residue.number, residue.insertion_code.strip()), []).append(residue)
    for probe in probes:
        key = (probe['chain'], probe['auth_seq_id'], probe.get('ins_code', '').strip())
        expected = np.asarray([probe['x'], probe['y'], probe['z']])
        atoms = [a for r in residues.get(key, []) for a in r.atoms if a.name == probe.get('atom', 'CA')]
        if not any(np.linalg.norm(a.coord - expected) <= .05 for a in atoms):
            raise UserError('Coordinates for %s differ from the exported scene. Re-export from an updated SpliceVis comparison.' % model.name)


def _style(model, entry):
    residues = model.residues
    colors = np.tile([216, 221, 228, 255], (len(residues), 1)).astype(np.uint8)
    for query in entry['palette']:
        rgb = tuple(int(query['color'][i:i+2], 16) for i in (1, 3, 5))
        for i, residue in enumerate(residues):
            if _matches(residue, query):
                colors[i, :3] = rgb
    selection = entry['selection']
    chosen = np.asarray([any(_matches(r, q) for q in selection['queries']) for r in residues])
    options = selection['options']
    alpha = np.full(len(residues), entry['baseOpacity'], dtype=float)
    if selection['queries'] and (options.get('only') or options.get('highlight')):
        alpha[:] = .15 if options.get('highlight') else 0
        alpha[chosen] = 1 if options.get('highlight') else entry['baseOpacity']
    for operation in entry.get('opacityOperations', []):
        mask = np.asarray([any(_matches(r, q) for q in operation['queries']) for r in residues])
        if operation['action'] == 'hide':
            alpha[mask] = 0
        else:
            alpha[:] = .15 if operation['action'] == 'highlight' else 0
            alpha[mask] = 1
    colors[:, 3] = np.rint(255 * alpha).astype(np.uint8)
    residues.ribbon_colors = colors
    residues.ring_colors = colors
    residues.ribbon_displays = alpha > 0
    model.atoms.displays = False
    from chimerax.atomic import Residue, Atom
    nucleic = residues.polymer_types == Residue.PT_NUCLEIC
    residues.ring_displays = nucleic & (alpha > 0)
    # Native selection outline is different from Mol* but marks the same residues.
    for i, residue in enumerate(residues):
        residue.atoms.colors = colors[i]
        if nucleic[i]:
            residue.atoms.displays = bool(alpha[i] > 0)
            residue.atoms.draw_modes = Atom.STICK_STYLE
        residue.atoms.selected = bool(chosen[i])


def _show_scene_models(models, toggle=False):
    """Change visibility only: retain current zoom, orientation and alignment."""
    active = [m for m in models if not m.deleted]
    if not active:
        return 'Models closed'
    visible = [i for i, model in enumerate(active) if model.display]
    index = (visible[0] + 1) % len(active) if len(visible) == 1 else 0
    for i, model in enumerate(active):
        model.display = not toggle or i == index
    return active[index].name if toggle else 'All models'


def _query_key(query):
    return (query['auth_asym_id'], query.get('beg_auth_seq_id'), query.get('end_auth_seq_id'))


def _initial_component_ids(entry):
    applied = {_query_key(q) for q in entry['selection']['queries']}
    return {c['id'] for c in entry.get('components', [])
            if c['queries'] and all(_query_key(q) in applied for q in c['queries'])}


def _match_components(source, selected, target):
    chosen = [c for c in source.get('components', []) if c['id'] in selected]
    result, missing = {}, []
    for component in chosen:
        matches = [c for c in target.get('components', [])
                   if (source is target and c['id'] == component['id']) or
                   (source is not target and set(c['keys']).intersection(component['keys']))]
        if not matches:
            missing.append(component['label'])
        for match in matches:
            result[match['id']] = match
    return list(result.values()), missing


def _highlight_components(models, entries, source_index, selected, across=True):
    """Apply curated matches; never infer equivalence from colours or chain IDs."""
    results, messages = {}, []
    source = entries[source_index]
    for index, (model, entry) in enumerate(zip(models, entries)):
        if model.deleted or (not across and index != source_index):
            continue
        components, missing = _match_components(source, selected, entry)
        queries, found_ids = {}, set()
        for component in components:
            observed = [q for q in component['queries'] if any(_matches(r, q) for r in model.residues)]
            if not observed:
                missing.append(component['label'] + ' (not modelled)')
            else:
                found_ids.add(component['id'])
            for query in observed:
                queries[_query_key(query)] = query
        _style(model, dict(entry, opacityOperations=[], selection={'queries': list(queries.values()), 'options': {'highlight': True}}))
        results[index] = found_ids
        if missing:
            messages.append(entry['pdb_id'].upper() + ': not found / annotated — ' + ', '.join(dict.fromkeys(missing)))
    return results, '; '.join(messages)


def _focus_component(session, model, component):
    if model.deleted:
        return 'This model has been closed.'
    from chimerax.atomic import Residues
    residues = Residues([r for r in model.residues if any(_matches(r, q) for q in component['queries'])])
    if not len(residues):
        return component['label'] + ': no modelled residues found.'
    coords = residues.atoms.scene_coords
    # Keep one-residue features comfortably framed; avoid aggressive clipping.
    from chimerax.geometry import Bounds
    low, high = coords.min(axis=0), coords.max(axis=0)
    center = (low + high) / 2
    half = np.maximum((high - low) / 2, 8.0)
    model.display = True
    view = session.main_view
    view.clip_planes.clear()
    view.view_all(Bounds(center - half, center + half), pad=.15)
    view.center_of_rotation = center
    return 'Focused ' + component['label']


def _cartoon_preset(session, models, preset):
    """Change ribbon geometry only, preserving scene visibility and highlights."""
    if preset not in ('thin', 'thick'):
        raise ValueError('Unknown cartoon preset: ' + preset)
    live = [m for m in models if not m.deleted]
    if not live:
        return
    spec = '#' + ','.join(m.id_string for m in live)
    width, thickness = (2, 1) if preset == 'thin' else (4, 3)
    run(session, '; '.join([
        f'cartoon style {spec} width {width} thickness {thickness} arrows true arrowScale 1.5',
        f'cartoon style {spec} & ~(nucleic|strand) xsection round',
        f'cartoon style {spec} & (nucleic|strand) xsection rectangle',
        f'cartoon style {spec} & nucleic xsection round width {width} thickness {width}',
    ]), log=False)


# Shared RNA 2D panel. Keep identical in the two self-contained ChimeraX templates.
def _open_rna_panel(session, model, pdb, viewer, chains=None):
    """Connect the existing atlas selection channel to one live atomic model."""
    from uuid import uuid4
    from chimerax.core.tools import ToolInstance
    from chimerax.ui import MainToolWindow
    from Qt.QtCore import QUrl, QUrlQuery
    from Qt.QtWidgets import QVBoxLayout, QLabel, QPushButton
    from Qt.QtWebEngineWidgets import QWebEngineView
    from Qt.QtWebEngineCore import QWebEnginePage
    from chimerax.atomic import Residues
    from chimerax.geometry import Bounds
    import numpy as np

    if model is None or model.deleted:
        session.logger.warning("This structure has been closed.")
        return
    for tool in session.tools.list():
        if getattr(tool, "_sv_rna_model", None) is model:
            tool.display(True)
            return tool
    if viewer not in {"human-series", "yeast-series", "rna-network", "elegans-series", "remaining-series"}:
        return
    pdb = pdb.lower()
    if len(pdb) != 4 or not pdb.isalnum():
        return
    token = uuid4().hex
    filename = viewer + ".html"
    folder = Path(__file__).resolve().parent
    if folder.name == "selection_browser_scripts":
        folder = folder.parent.parent / "web"
    local = folder / filename
    url = "https://plaschka-lab.github.io/SpliceVis/web/" + filename
    if folder.name == "web" and local.is_file() and (folder / "rna-tab-link.js").is_file():
        url = local.as_uri()
    target = QUrl(url + "?pdb=" + pdb + "&link=" + token)
    bridge = """
    (() => {
        if (!window.SpliceVisRnaTabLink) return false;
        document.body.classList.add('embedded');
        const args = new URLSearchParams(location.search);
        const pdb = args.get('pdb'), token = args.get('link');
        window.svHost = SpliceVisRnaTabLink.host({
            token, current:()=>({pdb,active:true}),
            focus: p => {
                console.info(token + JSON.stringify([p.pdb_id,p.chain,p.auth_residues]));
                return true;
            }
        });
        return !!window.svHost;
    })()
    """

    class MapPage(QWebEnginePage):
        def valid(self, url):
            query = QUrlQuery(url)
            return (url.scheme() == target.scheme() and url.authority() == target.authority()
                    and url.path() == target.path() and query.queryItemValue("pdb") == pdb
                    and query.queryItemValue("link") == token)

        def acceptNavigationRequest(self, url, kind, main):
            return main and self.valid(url)

        def javaScriptConsoleMessage(self, level, message, line, source):
            if self.panel and message.startswith(token) and self.valid(self.url()):
                try:
                    self.panel.focus_bases(*json.loads(message[len(token):]))
                except (ValueError, TypeError, RuntimeError) as error:
                    self.panel.status.setText("Cannot focus these bases. " + str(error))

    class RnaPanel(ToolInstance):
        SESSION_SAVE = False

        def __init__(self):
            super().__init__(session, "RNA 2D · " + pdb.upper() + " #" + model.id_string)
            self._sv_rna_model = model
            self.tool_window = MainToolWindow(self)
            layout = QVBoxLayout(self.tool_window.ui_area)
            self.view = QWebEngineView()
            page = MapPage(self.view)
            page.panel = self
            self.view.setPage(page)
            self.view.setMinimumSize(360, 370)
            self.status = QLabel("Loading RNA network…")
            self.status.setWordWrap(True)
            self.status.setMinimumHeight(20)
            self.retry = QPushButton("Reload RNA network")
            self.retry.clicked.connect(lambda *_: self.view.load(target))
            self.retry.hide()
            layout.addWidget(self.view, 1)
            layout.addWidget(self.status)
            layout.addWidget(self.retry)
            self.tool_window.manage(placement=None)
            self.tool_window.ui_area.window().resize(750, 650)
            self.view.loadFinished.connect(self.loaded)
            self.view.load(target)
            self.handler = session.triggers.add_handler("remove models", self.removed)

        def removed(self, trigger, removed):
            if model in removed:
                self.delete()

        def delete(self):
            self.handler.remove()
            self.view.page().panel = None
            self.view.stop()
            super().delete()

        def loaded(self, ok):
            if ok:
                self.view.page().runJavaScript(bridge, self.connected)
            else:
                self.connected(False)

        def connected(self, ok):
            self.retry.setVisible(not ok)
            self.status.setText("Click a base or drag a range to focus in ChimeraX." if ok else
                                "RNA network unavailable. Check your connection and retry.")

        def focus_bases(self, entry, chain, numbers):
            if (model.deleted or entry != pdb or not isinstance(chain, str)
                    or not isinstance(numbers, list) or not 1 <= len(numbers) <= 10000
                    or not all(type(i) is int for i in numbers)):
                return
            chain = (chains or {}).get(chain, chain)
            wanted = set(numbers)
            matches = [r for r in model.residues if r.chain_id == chain
                       and r.number in wanted and r.polymer_type == r.PT_NUCLEIC]
            if not matches:
                self.status.setText("No matching RNA coordinates in this model.")
                return
            atoms = Residues(matches).atoms
            xyz = atoms.scene_coords
            lo, hi = xyz.min(axis=0), xyz.max(axis=0)
            center, half = (lo + hi) / 2, np.maximum((hi - lo) / 2, 8.)
            model.display = True
            model.atoms.selected = False
            atoms.selected = True
            view = session.main_view
            view.clip_planes.clear()
            view.view_all(Bounds(center - half, center + half), pad=.15)
            view.center_of_rotation = center
            count = "1 base selected" if len(matches) == len(wanted) == 1 else f"{len(matches)} of {len(wanted)} bases selected"
            self.status.setText(f"#{model.id_string} /{chain} · {count}")

    return RnaPanel()
# End shared RNA 2D panel


def _scene_controls(session, models, entries):
    if not session.ui.is_gui:
        return
    from chimerax.core.tools import ToolInstance
    from chimerax.ui import MainToolWindow
    from Qt.QtCore import Qt
    from Qt.QtGui import QColor, QIcon, QPixmap
    from Qt.QtWidgets import (QHBoxLayout, QVBoxLayout, QPushButton, QLabel,
                              QComboBox, QLineEdit, QTreeWidget,
                              QTreeWidgetItem, QCheckBox, QHeaderView)

    class SceneControls(ToolInstance):
        SESSION_SAVE = False

        def __init__(self):
            super().__init__(session, 'Spliceosome3D components' if len(models)==1 else 'Spliceosome3D comparison')
            self.tool_window = MainToolWindow(self)
            layout = QVBoxLayout(self.tool_window.ui_area)
            row = QHBoxLayout()
            self.visible_label = QLabel('All models')
            self.visible_label.setTextFormat(Qt.PlainText)
            for label, toggle, tip in [
                ('Show all models', False, 'Show all aligned models, keeping the current zoom and orientation'),
                ('Next model', True, 'Show the next model, keeping the current zoom and orientation'),
            ]:
                button = QPushButton(label)
                button.setToolTip(tip)
                button.clicked.connect(lambda checked=False, cycle=toggle: self.change_visibility(cycle))
                button.setVisible(len(models)>1)
                row.addWidget(button)
            layout.addLayout(row)
            self.visible_label.setVisible(len(models)>1)
            layout.addWidget(self.visible_label)
            ribbon_row = QHBoxLayout()
            ribbon_row.addWidget(QLabel('Ribbons'))
            self.cartoon_preset = QComboBox()
            self.cartoon_preset.addItem('Thin ribbons', 'thin')
            self.cartoon_preset.addItem('Thick ribbons', 'thick')
            self.cartoon_preset.setToolTip('Change ribbons for all exported models; keeps highlights, visibility and view')
            self.cartoon_preset.currentIndexChanged.connect(lambda *_: _cartoon_preset(session, models, self.cartoon_preset.currentData()))
            ribbon_row.addWidget(self.cartoon_preset)
            self.model_choice = QComboBox()
            for entry in entries:
                self.model_choice.addItem(entry['pdb_id'].upper() + ' · ' + entry['state'])
            model_row = QHBoxLayout()
            model_row.addWidget(self.model_choice, 1)
            self.rna_button = QPushButton('RNA 2D')
            self.rna_button.setToolTip('Open the RNA network for this model')
            self.rna_button.clicked.connect(self.open_rna)
            model_row.addWidget(self.rna_button)
            layout.addLayout(model_row)
            self.search = QLineEdit()
            self.search.setPlaceholderText('Find protein, RNA or annotated feature')
            layout.addWidget(self.search)
            self.tree = QTreeWidget()
            self.tree.setColumnCount(2)
            self.tree.setHeaderLabels(['Component', 'Select'])
            self.tree.header().setStretchLastSection(False)
            self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
            self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
            self.tree.setMinimumHeight(220)
            self.tree.itemChanged.connect(self.checked)
            self.tree.currentItemChanged.connect(lambda *_: self.update_count())
            self.tree.itemClicked.connect(lambda item, col: self.focus() if col == 0 else None)
            layout.addWidget(self.tree)
            self.across = QCheckBox('Apply highlights across models')
            self.across.setChecked(True)
            self.across.setVisible(len(models)>1)
            layout.addWidget(self.across)
            row = QHBoxLayout()
            self.highlight = QPushButton('Highlight selected')
            self.highlight.clicked.connect(self.apply_highlights)
            clear = QPushButton('Clear selection')
            clear.clicked.connect(self.clear)
            for button in (self.highlight, clear):
                row.addWidget(button)
            layout.addLayout(row)
            self.count = QLabel()
            layout.addWidget(self.count)
            hint = QLabel('Tick to select. Click a component name to zoom.')
            hint.setWordWrap(True)
            layout.addWidget(hint)
            self.message = QLabel()
            self.message.setTextFormat(Qt.PlainText)
            self.message.setWordWrap(True)
            layout.addWidget(self.message)
            layout.addLayout(ribbon_row)
            self.selected = {i: _initial_component_ids(e) for i, e in enumerate(entries)}
            self.loading = False
            self.model_choice.currentIndexChanged.connect(self.populate)
            self.search.textChanged.connect(self.filter)
            self.tree.itemActivated.connect(lambda item, col: self.focus() if col == 0 else None)
            self.populate()
            self.tool_window.manage(placement='side')

        def change_visibility(self, toggle):
            self.visible_label.setText(_show_scene_models(models, toggle))
            if toggle:
                index = next((i for i, m in enumerate(models) if not m.deleted and m.display), None)
                if index is not None:
                    self.model_choice.setCurrentIndex(index)

        def open_rna(self, *_):
            i = self.model_choice.currentIndex()
            _open_rna_panel(session, models[i], entries[i]['pdb_id'], entries[i].get('rna_viewer'))

        def populate(self, *_):
            self.loading = True
            index = self.model_choice.currentIndex()
            self.rna_button.setVisible(bool(entries[index].get('rna_viewer')))
            self.rows = {}
            self.tree.clear()
            self.headings = []
            for kind, label in [('protein', 'Proteins'), ('rna', 'RNA elements')]:
                components = [c for c in entries[index].get('components', []) if c['kind'] == kind]
                if not components:
                    continue
                section = QTreeWidgetItem(self.tree, [label, ''])
                section.setExpanded(True)
                self.headings.append(section)
                parents = {}
                # Parents precede children in exported RNA controls.
                for component in components:
                    parent = parents.get(component.get('parentKey')) if not component.get('wholeRna') else None
                    if kind == 'protein' and component.get('proteinGroup'):
                        label = component['proteinGroup']
                        if label not in parents:
                            heading = QTreeWidgetItem(section, [label, ''])
                            heading.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsAutoTristate)
                            heading.setCheckState(1, Qt.Unchecked)
                            parents[label] = heading
                            self.headings.append(heading)
                        parent = parents[label]
                    item = QTreeWidgetItem(parent if parent is not None else section, [component['label'], ''])
                    item.setData(0, Qt.UserRole, component['id'])
                    item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
                    item.setCheckState(1, Qt.Checked if component['id'] in self.selected[index] else Qt.Unchecked)
                    item.setToolTip(0, ('Zoom to ' + component['label'] + '\n' + component.get('detail', '')).strip())
                    pixmap = QPixmap(12, 12)
                    pixmap.fill(QColor(component['color']))
                    item.setIcon(0, QIcon(pixmap))
                    self.rows[component['id']] = (item, component)
                    if component.get('wholeRna'):
                        parents[component['parentKey']] = item
            self.loading = False
            self.filter()
            self.update_count()

        def checked(self, item, column):
            if self.loading or column != 1:
                return
            selected = self.selected[self.model_choice.currentIndex()]
            key = item.data(0, Qt.UserRole)
            if key is None:
                return  # Qt propagates group checks to the child rows.
            if item.checkState(1) == Qt.Checked:
                selected.add(key)
            else:
                selected.discard(key)
            model = models[self.model_choice.currentIndex()]
            if not model.deleted:
                comp = self.rows[key][1]
                retained = [q for cid in selected for q in self.rows[cid][1]['queries']]
                for residue in model.residues:
                    if any(_matches(residue, q) for q in comp['queries']):
                        residue.atoms.selected = key in selected or any(_matches(residue, q) for q in retained)
            self.update_count()

        def filter(self, *_):
            query = self.search.text().strip().casefold()
            for heading in self.headings:
                heading.setHidden(True)
            for item, component in self.rows.values():
                text = ' '.join([component['label'], component.get('detail', ''), component.get('proteinGroup', ''), component.get('parentKey', '')]).casefold()
                item.setHidden(bool(query) and query not in text)
            # Keep matching children visible even when the group label does not match.
            for item, component in self.rows.values():
                parent = item.parent()
                if not item.isHidden():
                    while parent is not None:
                        parent.setHidden(False)
                        if query:
                            parent.setExpanded(True)
                        parent = parent.parent()
            self.update_count()

        def update_count(self):
            if self.loading:
                return
            self.count.setText(str(len(self.selected[self.model_choice.currentIndex()])) + ' selected')
            self.highlight.setEnabled(bool(self.selected[self.model_choice.currentIndex()]))


        def apply_highlights(self):
            index = self.model_choice.currentIndex()
            if models[index].deleted:
                self.message.setText('This model has been closed.')
                return
            results, message = _highlight_components(models, entries, index, self.selected[index], self.across.isChecked())
            # Retain source checkboxes even if a selected feature is unmodelled.
            for target, selected in results.items():
                if target != index:
                    self.selected[target] = selected
            self.message.setText(message or 'Highlights updated.')

        def clear(self):
            current = self.model_choice.currentIndex()
            for index, (model, entry) in enumerate(zip(models, entries)):
                if model.deleted or (not self.across.isChecked() and index != current):
                    continue
                self.selected[index] = set()
                _style(model, dict(entry, opacityOperations=[], selection={'queries': [], 'options': {}}))
            self.populate()
            self.message.setText('Component highlights cleared; model visibility is unchanged.')

        def focus(self):
            item = self.tree.currentItem()
            if item is None or item.isHidden() or item.data(0, Qt.UserRole) not in self.rows:
                return
            index = self.model_choice.currentIndex()
            component = self.rows[item.data(0, Qt.UserRole)][1]
            self.message.setText(_focus_component(session, models[index], component))

    SceneControls()

def _open_coordinates(session, pdb):
    local = Path(__file__).resolve().parent / 'pdb' / (pdb + '.cif')
    if local.is_file():
        source = str(local)
    else:
        # open_data treats https: as a database prefix when a format is
        # supplied. Fetch bytes first, then parse the resulting local file.
        from chimerax.core.fetch import fetch_file
        url = 'https://www.ebi.ac.uk/pdbe/entry-files/download/' + pdb + '.cif'
        source = fetch_file(session, url, 'PDB ' + pdb.upper(), pdb + '.cif', 'SpliceVis', timeout=120)
    return session.open_command.open_data(source, format='mmCIF')


def restore_scene(session, scene):
    opened = []
    try:
        for entry in scene['entries']:
            pdb = entry['pdb_id'].lower()
            models, _ = _open_coordinates(session, pdb)
            atomic = [m for m in models if isinstance(m, AtomicStructure)]
            if not atomic:
                for model in models:
                    model.delete()
                raise UserError('No atomic model was loaded for ' + pdb.upper())
            model = atomic[0]  # Mol* comparison also uses the first deposited model.
            opened.append(model)
            for other in models:
                if other is not model:
                    other.delete()
            model.name = pdb.upper() + ' · ' + entry['state']
            _check_coordinates(model, entry['probes'])
            model.position = _place(entry['transform'])
        # Keep structures top-level: native independent rotation otherwise rotates
        # a whole group when other models are open in the same session.
        session.models.add(opened)
        spec = '#' + ','.join(m.id_string for m in opened)
        # Thin_ribbons.cxc-inspired detail style, scoped to this comparison.
        run(session, 'cartoon %s' % spec, log=False)
        _cartoon_preset(session, opened, 'thin')
        run(session, 'nucleotides %s fill' % spec, log=False)
        for model, entry in zip(opened, scene['entries']):
            _style(model, entry)
            model.update_graphics_if_needed()
        run(session, 'set bgColor white; lighting soft; graphics silhouettes true; lighting depthCue false', log=False)
        prefix = 'sv' + opened[0].id_string.replace('.', '_')
        reference = next(e for e in scene['entries'] if e['pdb_id'] == scene['reference'])
        links = []
        # Native views retain the model matrices; aliases also restore visibility,
        # projection mode, and pivot, which native named views alone do not retain.
        for entry, model in zip(scene['entries'], opened):
            name = prefix + '_' + entry['pdb_id'].lower()
            _set_camera(session, entry['camera'])
            _save_view(session, name, opened)
            camera_cmd = 'camera ortho' if entry['camera']['mode'] == 'orthographic' else 'camera mono'
            pivot = ','.join('%.9g' % v for v in entry['camera']['target'])
            # Hiding a parent hides every child; set child display flags explicitly.
            command = '; '.join('hide %s models' % m.atomspec for m in opened) + '; show %s models; %s; view %s; cofr %s' % (model.atomspec, camera_cmd, name, pivot)
            if session.ui.is_gui:
                command += '; mouse left rotate'
            create_alias(name, command, user=True, logger=session.logger)
            links.append((entry['pdb_id'].upper(), name))
        _set_camera(session, reference['camera'])
        overlay_name = prefix + '_overlay'
        _save_view(session, overlay_name, opened)
        camera_cmd = 'camera ortho' if reference['camera']['mode'] == 'orthographic' else 'camera mono'
        pivot = ','.join('%.9g' % v for v in reference['camera']['target'])
        command = '; '.join('show %s models' % m.atomspec for m in opened) + '; %s; view %s; cofr %s' % (camera_cmd, overlay_name, pivot)
        if session.ui.is_gui:
            command += '; mouse left rotate'
        create_alias(overlay_name, command, user=True, logger=session.logger)
        run(session, overlay_name, log=False)
        _scene_controls(session, opened, scene['entries'])
        from html import escape
        buttons = ' · '.join('<a href="cxcmd:%s">%s</a>' % (name, escape(label)) for label, name in [('Reset view' if len(opened)==1 else 'Reset aligned overlay', overlay_name)] + links)
        model_help = 'Use Next model to cycle through aligned structures, or Show all models to see them together. Both buttons preserve your current zoom and orientation. ' if len(opened)>1 else ''
        session.logger.info('<b>SpliceVis scene restored</b><br>' + buttons + '<br>' + model_help + 'Use the Protein/RNA checkboxes and Highlight selected to change components; Click a component name to zoom while retaining highlights. Nucleotide bases use filled rings. The Log links reset to the exported views. Individual views retain each browser panel’s orientation and horizontal framing. Save a ChimeraX session (.cxs) to retain the named views and command aliases (the temporary button panel is not saved). Separate browser windows, shading and clipping are not reproduced.', is_html=True)
        return opened
    except Exception:
        for model in opened:
            if not model.deleted:
                if model.id is not None:
                    session.models.close([model])
                else:
                    model.delete()
        raise


RESTORED_MODELS = restore_scene(session, SCENE)
