#!/usr/bin/env python3
"""Open a small ChimeraX browser for generated named selections."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from chimerax.core.commands import run

_UNBOUND_MODEL = object()


def _ui_available(session) -> bool:
    return bool(getattr(getattr(session, "ui", None), "is_gui", False))


def _id_tuple(model_id: str) -> tuple[int, ...]:
    return tuple(int(part) for part in str(model_id).split(".") if part)


def _model_by_id(session, model_id: str):
    if not model_id:
        return None
    models = session.models.list(model_id=_id_tuple(model_id))
    return models[0] if models else None


def _parent_model_ids(model_id: str) -> list[str]:
    parts = str(model_id).split(".")
    return [".".join(parts[:idx]) for idx in range(1, len(parts))]


def _model_scope(session, spec, bound_model=_UNBOUND_MODEL):
    """Use the browser's exact atomic model, never a parent containing other models."""
    model_id = str(spec.get("structure_model_id", ""))
    if not re.fullmatch(r"[1-9]\d*(?:\.\d+)*", model_id):
        raise ValueError("This selection browser has no valid structure model ID.")
    model = _model_by_id(session, model_id)
    if model is None or not hasattr(model, "atoms"):
        raise ValueError(f"Structure #{model_id} is no longer open.")
    if bound_model is not _UNBOUND_MODEL and model is not bound_model:
        raise ValueError(f"Structure #{model_id} has been replaced; reopen its selection browser.")
    return f"#{model_id}"


def _alignment_url(page_url, model_id):
    parts = urlsplit(page_url)
    # The offline installer keeps the HTML two directories above embedded browsers.
    browser_dir = Path(__file__).resolve().parent
    if parts.scheme == "https" and browser_dir.name == "selection_browser_scripts":
        page = browser_dir.parent.parent / "rna_references" / Path(parts.path).name
        if page.is_file():
            parts = urlsplit(page.as_uri())._replace(query=parts.query, fragment=parts.fragment)
    query = dict(parse_qsl(parts.query))
    query["model_id"] = model_id
    return urlunsplit(parts._replace(query=urlencode(query)))


def ribbon_preset_commands(scope, preset):
    """Model-scoped subset of Matthias's Thin_ribbons.cxc preset.

    Thick uses protein width 4 / thickness 3; Thin uses width 2 / thickness 1.
    Nucleic cartoons use width/thickness 4 for Thick and 2 for Thin. Do not change colours, nucleotide annotation display, maps, or
    global lighting/background/camera. `divisions` is global even with a scope,
    so unlike the source template it is deliberately omitted here.
    """
    if not re.fullmatch(r"#[1-9]\d*(?:\.\d+)*", scope):
        raise ValueError("Ribbon presets require an exact structure model ID.")
    if preset not in ("overview", "detail"):
        raise ValueError("Choose Thick or Thin style.")
    width, thickness = (2, 1) if preset == "detail" else (4, 3)
    nucleic_size = 2 if preset == "detail" else 4
    return [
        f"cartoon style {scope} modeHelix default arrows true arrowsHelix false arrowScale 1.5 width {width} thickness {thickness} sides 12",
        f"cartoon style ({scope} & ~(nucleic|strand)) xsection round",
        f"cartoon style ({scope} & (nucleic|strand)) xsection rectangle",
        f"cartoon style ({scope} & nucleic) xsection round width {nucleic_size} thickness {nucleic_size}",
    ]


def apply_ribbon_preset(session, spec, preset, bound_model=_UNBOUND_MODEL):
    scope = _model_scope(session, spec, bound_model)
    for command in ribbon_preset_commands(scope, preset):
        run(session, command)


def _selection_has_atoms(session, target):
    from chimerax.core.commands import AtomSpecArg
    parsed, _, _ = AtomSpecArg.parse(target, session)
    return bool(len(parsed.evaluate(session).atoms))


def focus_named_selection(session, spec, data, bound_model=_UNBOUND_MODEL, *, select=True):
    """Select/focus only this browser's model and automatically use Detail."""
    scope = _model_scope(session, spec, bound_model)
    selector = str(data.get("name", ""))
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", selector):
        raise ValueError("This feature has no valid named selector.")
    target = f"({scope} & {selector})"
    if not _selection_has_atoms(session, target):
        raise ValueError("This feature has no modelled atoms in this structure.")
    apply_ribbon_preset(session, spec, "detail", bound_model)
    if select:
        run(session, f"select subtract {scope}")
        run(session, f"select add {target}")
    # 'view sel' would include an unrelated structure's preserved selection.
    run(session, f"view {target}")


def reset_structure_view(session, spec, bound_model=_UNBOUND_MODEL, *, clear_selection=True):
    scope = _model_scope(session, spec, bound_model)
    apply_ribbon_preset(session, spec, "overview", bound_model)
    if clear_selection:
        run(session, f"select subtract {scope}")
    run(session, f"view {scope}")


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


