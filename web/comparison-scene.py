# SpliceVis comparison scene. Open this .py file in UCSF ChimeraX (File > Open).
# Loads deposited coordinates, checks their version, and restores the exact fits.
# No matchmaker is run. Overlay is the default; optional tiles keep a separate fit.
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
    colors[:, 3] = np.rint(255 * alpha).astype(np.uint8)
    residues.ribbon_colors = colors
    residues.ring_colors = colors
    residues.ribbon_displays = alpha > 0
    model.atoms.displays = False
    # Native selection outline is different from Mol* but marks the same residues.
    for i, residue in enumerate(residues):
        residue.atoms.colors = colors[i]
        residue.atoms.selected = bool(chosen[i])


def _scene_controls(session, overlay_name, tiled_name):
    if not session.ui.is_gui:
        return
    from chimerax.core.tools import ToolInstance
    from chimerax.ui import MainToolWindow
    from Qt.QtWidgets import QHBoxLayout, QPushButton

    class SceneControls(ToolInstance):
        SESSION_SAVE = False

        def __init__(self):
            super().__init__(session, 'SpliceVis comparison')
            self.tool_window = MainToolWindow(self)
            layout = QHBoxLayout(self.tool_window.ui_area)
            for label, command, tip in [
                ('Overlay', overlay_name, 'Restore the exported alignment and reference camera'),
                ('Tiled', tiled_name, 'Separate models; left-drag rotates each model around its own centre'),
            ]:
                button = QPushButton(label)
                button.setToolTip(tip)
                button.clicked.connect(lambda checked=False, cmd=command: run(session, cmd))
                layout.addWidget(button)
            self.tool_window.manage(placement='side')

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
        run(session, 'cartoon %s; cartoon style %s width 2 thickness 1 arrows true arrowScale 1.5; cartoon style %s & nucleic xsection round width 4 thickness 4' % (spec, spec, spec), log=False)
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
        # Tiling uses each panel's orientation, but never changes stored alignment.
        reference_camera = _camera_place(reference['camera'])
        for model, entry in zip(opened, scene['entries']):
            model.position = reference_camera * _camera_place(entry['camera']).inverse() * _place(entry['transform'])
        from chimerax.std_commands.tile import tile
        session.main_view.camera = OrthographicCamera(field_width=reference['camera']['fieldWidth'])
        session.main_view.camera.position = reference_camera
        tile(session, models=opened, columns=scene.get('columns', 2), spacing_factor=2.4,
             view_all=False, independent_rotation=False)
        run(session, 'view %s clip false' % spec, log=False)
        tiled_name = prefix + '_tiled'
        _save_view(session, tiled_name, opened)
        tile_command = '; '.join('show %s models' % m.atomspec for m in opened) + '; camera ortho; view ' + tiled_name
        if session.ui.is_gui:
            tile_command += '; mouse left "rotate independent"'
        create_alias(tiled_name, tile_command, user=True, logger=session.logger)
        run(session, overlay_name, log=False)
        _scene_controls(session, overlay_name, tiled_name)
        from html import escape
        buttons = ' · '.join('<a href="cxcmd:%s">%s</a>' % (name, escape(label)) for label, name in [('Aligned overlay', overlay_name), ('Tiled', tiled_name)] + links)
        session.logger.info('<b>SpliceVis scene restored</b><br>' + buttons + '<br>Use Overlay / Tiled to switch layouts. Tiled mode uses independent rotation and a common display scale; the original alignment is restored by Overlay. Individual views retain each browser panel’s orientation and horizontal framing. Save a ChimeraX session (.cxs) to retain the named views and command aliases (the temporary button panel is not saved). Separate browser windows, shading and clipping are not reproduced.', is_html=True)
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
