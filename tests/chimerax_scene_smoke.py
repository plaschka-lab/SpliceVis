"""Run inside graphical ChimeraX with SPLICEVIS_TEST_SCENE pointing at an export.

ChimeraX --exit tools/tests/chimerax_scene_smoke.py
Reports to SPLICEVIS_TEST_REPORT; optional SPLICEVIS_TEST_IMAGE renders a PNG.
This integration test requires downloaded coordinates (or network access).
"""
import os
import json
import traceback
from pathlib import Path
import numpy as np
from chimerax.core.commands import run
from chimerax.core.models import Model

report = Path(os.environ['SPLICEVIS_TEST_REPORT'])
try:
    path = Path(os.environ['SPLICEVIS_TEST_SCENE'])
    unrelated = Model('Unrelated existing model', session)
    session.models.add([unrelated])
    namespace = {'session': session, '__file__': str(path), '__name__': '__main__'}
    exec(compile(path.read_text(), str(path), 'exec'), namespace)
    scene = namespace['SCENE']
    models = namespace['RESTORED_MODELS']
    prefix = 'sv' + models[0].id_string.replace('.', '_')
    aligned = [namespace['_place'](e['transform']).matrix for e in scene['entries']]
    for model, matrix in zip(models, aligned):
        np.testing.assert_allclose(model.position.matrix, matrix, atol=1e-8)
    from chimerax.geometry import translation
    unrelated.position = translation((50, 60, 70))
    def check_bases(model):
        from chimerax.atomic import Residue, Atom
        for residue in model.residues:
            if residue.polymer_type != Residue.PT_NUCLEIC:
                continue
            visible = residue.ribbon_color[3] > 0
            assert residue.ring_display == visible
            assert (residue.atoms.displays == visible).all()
            assert (residue.atoms.draw_modes == Atom.STICK_STYLE).all()
            assert (residue.atoms.colors[:, 3] == residue.ribbon_color[3]).all()
    styles = []
    for model, entry in zip(models, scene['entries']):
        chosen = np.asarray([any(namespace['_matches'](r, q) for q in entry['selection']['queries']) for r in model.residues])
        assert chosen.any(), 'Test scene must include an applied selection'
        selected = np.asarray([r.atoms.selected.all() for r in model.residues])
        np.testing.assert_array_equal(chosen, selected)
        alpha = model.residues.ribbon_colors[:, 3]
        if entry.get('opacityOperations'):
            expected = np.full(len(model.residues), entry['baseOpacity'], dtype=float)
            for operation in entry['opacityOperations']:
                mask = np.asarray([any(namespace['_matches'](r,q) for q in operation['queries']) for r in model.residues])
                if operation['action']=='hide': expected[mask]=0
                else:
                    expected[:]=.15 if operation['action']=='highlight' else 0
                    expected[mask]=1
            np.testing.assert_array_equal(alpha, np.rint(expected*255).astype(np.uint8))
        if entry['selection']['options'].get('highlight'):
            assert (alpha[chosen] == 255).all() and (alpha[~chosen] == 38).all()
        if entry['selection']['options'].get('only'):
            assert not model.residues.ribbon_displays[~chosen].any()
        check_bases(model)
        styles.append((model.residues.ribbon_colors.copy(), model.residues.ribbon_displays.copy()))
    # Zoom in before toggling: visibility must not reset the view or shift models.
    run(session, 'zoom 2')
    camera_before = session.main_view.camera.position.matrix.copy()
    field_before = getattr(session.main_view.camera, 'field_width', None)
    pivot_before = session.main_view.center_of_rotation.copy()
    # Cartoon presets must not reset exported visibility, highlights or camera.
    for preset in ('thick', 'thin'):
        control = next(t for t in session.tools.list() if hasattr(t, 'cartoon_preset'))
        control.cartoon_preset.setCurrentIndex(1 if preset == 'thick' else 0)
        for model, (colors, shown) in zip(models, styles):
            np.testing.assert_allclose(model.ribbon_xs_mgr.scale_helix, (2, 1.5) if preset == 'thick' else (1, .5))
            np.testing.assert_allclose(model.ribbon_xs_mgr.scale_nucleic, (2, 2) if preset == 'thick' else (1, 1))
            np.testing.assert_array_equal(model.residues.ribbon_colors, colors)
            np.testing.assert_array_equal(model.residues.ribbon_displays, shown)
            check_bases(model)
        np.testing.assert_allclose(session.main_view.camera.position.matrix, camera_before, atol=1e-8)
        assert getattr(session.main_view.camera, 'field_width', None) == field_before
    for _ in range(2):
        for expected in models:
            namespace['_show_scene_models'](models, toggle=True)
            assert expected.display and sum(m.display for m in models) == 1
            np.testing.assert_allclose(session.main_view.camera.position.matrix, camera_before, atol=1e-8)
            assert getattr(session.main_view.camera, 'field_width', None) == field_before
            np.testing.assert_allclose(session.main_view.center_of_rotation, pivot_before, atol=1e-8)
            for model, matrix, (colors, shown) in zip(models, aligned, styles):
                np.testing.assert_allclose(model.position.matrix, matrix, atol=1e-8)
                np.testing.assert_array_equal(model.residues.ribbon_colors, colors)
                np.testing.assert_array_equal(model.residues.ribbon_displays, shown)
    namespace['_show_scene_models'](models)
    assert all(m.display for m in models)
    np.testing.assert_allclose(session.main_view.camera.position.matrix, camera_before, atol=1e-8)
    for entry, model in zip(scene['entries'], models):
        run(session, prefix + '_' + entry['pdb_id'])
        assert model.display and all(not m.display for m in models if m is not model)
        camera = entry['camera']
        np.testing.assert_allclose(session.main_view.camera.position.matrix, namespace['_camera_place'](camera).matrix, atol=1e-8)
        if camera['mode'] == 'orthographic':
            assert session.main_view.camera.name == 'orthographic'
            assert abs(session.main_view.camera.field_width - camera['fieldWidth']) < 1e-7
        else:
            assert session.main_view.camera.name == 'mono'
            assert abs(session.main_view.camera.field_of_view - camera['horizontalFov']) < 1e-7
    run(session, prefix + '_overlay')
    assert all(m.display for m in models)
    assert not unrelated.deleted
    np.testing.assert_allclose(unrelated.position.origin(), [50, 60, 70])
    if all(e.get('components') for e in scene['entries']):
        # Whole RNA highlight followed by feature focus must retain all highlights.
        first = scene['entries'][0]
        group = next(c for c in first['components'] if c.get('wholeRna') and any(namespace['_matches'](r,q) for r in models[0].residues for q in c['queries']))
        feature = next(c for c in first['components'] if c['kind']=='rna' and not c.get('wholeRna') and any(namespace['_matches'](r,q) for r in models[0].residues for q in c['queries']))
        results, message = namespace['_highlight_components'](models, scene['entries'], 0, {group['id']})
        assert 0 in results and group['id'] in results[0]
        before = [(m.residues.ribbon_colors.copy(),m.atoms.selected.copy()) for m in models]
        assert namespace['_focus_component'](session, models[0], feature).startswith('Focused ')
        for model,(colors,selected) in zip(models,before):
            np.testing.assert_array_equal(model.residues.ribbon_colors,colors)
            np.testing.assert_array_equal(model.atoms.selected,selected)
        # Exercise additional protein selection on the same loaded scene.
        protein = next(c for c in first['components'] if c['kind']=='protein' and c['keys'])
        results, message = namespace['_highlight_components'](models,scene['entries'],0,{group['id'],protein['id']})
        assert protein['id'] in results[0] and group['id'] in results[0]
        assert all(not m.deleted for m in models)
        for model, entry in zip(models, scene['entries']):
            check_bases(model)
            namespace['_style'](model, dict(entry, selection={'queries': [], 'options': {}}))
            check_bases(model)
    if all(e.get('components') for e in scene['entries']):
        from Qt.QtCore import Qt
        control.model_choice.setCurrentIndex(0)
        control.clear()
        entries = scene['entries'][0]['components']
        protein = next(c for c in entries if c['kind'] == 'protein' and any(
            namespace['_matches'](r,q) for r in models[0].residues for q in c['queries']))
        row = control.rows[protein['id']][0]
        row.setCheckState(1, Qt.Checked)
        assert protein['id'] in control.selected[0]
        residues = [r for r in models[0].residues if any(namespace['_matches'](r,q) for q in protein['queries'])]
        assert all(r.atoms.selected.all() for r in residues)
        control.search.setText(protein['label'])
        assert not row.isHidden() and row.parent().isExpanded()
        control.tree.setCurrentItem(row)
        control.tree.itemClicked.emit(row, 0)
        assert control.message.text().startswith('Focused ') and protein['id'] in control.selected[0]
        row.setCheckState(1, Qt.Unchecked)
        assert all(not r.atoms.selected.any() for r in residues)
    # Refuse changed coordinates and remove only the failed import.
    count = len(session.models.list())
    bad = json.loads(json.dumps(scene));bad['entries'][0]['probes'][0]['x'] += 10
    try:
        namespace['restore_scene'](session, bad)
        raise AssertionError('Changed coordinates were accepted')
    except Exception as error:
        assert 'differ from the exported scene' in str(error), str(error)
    assert len(session.models.list()) == count
    if os.environ.get('SPLICEVIS_TEST_IMAGE'):
        run(session, 'wait 2')
        run(session, 'save ' + os.environ['SPLICEVIS_TEST_IMAGE'] + ' width 1200 height 900')
    report.write_text(json.dumps({'passed': True, 'structures': [e['pdb_id'] for e in scene['entries']], 'checks': ['alignment', 'selected residues', 'filled nucleotide bases retain visibility and opacity', 'opacity', 'hidden residues', 'toggle/overlay without changing zoom, camera or alignment', 'individual cameras', 'unrelated model retained', 'coordinate mismatch cleanup', 'RNA/protein controls and independent feature focus']}))
except Exception:
    report.write_text(json.dumps({'passed': False, 'traceback': traceback.format_exc()}))
    raise