def open_selection_browser(session, spec_path: str) -> None:
    with open(spec_path, "r", encoding="utf-8") as handle:
        spec = json.load(handle)
    bind = getattr(session, '_splicevis_bind_spec', None)
    if bind is not None:
        spec = bind(spec)
    selectors = list(spec.get("selectors", []))
    if not selectors:
        session.logger.info("No spliceosome named selections are available for this structure.")
        return
    if not _ui_available(session):
        session.logger.info(
            f"Loaded {len(selectors)} spliceosome named selections; "
            "the selection browser is skipped in no-GUI ChimeraX."
        )
        return

    from chimerax.core.tools import ToolInstance
    from chimerax.ui import MainToolWindow
    from Qt.QtCore import QSize, Qt
    from Qt.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
    from Qt.QtWidgets import (
        QHBoxLayout,
        QLabel,
        QLineEdit,
        QMenu,
        QPushButton,
        QTreeWidget,
        QTreeWidgetItem,
        QVBoxLayout,
    )

    # Draw once at double resolution so standalone scripts need no external icons.
    pixmap = QPixmap(32, 32)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor("#29669b"))
    pen.setWidth(3)
    pen.setCapStyle(Qt.RoundCap)
    painter.setPen(pen)
    painter.drawEllipse(4, 4, 16, 16)
    painter.drawLine(18, 18, 28, 28)
    painter.drawLine(8, 12, 16, 12)
    painter.drawLine(12, 8, 12, 16)
    painter.end()
    pixmap.setDevicePixelRatio(2)
    zoom_icon = QIcon(pixmap)

    class SpliceosomeSelectionBrowser(ToolInstance):
        SESSION_ENDURING = False
        SESSION_SAVE = False

        def __init__(self, session, tool_name, spec, selectors):
            super().__init__(session, tool_name)
            self.spec = spec
            self.bound_model = _model_by_id(session, str(spec.get("structure_model_id", "")))
            self.selectors = selectors
            self.filtered = list(selectors)
            self._populating = False
            self.tool_window = MainToolWindow(self)
            parent = self.tool_window.ui_area
            layout = QVBoxLayout(parent)
            title = QLabel(
                f"{spec.get('pdb_id', '').upper()} named selections "
                f"({len(selectors)} total)"
            )
            heading = QHBoxLayout()
            heading.addWidget(title)
            heading.addStretch()
            pages = spec.get("alignments", [])
            if not pages and spec.get("alignment_url"):
                pages = [{"label": "pre-mRNA", "url": spec["alignment_url"]}]
            if pages:
                button = QPushButton("Open alignment", parent)
                if len(pages) == 1:
                    page = pages[0]
                    button.setToolTip("Open the " + page["label"] + " sequence alignment")
                    button.clicked.connect(lambda _, url=page["url"]: self._open_alignment(url))
                else:
                    button.setToolTip("Choose an RNA sequence alignment for this model")
                    menu = QMenu(button)
                    for page in pages:
                        action = menu.addAction(page["label"])
                        action.triggered.connect(lambda _, url=page["url"]: self._open_alignment(url))
                    button.setMenu(menu)
                heading.addWidget(button)
            panel = spec.get("rna_2d")
            if panel:
                self.rna_button = QPushButton("RNA 2D", parent)
                self.rna_button.setToolTip("Open the RNA network and focus bases in this model")
                self.rna_button.clicked.connect(lambda *_: _open_rna_panel(
                    self.session, self.bound_model, spec["pdb_id"], panel["viewer"], panel["chains"]))
                heading.addWidget(self.rna_button)
            layout.addLayout(heading)
            presets = QHBoxLayout()
            presets.addWidget(QLabel("Ribbons", parent))
            self.overview_button = QPushButton("Thick", parent)
            self.detail_button = QPushButton("Thin", parent)
            for button in (self.overview_button, self.detail_button):
                button.setCheckable(True)
                presets.addWidget(button)
            self.overview_button.setChecked(True)
            self.overview_button.setToolTip("Thick overview ribbons for this structure only; preserve component colours.")
            self.detail_button.setToolTip("Thinner protein ribbons for close inspection; also applied when focusing a feature. Nucleic cartoons use width and thickness 2.")
            presets.addStretch()
            from Qt.QtWidgets import QTabBar
            self.checked = set()
            self.before_fade = None
            self.expanded = set()
            self.tabs = QTabBar()
            for title in ("RNA elements", "Proteins", "Named groups"):
                self.tabs.addTab(title)
            self.tabs.setStyleSheet("QTabBar::tab {border:1px solid #c8d3df; border-radius:10px; padding:4px 10px; margin:1px;} QTabBar::tab:selected {background:#edf5ff; color:#15599d; border-color:#397abc;}")
            layout.addWidget(self.tabs)
            self.search = QLineEdit(parent)
            self.search.setPlaceholderText("Search proteins and RNA elements")
            self.search.setClearButtonEnabled(True)
            layout.addWidget(self.search)
            actions = QHBoxLayout()
            self.highlight = QPushButton("Highlight selected", parent)
            self.clear = QPushButton("Clear selection", parent)
            self.clear.setToolTip("Clear checked components and restore their original opacity")
            self.count = QLabel(parent)
            for widget in (self.highlight, self.clear, self.count):
                actions.addWidget(widget)
            hint = QLabel("Tick to select. Click a name or its magnifier to zoom.", parent)
            hint.setWordWrap(True)
            layout.addWidget(hint)
            self.tree = QTreeWidget(parent)
            self.tree.setHeaderHidden(True)
            self.tree.setIndentation(14)
            self.tree.setColumnCount(1)
            self.tree.setSelectionMode(QTreeWidget.NoSelection)
            self.tree.setStyleSheet("QTreeWidget {border:1px solid #d5dee6; border-radius:6px; padding:3px;}")
            layout.addWidget(self.tree)
            layout.addLayout(actions)
            # Keep camera, ribbon and annotation display controls in one footer.
            from Qt.QtWidgets import QToolButton
            labels = QToolButton(parent)
            labels.setText("RNA labels")
            labels.setPopupMode(QToolButton.InstantPopup)
            menu = QMenu(labels)
            for caption, visible in (("Show matching labels", True), ("Hide matching labels", False)):
                action = menu.addAction(caption)
                action.triggered.connect(lambda _, v=visible: self._labels(v))
            labels.setMenu(menu)
            self.label_menu = labels
            presets.addWidget(labels)
            self.clear_button = QPushButton("Fit structure", parent)
            self.clear_button.setToolTip("Fit the whole structure in view and restore thick overview ribbons")
            presets.addWidget(self.clear_button)
            layout.addLayout(presets)
            self.overview_button.clicked.connect(lambda: self._preset("overview"))
            self.detail_button.clicked.connect(lambda: self._preset("detail"))
            self.highlight.clicked.connect(self._highlight)
            self.clear.clicked.connect(self._clear)
            self.clear_button.clicked.connect(self._reset_view)
            self.search.textChanged.connect(self._populate)
            self.tabs.currentChanged.connect(self._populate)
            self.tree.itemExpanded.connect(lambda item: self._expansion(item, True))
            self.tree.itemCollapsed.connect(lambda item: self._expansion(item, False))
            self._populate()
            self.tool_window.manage("side")

        def _open_alignment(self, page_url):
            from chimerax.help_viewer.tool import HelpUI
            from Qt.QtCore import QUrl
            try:
                scope = _model_scope(self.session, self.spec, self.bound_model)
            except ValueError as error:
                self.session.logger.warning(str(error))
                return
            url = _alignment_url(page_url, scope[1:])
            viewer = HelpUI.get_viewer(self.session)
            target = QUrl(url)
            for i in range(viewer.tabs.count()):
                tab = viewer.tabs.widget(i)
                if tab.url() == target or tab.page().requestedUrl() == target and tab.url().isEmpty():
                    viewer.tabs.setCurrentIndex(i)
                    viewer.display(True)
                    return
            viewer.show(url, new_tab=True)

        def _expansion(self, item, opened):
            key = item.data(0, Qt.UserRole)
            if self._populating or self.search.text().strip() or not key:
                return
            if opened:
                self.expanded.add(key)
            else:
                self.expanded.discard(key)

        def _row(self, item, title, members, dots, focus=None):
            from Qt.QtWidgets import QWidget, QCheckBox
            widget = QWidget()
            line = QHBoxLayout(widget)
            line.setContentsMargins(2, 1, 3, 1)
            line.setSpacing(4)
            names = {m['name'] for m in members}
            box = QCheckBox()
            box.setAccessibleName("Include " + title)
            state = self.checked & names
            box.setCheckState(Qt.Checked if state == names else Qt.PartiallyChecked if state else Qt.Unchecked)
            box.clicked.connect(lambda flag: self._check(names, flag))
            line.addWidget(box)
            label = QPushButton(title)
            label.setFlat(True)
            label.setStyleSheet("QPushButton {text-align:left; border:none; padding:2px;}")
            if focus:
                label.setIcon(zoom_icon)
                label.setIconSize(QSize(14, 14))
                label.setCursor(Qt.PointingHandCursor)
                label.setAccessibleName("Zoom to " + title)
                label.setStyleSheet("QPushButton {text-align:left; border:1px solid transparent; padding:2px; border-radius:4px;} QPushButton:hover, QPushButton:focus {border-color:#397abc;}")
                label.setToolTip("Zoom to " + title + " · " + focus.get('atomspec',''))
                label.clicked.connect(lambda: self._zoom(focus))
            else:
                label.clicked.connect(lambda: item.setExpanded(not item.isExpanded()))
            line.addWidget(label)
            palette = QLabel()
            palette.setTextFormat(Qt.RichText)
            palette.setText(''.join('<span style="color:%s">●</span>' % QColor(c or '#888888').name() for c in dots))
            line.addWidget(palette)
            line.addStretch()
            item.setSizeHint(0, widget.sizeHint())
            self.tree.setItemWidget(item, 0, widget)

        def _check(self, names, on):
            scope = _model_scope(self.session, self.spec, self.bound_model)
            remaining = self.checked | names if on else self.checked - names
            changed = names if on else self.checked - remaining
            if changed:
                target = "(" + " | ".join(sorted(changed)) + ")"
                if not on and remaining:
                    # Whole RNAs, subfeatures and named groups can overlap.
                    target += " & ~(" + " | ".join(sorted(remaining)) + ")"
                action = "add" if on else "subtract"
                run(self.session, f"select {action} ({scope} & {target})")
            self.checked = remaining
            self._populate()

        def _populate(self, *_):
            self._populating = True
            try:
                self.tree.clear()
                active = ("RNA", "Proteins", "Named groups")[self.tabs.currentIndex()]
                query = self.search.text().strip().casefold()
                grouped = {}
                for row in self.selectors:
                    kind = row.get("family", "")
                    family = kind if kind in ("RNA", "Proteins") else "Named groups"
                    if family == active or (query and family in ("RNA", "Proteins")):
                        grouped.setdefault((family, row.get("group") or "Other"), []).append(row)
                self.filtered = []
                sections = {}
                for (family, group), rows in sorted(grouped.items()):
                    visible = [r for r in rows if query in ' '.join(str(r.get(k,'')) for k in ('group','name','label','atomspec','comment')).casefold()]
                    if not visible:
                        continue
                    self.filtered.extend(visible)
                    container = self.tree
                    if query:
                        if family not in sections:
                            section = QTreeWidgetItem(self.tree, ["RNA elements" if family == "RNA" else family])
                            section.setExpanded(True)
                            sections[family] = section
                        container = sections[family]
                    whole = next((r for r in rows if family == "RNA" and r.get("kind") == "viewer_component"), None)
                    parent = QTreeWidgetItem(container)
                    key = family + '/' + group
                    parent.setData(0, Qt.UserRole, key)
                    members = [whole] if whole else rows
                    title = group if whole else f"{group} ({len(rows)})"
                    self._row(parent, title, members, [r.get("color") for r in members], whole)
                    for r in sorted(visible,key=lambda r:r['label'].casefold()):
                        if r is not whole:
                            self._row(QTreeWidgetItem(parent), r['label'], [r], [r.get("color")], r)
                    parent.setExpanded(bool(query) or key in self.expanded)
                if query and not self.filtered:
                    QTreeWidgetItem(self.tree, ["No matching components"])
                self.label_menu.setEnabled(any(row.get("label_model_id") for row in self.filtered))
                self.highlight.setEnabled(bool(self.checked))
                self.count.setText(f"{len(self.checked)} selected")
            finally:
                self._populating = False

        def _zoom(self, data):
            focus_named_selection(self.session, self.spec, data, self.bound_model, select=False)
            self._preset_checked("detail")

        def _restore_colors(self):
            if self.before_fade:
                for objects, attr, colors in self.before_fade:
                    setattr(objects, attr, colors)
                self.before_fade = None

        def _highlight(self):
            scope = _model_scope(self.session, self.spec, self.bound_model)
            self._restore_colors()
            model = self.bound_model
            self.before_fade = [(obj, attr, getattr(obj,attr).copy()) for obj,attr in (
                (model.atoms,'colors'), (model.bonds,'colors'), (model.residues,'ribbon_colors'), (model.residues,'ring_colors'))]
            selection = ' | '.join(sorted(self.checked))
            if selection:
                run(self.session, f'transparency ({scope} & ~({selection})) 85 target abcfr')

        def _clear(self):
            _model_scope(self.session, self.spec, self.bound_model)
            self._restore_colors()
            self._check(self.checked.copy(), False)

        def _labels(self, visible):
            for row in self.filtered:
                if row.get('label_model_id'):
                    self._set_label_visible(row, visible)

        def _label_visible(self, data):
            model_id = data.get("label_model_id", "")
            model = _model_by_id(self.session, model_id)
            if model is None:
                return bool(data.get("label_default_visible"))
            if not getattr(model, "display", True):
                return False
            for parent_id in _parent_model_ids(model_id):
                parent = _model_by_id(self.session, parent_id)
                if parent is not None and not getattr(parent, "display", True):
                    return False
            return True

        def _set_label_visible(self, data, visible):
            model_id = data.get("label_model_id", "")
            model = _model_by_id(self.session, model_id)
            if model is None:
                self.session.logger.warning(
                    f"RNA label model #{model_id} is not open. "
                    "This menu controls labels created by the RNA label script."
                )
                return
            if visible:
                for parent_id in _parent_model_ids(model_id):
                    parent = _model_by_id(self.session, parent_id)
                    if parent is not None:
                        parent.display = True
            model.display = bool(visible)

        def _preset_checked(self, preset):
            self.overview_button.setChecked(preset == "overview")
            self.detail_button.setChecked(preset == "detail")

        def _preset(self, preset):
            try:
                apply_ribbon_preset(self.session, self.spec, preset, self.bound_model)
                self._preset_checked(preset)
            except Exception as error:
                self.session.logger.warning(f"Could not change ribbon style: {error}")

        def _reset_view(self):
            try:
                reset_structure_view(self.session, self.spec, self.bound_model, clear_selection=False)
                self._preset_checked("overview")
            except Exception as error:
                self.session.logger.warning(f"Could not reset this structure's view: {error}")

    tool_name = f"Spliceosome Selections {spec.get('pdb_id', '').upper()}".strip()
    SpliceosomeSelectionBrowser(session, tool_name, spec, selectors)
    session.logger.info(f"Opened spliceosome named selection browser with {len(selectors)} entries.")

