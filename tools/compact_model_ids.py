"""Generate session-relative ChimeraX commands from atlas model references."""
import json
from pathlib import Path
import re

HELPER = "open https://raw.githubusercontent.com/plaschka-lab/SpliceVis/main/scripts/model_ids.py"
OPEN_STRUCTURE = re.compile(r'^open .+ id (\d+)\.1 name ([a-z0-9]{4})$', re.I)
PREFIX = 'svmodel run '


def compact_script(text):
    if '\nsvmodel begin ' in text:
        return text
    structures = dict(
        m.groups() for line in text.splitlines() if (m := OPEN_STRUCTURE.fullmatch(line)))
    if not structures:  # Universal coloring script for models already open.
        return text
    slots = {root: f'${i}' for i, root in enumerate(structures, 1)}
    roots = '|'.join(slots)
    reference = re.compile(r'(?<=#)(' + roots + r')(?=\.\d)')
    open_id = re.compile(r'(?<= id )(' + roots + r')(?=\.\d)')
    output = []
    initialized = False
    for line in text.splitlines():
        if line.startswith('# Structure group:'):
            line = '# Each structure takes the lowest free group number. Its coordinates are child .1.'
        if line and not line.startswith('#'):
            if not initialized:
                output.extend([HELPER, 'svmodel begin ' + ' '.join(structures)])
                initialized = True
            rewritten = reference.sub(lambda m: slots[m[1]], line)
            if line.startswith('rename #'):
                rewritten = re.sub(r'^rename #(' + roots + r') ', lambda m: 'rename #' + slots[m[1]] + ' ', rewritten)
            if line.startswith('open '):
                rewritten = open_id.sub(lambda m: slots[m[1]], rewritten)
                if 'viewer=chimerax' in line:
                    pdb = re.search(r'/([a-z0-9]{4})_vs_', line, re.I)
                    root = next(k for k, v in structures.items() if pdb and v.lower() == pdb[1].lower())
                    rewritten += '&model_id=' + slots[root] + '.1'
            if rewritten != line or ('/label_scripts/' in line or '/selection_browser_scripts/' in line):
                line = PREFIX + rewritten
        output.append(line)
    return '\n'.join(output) + '\n'


def refresh(root):
    """Update all downloadable variants, including historical entries and composite scripts."""
    payload = root / 'data/structures.json'
    atlas = json.loads(payload.read_text())
    for directory in sorted(root.glob('scripts*')):
        for path in directory.rglob('*.cxc'):
            original = path.read_text()
            result = compact_script(original)
            if result != original:
                path.write_text(result)
            if directory.name == 'scripts_with_primary_maps' and path.stem in atlas['primary_map_scripts']:
                atlas['primary_map_scripts'][path.stem] = result
    payload.write_text(json.dumps(atlas, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    import sys
    refresh(Path(sys.argv[1]) if len(sys.argv) > 1 else Path.cwd())
