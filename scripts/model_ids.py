"""Resolve a SpliceVis CXC file's model slots in the current ChimeraX session."""
import re
from chimerax.core.commands import CmdDesc, RestOfLine, register, run
from chimerax.core.errors import UserError


class ModelSlots:
    def __init__(self, session, roots):
        occupied = {m.id[0] for m in session.models.list() if m.id}
        self.roots = {}
        self.names = {}
        number = 1
        for root in roots:
            while number in occupied:
                number += 1
            self.roots[root] = str(number)
            number += 1
        self.slots = list(self.roots.values())

    def bind_spec(self, spec):
        # Only model identifiers and atomspecs use the build-time root numbers.
        def translate(key, value):
            if isinstance(value, dict):
                return {k: translate(k, v) for k, v in value.items()}
            if isinstance(value, list):
                return [translate(key, v) for v in value]
            if isinstance(value, str):
                if key == 'atomspec':
                    return re.sub(r'#(\d+)(?=\.|/|$)', lambda m: '#' + self.roots[m[1]], value)
                if key.endswith('_model_id') or key in ('structure_group_id', 'cleanup_model_ids'):
                    if value:
                        root, dot, suffix = value.partition('.')
                        return self.roots[root] + dot + suffix
                if key == 'name':
                    return self.names.get(value, value)
            return value
        return translate('', spec)


def begin(session, roots):
    ids = roots.split()
    if not ids or not all(i.isdecimal() for i in ids) or len(set(ids)) != len(ids):
        raise UserError('Expected distinct SpliceVis model roots')
    session._splicevis_model_slots = ModelSlots(session, ids)


def execute(session, command):
    slots = getattr(session, '_splicevis_model_slots', None)
    if slots is None:
        raise UserError('Run the SpliceVis script from the beginning to allocate its model IDs.')
    command = re.sub(r'\$(\d+)', lambda m: slots.slots[int(m[1]) - 1], command)
    if command.startswith('name '):
        from chimerax.core.commands.atomspec import get_selector
        _, name, target = command.split(None, 2)
        if get_selector(name) is not None:
            # Opening the same PDB twice must leave the first browser's selectors intact.
            suffix = re.match(r'#(\d+)', target)[1]
            candidate = name + '_m' + suffix
            while get_selector(candidate) is not None:
                candidate += '_'
            slots.names[name] = candidate
            command = 'name ' + candidate + ' ' + target
    if command.startswith('open ') and '.modelled.html?' in command:
        from chimerax.core.commands import StringArg
        from chimerax.help_viewer import show_url
        url, _, rest = StringArg.parse(command[5:], session)
        if rest.strip():
            raise UserError('Expected one SpliceVis alignment URL')
        show_url(session, url, new_tab=True)
        return
    previous = getattr(session, '_splicevis_bind_spec', None)
    session._splicevis_bind_spec = slots.bind_spec
    try:
        run(session, command)
    finally:
        session._splicevis_bind_spec = previous


if not getattr(session, '_splicevis_model_commands', False):
    register('svmodel begin', CmdDesc(required=[('roots', RestOfLine)],
             synopsis='allocate short SpliceVis model IDs'), begin, logger=session.logger)
    register('svmodel run', CmdDesc(required=[('command', RestOfLine)],
             synopsis='run a SpliceVis command with session-relative model IDs'), execute, logger=session.logger)
    session._splicevis_model_commands = True