# Embedded named-selection specification for remote execution from GitHub.
_EMBEDDED_SPEC_JSON = "{\"pdb_id\":\"6qx9\",\"structure_model_id\":\"345.1\",\"structure_group_id\":\"345\",\"selectors\":[{\"name\":\"sv_6qx9_protein_0\",\"atomspec\":\"#345.1/6A\",\"label\":\"DDX23\",\"color\":\"#CA9982\",\"group\":\"U4/U6 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_1\",\"atomspec\":\"#345.1/5C\",\"label\":\"EFTUD2\",\"color\":\"#6495ED\",\"group\":\"U5 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_2\",\"atomspec\":\"#345.1/6L2\",\"label\":\"LSM2\",\"color\":\"#F4A3A8\",\"group\":\"U6 / LSm ring\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_3\",\"atomspec\":\"#345.1/6L3\",\"label\":\"LSM3\",\"color\":\"#F4A3A8\",\"group\":\"U6 / LSm ring\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_4\",\"atomspec\":\"#345.1/6L4\",\"label\":\"LSM4\",\"color\":\"#F4A3A8\",\"group\":\"U6 / LSm ring\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_5\",\"atomspec\":\"#345.1/6L5\",\"label\":\"LSM5\",\"color\":\"#F4A3A8\",\"group\":\"U6 / LSm ring\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_6\",\"atomspec\":\"#345.1/6L6\",\"label\":\"LSM6\",\"color\":\"#F4A3A8\",\"group\":\"U6 / LSm ring\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_7\",\"atomspec\":\"#345.1/6L7\",\"label\":\"LSM7\",\"color\":\"#F4A3A8\",\"group\":\"U6 / LSm ring\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_8\",\"atomspec\":\"#345.1/6L8\",\"label\":\"LSM8\",\"color\":\"#F4A3A8\",\"group\":\"U6 / LSm ring\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_9\",\"atomspec\":\"#345.1/4D\",\"label\":\"NHP2L1\",\"color\":\"#A89264\",\"group\":\"U4/U6 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_10\",\"atomspec\":\"#345.1/2G\",\"label\":\"PHF5A\",\"color\":\"#375A40\",\"group\":\"U2 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_11\",\"atomspec\":\"#345.1/5E\",\"label\":\"PRP8BP\",\"color\":\"#E2F3F4\",\"group\":\"U5 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_12\",\"atomspec\":\"#345.1/4A\",\"label\":\"PRPF3\",\"color\":\"#E1DD1B\",\"group\":\"U4/U6 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_13\",\"atomspec\":\"#345.1/4BA,4BB\",\"label\":\"PRPF4\",\"color\":\"#E2C496\",\"group\":\"U4/U6 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_14\",\"atomspec\":\"#345.1/5D\",\"label\":\"PRPF6\",\"color\":\"#CFA785\",\"group\":\"U5 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_15\",\"atomspec\":\"#345.1/5A\",\"label\":\"PRPF8\",\"color\":\"#BFC3E8\",\"group\":\"U5 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_16\",\"atomspec\":\"#345.1/4C\",\"label\":\"PRPF31\",\"color\":\"#DFD570\",\"group\":\"U4/U6 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_17\",\"atomspec\":\"#345.1/RA\",\"label\":\"RBM42\",\"color\":\"#44A0A7\",\"group\":\"RNA-binding\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_18\",\"atomspec\":\"#345.1/5H\",\"label\":\"SART1\",\"color\":\"#D6937B\",\"group\":\"U5 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_19\",\"atomspec\":\"#345.1/2H\",\"label\":\"SF3A1\",\"color\":\"#55947F\",\"group\":\"U2 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_20\",\"atomspec\":\"#345.1/2I\",\"label\":\"SF3A2\",\"color\":\"#75A074\",\"group\":\"U2 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_21\",\"atomspec\":\"#345.1/2J\",\"label\":\"SF3A3\",\"color\":\"#9BCF91\",\"group\":\"U2 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_22\",\"atomspec\":\"#345.1/2A\",\"label\":\"SF3B1\",\"color\":\"#D5EAD0\",\"group\":\"U2 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_23\",\"atomspec\":\"#345.1/2B\",\"label\":\"SF3B2\",\"color\":\"#49926C\",\"group\":\"U2 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_24\",\"atomspec\":\"#345.1/2C\",\"label\":\"SF3B3\",\"color\":\"#487957\",\"group\":\"U2 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_25\",\"atomspec\":\"#345.1/2D\",\"label\":\"SF3B4\",\"color\":\"#77B088\",\"group\":\"U2 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_26\",\"atomspec\":\"#345.1/2E\",\"label\":\"SF3B5\",\"color\":\"#92BB8F\",\"group\":\"U2 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_27\",\"atomspec\":\"#345.1/5I\",\"label\":\"SNRNP27\",\"color\":\"#F4E7D2\",\"group\":\"U5 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_28\",\"atomspec\":\"#345.1/1A\",\"label\":\"SNRNP70\",\"color\":\"#8C3D78\",\"group\":\"U1 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_29\",\"atomspec\":\"#345.1/5B\",\"label\":\"SNRNP200\",\"color\":\"#AFEEEE\",\"group\":\"U5 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_30\",\"atomspec\":\"#345.1/1B\",\"label\":\"SNRPA\",\"color\":\"#C07AB6\",\"group\":\"U1 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_31\",\"atomspec\":\"#345.1/2K\",\"label\":\"SNRPA1\",\"color\":\"#58D68D\",\"group\":\"U2 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_32\",\"atomspec\":\"#345.1/2L\",\"label\":\"SNRPB2\",\"color\":\"#DAF7A6\",\"group\":\"U2 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_33\",\"atomspec\":\"#345.1/1C\",\"label\":\"SNRPC\",\"color\":\"#D7A3CF\",\"group\":\"U1 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_34\",\"atomspec\":\"#345.1/6B\",\"label\":\"TXNL4A\",\"color\":\"#C3BA7A\",\"group\":\"U4/U6 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_35\",\"atomspec\":\"#345.1/1SB\",\"label\":\"U1:SNRPB\",\"color\":\"#EAD7E8\",\"group\":\"U1 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_36\",\"atomspec\":\"#345.1/1S1\",\"label\":\"U1:SNRPD1\",\"color\":\"#EAD7E8\",\"group\":\"U1 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_37\",\"atomspec\":\"#345.1/1S2\",\"label\":\"U1:SNRPD2\",\"color\":\"#EAD7E8\",\"group\":\"U1 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_38\",\"atomspec\":\"#345.1/1S3\",\"label\":\"U1:SNRPD3\",\"color\":\"#EAD7E8\",\"group\":\"U1 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_39\",\"atomspec\":\"#345.1/1SE\",\"label\":\"U1:SNRPE\",\"color\":\"#EAD7E8\",\"group\":\"U1 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_40\",\"atomspec\":\"#345.1/1SF\",\"label\":\"U1:SNRPF\",\"color\":\"#EAD7E8\",\"group\":\"U1 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_41\",\"atomspec\":\"#345.1/1SG\",\"label\":\"U1:SNRPG\",\"color\":\"#EAD7E8\",\"group\":\"U1 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_42\",\"atomspec\":\"#345.1/2SB\",\"label\":\"U2:SNRPB\",\"color\":\"#D5F5E3\",\"group\":\"U2 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_43\",\"atomspec\":\"#345.1/2S1\",\"label\":\"U2:SNRPD1\",\"color\":\"#D5F5E3\",\"group\":\"U2 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_44\",\"atomspec\":\"#345.1/2S2\",\"label\":\"U2:SNRPD2\",\"color\":\"#D5F5E3\",\"group\":\"U2 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_45\",\"atomspec\":\"#345.1/2S3\",\"label\":\"U2:SNRPD3\",\"color\":\"#D5F5E3\",\"group\":\"U2 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_46\",\"atomspec\":\"#345.1/2SE\",\"label\":\"U2:SNRPE\",\"color\":\"#D5F5E3\",\"group\":\"U2 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_47\",\"atomspec\":\"#345.1/2SF\",\"label\":\"U2:SNRPF\",\"color\":\"#D5F5E3\",\"group\":\"U2 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_48\",\"atomspec\":\"#345.1/2SG\",\"label\":\"U2:SNRPG\",\"color\":\"#D5F5E3\",\"group\":\"U2 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_49\",\"atomspec\":\"#345.1/4SB\",\"label\":\"U4:SNRPB\",\"color\":\"#F7F0A6\",\"group\":\"U4/U6 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_50\",\"atomspec\":\"#345.1/4S1\",\"label\":\"U4:SNRPD1\",\"color\":\"#F7F0A6\",\"group\":\"U4/U6 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_51\",\"atomspec\":\"#345.1/4S2\",\"label\":\"U4:SNRPD2\",\"color\":\"#F7F0A6\",\"group\":\"U4/U6 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_52\",\"atomspec\":\"#345.1/4S3\",\"label\":\"U4:SNRPD3\",\"color\":\"#F7F0A6\",\"group\":\"U4/U6 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_53\",\"atomspec\":\"#345.1/4SE\",\"label\":\"U4:SNRPE\",\"color\":\"#F7F0A6\",\"group\":\"U4/U6 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_54\",\"atomspec\":\"#345.1/4SF\",\"label\":\"U4:SNRPF\",\"color\":\"#F7F0A6\",\"group\":\"U4/U6 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_55\",\"atomspec\":\"#345.1/4SG\",\"label\":\"U4:SNRPG\",\"color\":\"#F7F0A6\",\"group\":\"U4/U6 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_56\",\"atomspec\":\"#345.1/5SB\",\"label\":\"U5:SNRPB\",\"color\":\"#B0C4DE\",\"group\":\"U5 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_57\",\"atomspec\":\"#345.1/5S1\",\"label\":\"U5:SNRPD1\",\"color\":\"#B0C4DE\",\"group\":\"U5 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_58\",\"atomspec\":\"#345.1/5S2\",\"label\":\"U5:SNRPD2\",\"color\":\"#B0C4DE\",\"group\":\"U5 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_59\",\"atomspec\":\"#345.1/5S3\",\"label\":\"U5:SNRPD3\",\"color\":\"#B0C4DE\",\"group\":\"U5 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_60\",\"atomspec\":\"#345.1/5SE\",\"label\":\"U5:SNRPE\",\"color\":\"#B0C4DE\",\"group\":\"U5 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_61\",\"atomspec\":\"#345.1/5SF\",\"label\":\"U5:SNRPF\",\"color\":\"#B0C4DE\",\"group\":\"U5 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_62\",\"atomspec\":\"#345.1/5SG\",\"label\":\"U5:SNRPG\",\"color\":\"#B0C4DE\",\"group\":\"U5 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_protein_63\",\"atomspec\":\"#345.1/6C\",\"label\":\"USP39\",\"color\":\"#B37E6A\",\"group\":\"U4/U6 snRNP\",\"family\":\"Proteins\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_rna_0\",\"atomspec\":\"#345.1/M\",\"label\":\"Whole (pre-)mRNA\",\"color\":\"#303030\",\"group\":\"(pre-)mRNA\",\"family\":\"RNA\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_rna_1\",\"atomspec\":\"#345.1/1\",\"label\":\"Whole U1 snRNA\",\"color\":\"#D46BB8\",\"group\":\"U1 snRNA\",\"family\":\"RNA\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_rna_2\",\"atomspec\":\"#345.1/2\",\"label\":\"Whole U2 snRNA\",\"color\":\"#71C562\",\"group\":\"U2 snRNA\",\"family\":\"RNA\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_rna_3\",\"atomspec\":\"#345.1/4\",\"label\":\"Whole U4 snRNA\",\"color\":\"#F2D94E\",\"group\":\"U4 snRNA\",\"family\":\"RNA\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_rna_4\",\"atomspec\":\"#345.1/5\",\"label\":\"Whole U5 snRNA\",\"color\":\"#4F9FD3\",\"group\":\"U5 snRNA\",\"family\":\"RNA\",\"kind\":\"viewer_component\"},{\"name\":\"sv_6qx9_rna_5\",\"atomspec\":\"#345.1/6\",\"label\":\"Whole U6 snRNA\",\"color\":\"#EF4444\",\"group\":\"U6 snRNA\",\"family\":\"RNA\",\"kind\":\"viewer_component\"},{\"name\":\"pdb_6QX9_RNA_binding\",\"label\":\"RNA-binding\",\"category\":\"subcomplex\",\"section\":\"Named selections for systematic-chain subcomplexes.\",\"comment\":\"RNA-binding\",\"atomspec\":\"#345.1/RA\",\"family\":\"Named groups\",\"group\":\"other protein/RNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#9CA3AF\"},{\"name\":\"pdb_6QX9_RNA_substrate\",\"label\":\"RNA/substrate\",\"category\":\"subcomplex\",\"section\":\"Named selections for systematic-chain subcomplexes.\",\"comment\":\"RNA/substrate\",\"atomspec\":\"#345.1/M\",\"family\":\"Named groups\",\"group\":\"pre-mRNA features\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#303030\"},{\"name\":\"pdb_6QX9_U1_Sm_ring\",\"label\":\"U1 Sm ring\",\"category\":\"subcomplex\",\"section\":\"Named selections for systematic-chain subcomplexes.\",\"comment\":\"U1 Sm ring\",\"atomspec\":\"#345.1/1S1,1S2,1S3,1SB,1SE,1SF,1SG\",\"family\":\"Named groups\",\"group\":\"U1 snRNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#B66AAE\"},{\"name\":\"pdb_6QX9_U1_snRNP\",\"label\":\"U1 snRNP\",\"category\":\"subcomplex\",\"section\":\"Named selections for systematic-chain subcomplexes.\",\"comment\":\"U1 snRNP\",\"atomspec\":\"#345.1/1,1A,1B,1C\",\"family\":\"Named groups\",\"group\":\"U1 snRNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#B66AAE\"},{\"name\":\"pdb_6QX9_U2_Sm_ring\",\"label\":\"U2 Sm ring\",\"category\":\"subcomplex\",\"section\":\"Named selections for systematic-chain subcomplexes.\",\"comment\":\"U2 Sm ring\",\"atomspec\":\"#345.1/2S1,2S2,2S3,2SB,2SE,2SF,2SG\",\"family\":\"Named groups\",\"group\":\"U2/SF3B groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#BFE6BF\"},{\"name\":\"pdb_6QX9_U2_snRNP\",\"label\":\"U2 snRNP\",\"category\":\"subcomplex\",\"section\":\"Named selections for systematic-chain subcomplexes.\",\"comment\":\"U2 snRNP\",\"atomspec\":\"#345.1/2,2K,2L\",\"family\":\"Named groups\",\"group\":\"U2/SF3B groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#2F8B4D\"},{\"name\":\"pdb_6QX9_U2_SF3B\",\"label\":\"U2/SF3B\",\"category\":\"subcomplex\",\"section\":\"Named selections for systematic-chain subcomplexes.\",\"comment\":\"U2/SF3B\",\"atomspec\":\"#345.1/2A,2B,2C,2D,2E,2G,2H,2I,2J\",\"family\":\"Named groups\",\"group\":\"U2/SF3B groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#6DBE70\"},{\"name\":\"pdb_6QX9_U4_Sm_ring\",\"label\":\"U4 Sm ring\",\"category\":\"subcomplex\",\"section\":\"Named selections for systematic-chain subcomplexes.\",\"comment\":\"U4 Sm ring\",\"atomspec\":\"#345.1/4S1,4S2,4S3,4SB,4SE,4SF,4SG\",\"family\":\"Named groups\",\"group\":\"U4 snRNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#F5E85A\"},{\"name\":\"pdb_6QX9_U4_snRNP\",\"label\":\"U4 snRNP\",\"category\":\"subcomplex\",\"section\":\"Named selections for systematic-chain subcomplexes.\",\"comment\":\"U4 snRNP\",\"atomspec\":\"#345.1/4\",\"family\":\"Named groups\",\"group\":\"U4 snRNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#D8C800\"},{\"name\":\"pdb_6QX9_U4_U6_snRNP\",\"label\":\"U4/U6 snRNP\",\"category\":\"subcomplex\",\"section\":\"Named selections for systematic-chain subcomplexes.\",\"comment\":\"U4/U6 snRNP\",\"atomspec\":\"#345.1/4A,4BA,4BB,4C,4D,6A,6B,6C\",\"family\":\"Named groups\",\"group\":\"U4/U6 groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#C3BA7A\"},{\"name\":\"pdb_6QX9_U5_Sm_ring\",\"label\":\"U5 Sm ring\",\"category\":\"subcomplex\",\"section\":\"Named selections for systematic-chain subcomplexes.\",\"comment\":\"U5 Sm ring\",\"atomspec\":\"#345.1/5S1,5S2,5S3,5SB,5SE,5SF,5SG\",\"family\":\"Named groups\",\"group\":\"U5 snRNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#BFC3E8\"},{\"name\":\"pdb_6QX9_U5_snRNP\",\"label\":\"U5 snRNP\",\"category\":\"subcomplex\",\"section\":\"Named selections for systematic-chain subcomplexes.\",\"comment\":\"U5 snRNP\",\"atomspec\":\"#345.1/5,5A,5B,5C,5D,5E,5H,5I\",\"family\":\"Named groups\",\"group\":\"U5 snRNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#0000CD\"},{\"name\":\"pdb_6QX9_U6_LSm\",\"label\":\"U6 LSm\",\"category\":\"subcomplex\",\"section\":\"Named selections for systematic-chain subcomplexes.\",\"comment\":\"U6 LSm\",\"atomspec\":\"#345.1/6L2,6L3,6L4,6L5,6L6,6L7,6L8\",\"family\":\"Named groups\",\"group\":\"U6 snRNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#FECACA\"},{\"name\":\"pdb_6QX9_U6_snRNP\",\"label\":\"U6 snRNP\",\"category\":\"subcomplex\",\"section\":\"Named selections for systematic-chain subcomplexes.\",\"comment\":\"U6 snRNP\",\"atomspec\":\"#345.1/6\",\"family\":\"Named groups\",\"group\":\"U6 snRNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#DC143C\"},{\"name\":\"spliceosome_Disassembly_factors\",\"label\":\"Disassembly factors\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"Disassembly factors\",\"atomspec\":\"/D1,D2,D5,D6\",\"family\":\"Named groups\",\"group\":\"disassembly factors\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#FF69B4\"},{\"name\":\"spliceosome_EJC_mRNP\",\"label\":\"EJC/mRNP\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"EJC/mRNP\",\"atomspec\":\"/J1,J2,J3,J4,J5\",\"family\":\"Named groups\",\"group\":\"EJC/mRNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#EAA439\"},{\"name\":\"spliceosome_NTC_NTR_related\",\"label\":\"NTC/NTR related\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"NTC/NTR related\",\"atomspec\":\"/NA,NB,NC,NF,NI,NL,NM,NP,NQ,NR,NW,NY\",\"family\":\"Named groups\",\"group\":\"NTC/NTR groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#F4BF67\"},{\"name\":\"spliceosome_NTC_PRP19\",\"label\":\"NTC/PRP19\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"NTC/PRP19\",\"atomspec\":\"/N1A,N1B,N1C,N1D,N2,N3,N4,N5\",\"family\":\"Named groups\",\"group\":\"NTC/NTR groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#F4BF67\"},{\"name\":\"spliceosome_RNA_binding\",\"label\":\"RNA-binding\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"RNA-binding\",\"atomspec\":\"/RA,RC\",\"family\":\"Named groups\",\"group\":\"other protein/RNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#9CA3AF\"},{\"name\":\"spliceosome_RNA_substrate\",\"label\":\"RNA/substrate\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"RNA/substrate\",\"atomspec\":\"/I,IA,IB,IC,M,MA,MB,MC,MD\",\"family\":\"Named groups\",\"group\":\"pre-mRNA features\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#303030\"},{\"name\":\"spliceosome_SL_Sm_ring\",\"label\":\"SL Sm ring\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"SL Sm ring\",\"atomspec\":\"/LS1,LS2,LS3,LSB,LSE,LSF,LSG\",\"family\":\"Named groups\",\"group\":\"other protein/RNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#9CA3AF\"},{\"name\":\"spliceosome_SL_snRNP\",\"label\":\"SL snRNP\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"SL snRNP\",\"atomspec\":\"/SLO\",\"family\":\"Named groups\",\"group\":\"other protein/RNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#9CA3AF\"},{\"name\":\"spliceosome_SL_substrate\",\"label\":\"SL substrate\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"SL substrate\",\"atomspec\":\"/SLE,SLM\",\"family\":\"Named groups\",\"group\":\"other protein/RNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#9CA3AF\"},{\"name\":\"spliceosome_SR_proteins\",\"label\":\"SR proteins\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"SR proteins\",\"atomspec\":\"/RB\",\"family\":\"Named groups\",\"group\":\"other protein/RNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#9CA3AF\"},{\"name\":\"spliceosome_Second_step_factors\",\"label\":\"Second step factors\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"Second step factors\",\"atomspec\":\"/C1,C2,C3,CA\",\"family\":\"Named groups\",\"group\":\"other protein/RNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#9CA3AF\"},{\"name\":\"spliceosome_Sm_ring\",\"label\":\"Sm ring\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"Sm ring\",\"atomspec\":\"/SA,SAA,SAB,SAC,SB,SBA,SBB,SC,SCA,SCB,SD,SDA,SDB,SE,SEA,SEB,SEC,SF,SFA,SFB,SFC,SG,SGA,SGB\",\"family\":\"Named groups\",\"group\":\"other protein/RNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#9CA3AF\"},{\"name\":\"spliceosome_U1_Sm_ring\",\"label\":\"U1 Sm ring\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"U1 Sm ring\",\"atomspec\":\"/1S1,1S1A,1S1B,1S1C,1S1D,1S2,1S2A,1S2B,1S2C,1S2D,1S3,1S3A,1S3B,1S3C,1S3D,1SB,1SBA,1SBB,1SBC,1SBD,1SE,1SEA,1SEB,1SEC,1SED,1SF,1SFA,1SFB,1SFC,1SFD,1SG,1SGA,1SGB,1SGC,1SGD\",\"family\":\"Named groups\",\"group\":\"U1 snRNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#B66AAE\"},{\"name\":\"spliceosome_U1_snRNP\",\"label\":\"U1 snRNP\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"U1 snRNP\",\"atomspec\":\"/1,1A,1AA,1AB,1AC,1AD,1B,1BA,1BB,1C,1CA,1CB,1CC,1CD,1D,1E,1G,1H,1I,1J,1K,1R1,1R2,1R3,1R4\",\"family\":\"Named groups\",\"group\":\"U1 snRNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#B66AAE\"},{\"name\":\"spliceosome_U11_U12_snRNP\",\"label\":\"U11/U12 snRNP\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"U11/U12 snRNP\",\"atomspec\":\"/11,12\",\"family\":\"Named groups\",\"group\":\"U1 snRNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#B66AAE\"},{\"name\":\"spliceosome_U2_Sm_ring\",\"label\":\"U2 Sm ring\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"U2 Sm ring\",\"atomspec\":\"/2S1,2S2,2S3,2SB,2SE,2SF,2SG\",\"family\":\"Named groups\",\"group\":\"U2/SF3B groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#BFE6BF\"},{\"name\":\"spliceosome_U2_snRNP\",\"label\":\"U2 snRNP\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"U2 snRNP\",\"atomspec\":\"/2,2K,2KA,2KB,2L,2M,2N,2O,2P,2Q,2R\",\"family\":\"Named groups\",\"group\":\"U2/SF3B groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#2F8B4D\"},{\"name\":\"spliceosome_U2_SF3B\",\"label\":\"U2/SF3B\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"U2/SF3B\",\"atomspec\":\"/2A,2B,2C,2D,2E,2F,2FA,2FB,2G,2H,2I,2IA,2IB,2J,2JA,2JB\",\"family\":\"Named groups\",\"group\":\"U2/SF3B groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#6DBE70\"},{\"name\":\"spliceosome_U4_Sm_ring\",\"label\":\"U4 Sm ring\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"U4 Sm ring\",\"atomspec\":\"/4S1,4S2,4S3,4SB,4SE,4SF,4SG\",\"family\":\"Named groups\",\"group\":\"U4 snRNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#F5E85A\"},{\"name\":\"spliceosome_U4_snRNP\",\"label\":\"U4 snRNP\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"U4 snRNP\",\"atomspec\":\"/4\",\"family\":\"Named groups\",\"group\":\"U4 snRNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#D8C800\"},{\"name\":\"spliceosome_U4_U6_snRNP\",\"label\":\"U4/U6 snRNP\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"U4/U6 snRNP\",\"atomspec\":\"/4A,4B,4BA,4BB,4C,4D,6A,6B,6C\",\"family\":\"Named groups\",\"group\":\"U4/U6 groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#C3BA7A\"},{\"name\":\"spliceosome_U4atac_U6atac_snRNP\",\"label\":\"U4atac/U6atac snRNP\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"U4atac/U6atac snRNP\",\"atomspec\":\"/4AT,6AT\",\"family\":\"Named groups\",\"group\":\"U4/U6 groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#D8C800\"},{\"name\":\"spliceosome_U5_Sm_ring\",\"label\":\"U5 Sm ring\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"U5 Sm ring\",\"atomspec\":\"/5S1,5S2,5S3,5SB,5SE,5SF,5SG\",\"family\":\"Named groups\",\"group\":\"U5 snRNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#BFC3E8\"},{\"name\":\"spliceosome_U5_snRNP\",\"label\":\"U5 snRNP\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"U5 snRNP\",\"atomspec\":\"/5,5A,5B,5C,5D,5E,5F,5G,5H,5I\",\"family\":\"Named groups\",\"group\":\"U5 snRNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#0000CD\"},{\"name\":\"spliceosome_U6_LSm\",\"label\":\"U6 LSm\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"U6 LSm\",\"atomspec\":\"/6L2,6L3,6L4,6L5,6L6,6L7,6L8\",\"family\":\"Named groups\",\"group\":\"U6 snRNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#FECACA\"},{\"name\":\"spliceosome_U6_snRNP\",\"label\":\"U6 snRNP\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"U6 snRNP\",\"atomspec\":\"/6,6R1,6R2\",\"family\":\"Named groups\",\"group\":\"U6 snRNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#DC143C\"},{\"name\":\"spliceosome_other\",\"label\":\"other\",\"category\":\"universal subcomplex\",\"section\":\"Model-independent named selections for all renamed systematic-chain models.\",\"comment\":\"other\",\"atomspec\":\"/X0,X1,X2,X3,X4,X5,X6,X7,X8,X9A,X9B,XA,XA0,XA1,XA2,XA3,XA4,XA5,XA6,XA7,XA8,XA9,XAA,XAB,XAC,XAD,XAE,XAF,XAG,XAH,XAI,XAJ,XAK,XAL,XALA,XALB,XAM,XAN,XAO,XAP,XAQ,XAR,XAS,XAT,XAU,XAV,XAW,XAX,XAY,XAZ,XB,XB0,XB1,XB2,XB3,XB4,XB5,XB6,XB7,XB8,XB9,XBA,XBB,XBC,XBD,XBDA,XBDB,XBE,XBF,XBG,XBH,XBI,XBJ,XBK,XBL,XBM,XBN,XBO,XBP,XBQ,XBR,XBS,XBT,XBU,XBV,XBW,XBX,XBYA,XBYB,XBZ,XCA,XCB,XCC,XCD,XCE,XCF,XCG,XCH,XCI,XCJ,XCK,XCL,XCM,XCN,XCO,XD,XEA,XEB,XF,XG,XH,XI,XJ,XK,XL,XM,XN,XO,XP,XQ,XR,XS,XT,XU,XV,XW,XX,XY,XZ\",\"family\":\"Named groups\",\"group\":\"other protein/RNP groups\",\"group_key\":\"\",\"kind\":\"subcomplex\",\"feature\":\"\",\"color\":\"#9CA3AF\"},{\"name\":\"pre_B_6QX9_5exon\",\"label\":\"5' exon\",\"category\":\"substrate RNA feature\",\"section\":\"Named selections for resolved substrate RNA features.\",\"comment\":\"5' exon: residues -1-0, five-ss-inference, medium confidence, validation not_applicable\",\"atomspec\":\"#345.1/M:-1-0\",\"family\":\"RNA\",\"group\":\"(pre-)mRNA\",\"group_key\":\"pre_mRNA_features\",\"kind\":\"rna_feature\",\"feature\":\"exon_5\",\"color\":\"#FF9D00\",\"label_model_id\":\"345.2.1.1\",\"label_category_model_id\":\"345.2.1\",\"label_group_model_id\":\"345.2\",\"label_default_visible\":\"true\"},{\"name\":\"pre_B_6QX9_5SS\",\"label\":\"5' splice site\",\"category\":\"substrate RNA feature\",\"section\":\"Named selections for resolved substrate RNA features.\",\"comment\":\"5' splice site: residues 1-6, network-scored-motif, high confidence, validation validated\",\"atomspec\":\"#345.1/M:1-6\",\"family\":\"RNA\",\"group\":\"(pre-)mRNA\",\"group_key\":\"pre_mRNA_features\",\"kind\":\"rna_feature\",\"feature\":\"five_prime_splice_site\",\"color\":\"#303030\",\"label_model_id\":\"345.2.1.2\",\"label_category_model_id\":\"345.2.1\",\"label_group_model_id\":\"345.2\",\"label_default_visible\":\"true\"},{\"name\":\"pre_B_6QX9_intron\",\"label\":\"intron from 5' splice site\",\"category\":\"substrate RNA feature\",\"section\":\"Named selections for resolved substrate RNA features.\",\"comment\":\"intron from 5' splice site: residues 1-8;88-102, five-ss-inference, medium confidence, validation not_applicable\",\"atomspec\":\"#345.1/M:1-8,88-102\",\"family\":\"RNA\",\"group\":\"(pre-)mRNA\",\"group_key\":\"pre_mRNA_features\",\"kind\":\"rna_feature\",\"feature\":\"intron\",\"color\":\"#303030\",\"label_model_id\":\"345.2.1.3\",\"label_category_model_id\":\"345.2.1\",\"label_group_model_id\":\"345.2\",\"label_default_visible\":\"true\"},{\"name\":\"pre_B_6QX9_branch_region\",\"label\":\"branch point region\",\"category\":\"substrate RNA feature\",\"section\":\"Named selections for resolved substrate RNA features.\",\"comment\":\"branch point region: residues 95-102, network-scored-motif, high confidence, validation validated\",\"atomspec\":\"#345.1/M:95-102\",\"family\":\"RNA\",\"group\":\"(pre-)mRNA\",\"group_key\":\"pre_mRNA_features\",\"kind\":\"rna_feature\",\"feature\":\"branch_point_region\",\"color\":\"#303030\",\"label_model_id\":\"345.2.1.4\",\"label_category_model_id\":\"345.2.1\",\"label_group_model_id\":\"345.2\",\"label_default_visible\":\"true\"},{\"name\":\"pre_B_6QX9_branch_A\",\"label\":\"branch point adenosine\",\"category\":\"substrate RNA feature\",\"section\":\"Named selections for resolved substrate RNA features.\",\"comment\":\"branch point adenosine: residues 100, network-scored-motif, high confidence, validation validated\",\"atomspec\":\"#345.1/M:100\",\"family\":\"RNA\",\"group\":\"(pre-)mRNA\",\"group_key\":\"pre_mRNA_features\",\"kind\":\"rna_feature\",\"feature\":\"branch_point_adenosine\",\"color\":\"#303030\",\"label_model_id\":\"345.2.1.5\",\"label_category_model_id\":\"345.2.1\",\"label_group_model_id\":\"345.2\",\"label_default_visible\":\"true\"},{\"name\":\"pre_B_6QX9_U1_5_5SS_recognition\",\"label\":\"U1 snRNA 5' splice-site recognition region\",\"category\":\"snRNA feature\",\"section\":\"Named selections for resolved snRNA functional regions.\",\"comment\":\"U1 snRNA 5' splice-site recognition region: residues 1-10, review-region, medium confidence\",\"atomspec\":\"#345.1/1:1-10\",\"family\":\"RNA\",\"group\":\"U1 snRNA\",\"group_key\":\"snRNA_pre_mRNA_regions\",\"kind\":\"rna_feature\",\"feature\":\"U1_5prime_5SS_recognition\",\"color\":\"#B66AAE\",\"label_model_id\":\"345.2.2.1\",\"label_category_model_id\":\"345.2.2\",\"label_group_model_id\":\"345.2\",\"label_default_visible\":\"true\"},{\"name\":\"pre_B_6QX9_U1_SL1\",\"label\":\"U1 snRNA stem-loop 1\",\"category\":\"snRNA feature\",\"section\":\"Named selections for resolved snRNA functional regions.\",\"comment\":\"U1 snRNA stem-loop 1: residues 11-45, review-region, low confidence\",\"atomspec\":\"#345.1/1:11-45\",\"family\":\"RNA\",\"group\":\"U1 snRNA\",\"group_key\":\"internal_stem_loops\",\"kind\":\"rna_feature\",\"feature\":\"U1_SL1\",\"color\":\"#BF72B7\",\"label_model_id\":\"345.2.3.1\",\"label_category_model_id\":\"345.2.3\",\"label_group_model_id\":\"345.2\",\"label_default_visible\":\"\"},{\"name\":\"pre_B_6QX9_U1_SL2\",\"label\":\"U1 snRNA stem-loop 2\",\"category\":\"snRNA feature\",\"section\":\"Named selections for resolved snRNA functional regions.\",\"comment\":\"U1 snRNA stem-loop 2: residues 46-95, review-region, low confidence\",\"atomspec\":\"#345.1/1:46-95\",\"family\":\"RNA\",\"group\":\"U1 snRNA\",\"group_key\":\"internal_stem_loops\",\"kind\":\"rna_feature\",\"feature\":\"U1_SL2\",\"color\":\"#AD62A6\",\"label_model_id\":\"345.2.3.2\",\"label_category_model_id\":\"345.2.3\",\"label_group_model_id\":\"345.2\",\"label_default_visible\":\"\"},{\"name\":\"pre_B_6QX9_U2_branchpoint_pairing_region\",\"label\":\"U2 snRNA branchpoint pairing region\",\"category\":\"snRNA feature\",\"section\":\"Named selections for resolved snRNA functional regions.\",\"comment\":\"U2 snRNA branchpoint pairing region: residues 32-41, sequence-motif-neighborhood, medium confidence\",\"atomspec\":\"#345.1/2:32-41\",\"family\":\"RNA\",\"group\":\"U2 snRNA\",\"group_key\":\"snRNA_pre_mRNA_regions\",\"kind\":\"rna_feature\",\"feature\":\"U2_branchpoint_pairing_region\",\"color\":\"#0B6E2D\",\"label_model_id\":\"345.2.2.2\",\"label_category_model_id\":\"345.2.2\",\"label_group_model_id\":\"345.2\",\"label_default_visible\":\"true\"},{\"name\":\"pre_B_6QX9_U2_stem_IIa\",\"label\":\"U2 snRNA stem IIa\",\"category\":\"snRNA feature\",\"section\":\"Named selections for resolved snRNA functional regions.\",\"comment\":\"U2 snRNA stem IIa: residues 46-65, review-region, low confidence\",\"atomspec\":\"#345.1/2:46-65\",\"family\":\"RNA\",\"group\":\"U2 snRNA\",\"group_key\":\"internal_stem_loops\",\"kind\":\"rna_feature\",\"feature\":\"U2_stem_IIa\",\"color\":\"#167A38\",\"label_model_id\":\"345.2.3.3\",\"label_category_model_id\":\"345.2.3\",\"label_group_model_id\":\"345.2\",\"label_default_visible\":\"\"},{\"name\":\"pre_B_6QX9_U2_Sm_site\",\"label\":\"U2 snRNA Sm site\",\"category\":\"snRNA feature\",\"section\":\"Named selections for resolved snRNA functional regions.\",\"comment\":\"U2 snRNA Sm site: residues 99-105, sequence-motif, medium confidence\",\"atomspec\":\"#345.1/2:99-105\",\"family\":\"RNA\",\"group\":\"U2 snRNA\",\"group_key\":\"other_snRNA_regions\",\"kind\":\"rna_feature\",\"feature\":\"U2_Sm_site\",\"color\":\"#2F8B4D\"},{\"name\":\"pre_B_6QX9_U4_U6_stem_II_partner\",\"label\":\"U4 snRNA U4/U6 stem II partner\",\"category\":\"snRNA feature\",\"section\":\"Named selections for resolved snRNA functional regions.\",\"comment\":\"U4 snRNA U4/U6 stem II partner: residues 1-18, reference-alignment, high confidence\",\"atomspec\":\"#345.1/4:1-18\",\"family\":\"RNA\",\"group\":\"U4 snRNA\",\"group_key\":\"snRNA_snRNA_regions\",\"kind\":\"rna_feature\",\"feature\":\"U4_U6_stem_II_partner\",\"color\":\"#E0CF1A\",\"label_model_id\":\"345.2.4.1\",\"label_category_model_id\":\"345.2.4\",\"label_group_model_id\":\"345.2\",\"label_default_visible\":\"\"},{\"name\":\"pre_B_6QX9_U4_U6_stem_I_partner\",\"label\":\"U4 snRNA U4/U6 stem I partner\",\"category\":\"snRNA feature\",\"section\":\"Named selections for resolved snRNA functional regions.\",\"comment\":\"U4 snRNA U4/U6 stem I partner: residues 56-64, reference-alignment, high confidence\",\"atomspec\":\"#345.1/4:56-64\",\"family\":\"RNA\",\"group\":\"U4 snRNA\",\"group_key\":\"snRNA_snRNA_regions\",\"kind\":\"rna_feature\",\"feature\":\"U4_U6_stem_I_partner\",\"color\":\"#D8C800\",\"label_model_id\":\"345.2.4.2\",\"label_category_model_id\":\"345.2.4\",\"label_group_model_id\":\"345.2\",\"label_default_visible\":\"\"},{\"name\":\"pre_B_6QX9_U4_Brr2_loading_region\",\"label\":\"U4 snRNA Brr2 loading region\",\"category\":\"snRNA feature\",\"section\":\"Named selections for resolved snRNA functional regions.\",\"comment\":\"U4 snRNA Brr2 loading region: residues 60-70;73-80;85-95, reference-alignment, medium confidence\",\"atomspec\":\"#345.1/4:60-70,73-80,85-95\",\"family\":\"RNA\",\"group\":\"U4 snRNA\",\"group_key\":\"other_snRNA_regions\",\"kind\":\"rna_feature\",\"feature\":\"U4_Brr2_loading_region\",\"color\":\"#F0DF2E\",\"label_model_id\":\"345.2.5.1\",\"label_category_model_id\":\"345.2.5\",\"label_group_model_id\":\"345.2\",\"label_default_visible\":\"\"},{\"name\":\"pre_B_6QX9_U4_Sm_site\",\"label\":\"U4 snRNA Sm site\",\"category\":\"snRNA feature\",\"section\":\"Named selections for resolved snRNA functional regions.\",\"comment\":\"U4 snRNA Sm site: residues 118-124, sequence-motif, medium confidence\",\"atomspec\":\"#345.1/4:118-124\",\"family\":\"RNA\",\"group\":\"U4 snRNA\",\"group_key\":\"other_snRNA_regions\",\"kind\":\"rna_feature\",\"feature\":\"U4_Sm_site\",\"color\":\"#F5E85A\"},{\"name\":\"pre_B_6QX9_U5_loop_I\",\"label\":\"U5 snRNA loop I\",\"category\":\"snRNA feature\",\"section\":\"Named selections for resolved snRNA functional regions.\",\"comment\":\"U5 snRNA loop I: residues 38, sequence-motif, medium confidence\",\"atomspec\":\"#345.1/5:38\",\"family\":\"RNA\",\"group\":\"U5 snRNA\",\"group_key\":\"snRNA_pre_mRNA_regions\",\"kind\":\"rna_feature\",\"feature\":\"U5_loop_I\",\"color\":\"#1B3CD0\",\"label_model_id\":\"345.2.2.3\",\"label_category_model_id\":\"345.2.2\",\"label_group_model_id\":\"345.2\",\"label_default_visible\":\"true\"},{\"name\":\"pre_B_6QX9_U6_U2_helix_I_partner\",\"label\":\"U6 snRNA U2/U6 helix I partner\",\"category\":\"snRNA feature\",\"section\":\"Named selections for resolved snRNA functional regions.\",\"comment\":\"U6 snRNA U2/U6 helix I partner: residues 35-36;47-60, motif-neighborhood, medium confidence\",\"atomspec\":\"#345.1/6:35-36,47-60\",\"family\":\"RNA\",\"group\":\"U6 snRNA\",\"group_key\":\"snRNA_snRNA_regions\",\"kind\":\"rna_feature\",\"feature\":\"U6_U2_helix_I_partner\",\"color\":\"#D0183C\",\"label_model_id\":\"345.2.4.3\",\"label_category_model_id\":\"345.2.4\",\"label_group_model_id\":\"345.2\",\"label_default_visible\":\"\"},{\"name\":\"pre_B_6QX9_U6_5SS_upstream_contact\",\"label\":\"U6 snRNA 5' splice-site upstream contact\",\"category\":\"snRNA feature\",\"section\":\"Named selections for resolved snRNA functional regions.\",\"comment\":\"U6 snRNA 5' splice-site upstream contact: residues 47-49, motif-neighborhood, medium confidence\",\"atomspec\":\"#345.1/6:47-49\",\"family\":\"RNA\",\"group\":\"U6 snRNA\",\"group_key\":\"other_snRNA_regions\",\"kind\":\"rna_feature\",\"feature\":\"U6_5SS_upstream_contact\",\"color\":\"#E01842\",\"label_model_id\":\"345.2.2.4\",\"label_category_model_id\":\"345.2.2\",\"label_group_model_id\":\"345.2\",\"label_default_visible\":\"true\"},{\"name\":\"pre_B_6QX9_U6_ACAGAGA_box\",\"label\":\"U6 snRNA ACAGAGA box\",\"category\":\"snRNA feature\",\"section\":\"Named selections for resolved snRNA functional regions.\",\"comment\":\"U6 snRNA ACAGAGA box: residues 47, sequence-motif, high confidence\",\"atomspec\":\"#345.1/6:47\",\"family\":\"RNA\",\"group\":\"U6 snRNA\",\"group_key\":\"other_snRNA_regions\",\"kind\":\"rna_feature\",\"feature\":\"U6_ACAGAGA_box\",\"color\":\"#DC143C\",\"label_model_id\":\"345.2.5.2\",\"label_category_model_id\":\"345.2.5\",\"label_group_model_id\":\"345.2\",\"label_default_visible\":\"\"},{\"name\":\"pre_B_6QX9_U6_U4_stem_I_partner\",\"label\":\"U6 snRNA U4/U6 stem I partner\",\"category\":\"snRNA feature\",\"section\":\"Named selections for resolved snRNA functional regions.\",\"comment\":\"U6 snRNA U4/U6 stem I partner: residues 52-61, reference-alignment, high confidence\",\"atomspec\":\"#345.1/6:52-61\",\"family\":\"RNA\",\"group\":\"U6 snRNA\",\"group_key\":\"other_snRNA_regions\",\"kind\":\"rna_feature\",\"feature\":\"U6_U4_stem_I_partner\",\"color\":\"#D9183E\",\"label_model_id\":\"345.2.5.3\",\"label_category_model_id\":\"345.2.5\",\"label_group_model_id\":\"345.2\",\"label_default_visible\":\"\"},{\"name\":\"pre_B_6QX9_U6_AGC_catalytic_triad\",\"label\":\"U6 snRNA AGC catalytic triad\",\"category\":\"snRNA feature\",\"section\":\"Named selections for resolved snRNA functional regions.\",\"comment\":\"U6 snRNA AGC catalytic triad: residues 53-55, reference-alignment, high confidence\",\"atomspec\":\"#345.1/6:53-55\",\"family\":\"RNA\",\"group\":\"U6 snRNA\",\"group_key\":\"catalytic_core_regions\",\"kind\":\"rna_feature\",\"feature\":\"U6_AGC_catalytic_triad\",\"color\":\"#C91236\",\"label_model_id\":\"345.2.6.1\",\"label_category_model_id\":\"345.2.6\",\"label_group_model_id\":\"345.2\",\"label_default_visible\":\"\"},{\"name\":\"pre_B_6QX9_U6_ISL\",\"label\":\"U6 snRNA internal stem-loop core\",\"category\":\"snRNA feature\",\"section\":\"Named selections for resolved snRNA functional regions.\",\"comment\":\"U6 snRNA internal stem-loop core: residues 56-77, reference-alignment, medium confidence\",\"atomspec\":\"#345.1/6:56-77\",\"family\":\"RNA\",\"group\":\"U6 snRNA\",\"group_key\":\"internal_stem_loops\",\"kind\":\"rna_feature\",\"feature\":\"U6_ISL\",\"color\":\"#D61A3D\",\"label_model_id\":\"345.2.3.4\",\"label_category_model_id\":\"345.2.3\",\"label_group_model_id\":\"345.2\",\"label_default_visible\":\"\"},{\"name\":\"pre_B_6QX9_U6_U4_stem_II_partner\",\"label\":\"U6 snRNA U4/U6 stem II partner\",\"category\":\"snRNA feature\",\"section\":\"Named selections for resolved snRNA functional regions.\",\"comment\":\"U6 snRNA U4/U6 stem II partner: residues 63-74, reference-alignment, high confidence\",\"atomspec\":\"#345.1/6:63-74\",\"family\":\"RNA\",\"group\":\"U6 snRNA\",\"group_key\":\"other_snRNA_regions\",\"kind\":\"rna_feature\",\"feature\":\"U6_U4_stem_II_partner\",\"color\":\"#E01842\",\"label_model_id\":\"345.2.5.4\",\"label_category_model_id\":\"345.2.5\",\"label_group_model_id\":\"345.2\",\"label_default_visible\":\"\"},{\"name\":\"pre_B_6QX9_U6_LSm_site\",\"label\":\"U6 snRNA LSm site\",\"category\":\"snRNA feature\",\"section\":\"Named selections for resolved snRNA functional regions.\",\"comment\":\"U6 snRNA LSm site: residues 102-106, terminal-region, low confidence\",\"atomspec\":\"#345.1/6:102-106\",\"family\":\"RNA\",\"group\":\"U6 snRNA\",\"group_key\":\"other_snRNA_regions\",\"kind\":\"rna_feature\",\"feature\":\"U6_LSm_site\",\"color\":\"#E33A55\"}],\"alignments\":[{\"label\":\"pre-mRNA · AdML major late II 253-nt pre-mRNA\",\"url\":\"https://plaschka-lab.github.io/SpliceVis/rna_references/6qx9_vs_adml_253.modelled.html?viewer=chimerax&chain_ids=systematic\"},{\"label\":\"U1 snRNA\",\"url\":\"https://plaschka-lab.github.io/SpliceVis/rna_references/6qx9_vs_HUMAN_U1.modelled.html?viewer=chimerax&chain_ids=systematic\"},{\"label\":\"U2 snRNA\",\"url\":\"https://plaschka-lab.github.io/SpliceVis/rna_references/6qx9_vs_HUMAN_U2.modelled.html?viewer=chimerax&chain_ids=systematic\"},{\"label\":\"U4 snRNA\",\"url\":\"https://plaschka-lab.github.io/SpliceVis/rna_references/6qx9_vs_HUMAN_U4.modelled.html?viewer=chimerax&chain_ids=systematic\"},{\"label\":\"U5 snRNA\",\"url\":\"https://plaschka-lab.github.io/SpliceVis/rna_references/6qx9_vs_HUMAN_U5.modelled.html?viewer=chimerax&chain_ids=systematic\"},{\"label\":\"U6 snRNA\",\"url\":\"https://plaschka-lab.github.io/SpliceVis/rna_references/6qx9_vs_HUMAN_U6.modelled.html?viewer=chimerax&chain_ids=systematic\"}],\"rna_2d\":{\"viewer\":\"human-series\",\"chains\":{\"I\":\"M\"}}}"
_EMBEDDED_SPEC = json.loads(_EMBEDDED_SPEC_JSON)

import os as _os
import tempfile as _tempfile
_fd, _spec_path = _tempfile.mkstemp(prefix='spliceosome_named_selections_', suffix='.json')
try:
    with _os.fdopen(_fd, 'w', encoding='utf-8') as _handle:
        json.dump(_EMBEDDED_SPEC, _handle)
    open_selection_browser(session, _spec_path)
finally:
    try:
        _os.remove(_spec_path)
    except OSError:
        pass
