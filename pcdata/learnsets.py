"""Generate the mod's learnsets.ts and unique-moves.ts."""

import os
import re

from . import showdown

_MOVE_LINE = re.compile(r'^\t\t\t([a-z0-9]+): \[(.*)\],$')


def render_learnsets(source):
    lines = ['export const Learnsets: {[k: string]: ModdedLearnsetData} = {']
    for sid in source.order:
        learnset = source.learnsets[sid]
        lines.append(f'\t{sid}: {{')
        lines.append('\t\tlearnset: {')
        for move in learnset.moves:
            flags = ', '.join(f'"{flag}"' for flag in learnset.flags[move])
            lines.append(f'\t\t\t{move}: [{flags}],')
        lines.append('\t\t},')
        lines.append('\t},')
    lines.append('};')
    return '\n'.join(lines) + '\n'


def render_unique_moves(source):
    lines = ['export default [']
    for sid in source.order:
        unique = source.learnsets[sid].unique
        if not unique:
            continue
        lines.append('\t{')
        lines.append(f'\t\t"name": "{sid}",')
        lines.append('\t\t"moves": [')
        for move in unique:
            lines.append(f'\t\t\t"{move}",')
        lines.append('\t\t],')
        lines.append('\t},')
    lines.append('];')
    return '\n'.join(lines) + '\n'


def read_mod_learnsets(path):
    """{species: {move: [flags]}} of the current mod learnsets.ts."""
    if not os.path.exists(path):
        return {}
    lines = showdown.read_text(path).split('\n')
    result = {}
    for sid, entry in showdown.find_entries(lines, path).items():
        moves = {}
        for i in range(entry.start + 1, entry.end):
            m = _MOVE_LINE.match(lines[i])
            if m:
                moves[m.group(1)] = re.findall(r'"([^"]*)"', m.group(2))
        result[sid] = moves
    return result


def diff(old, source, report):
    """Fill the learnset part of the report."""
    for sid in source.order:
        learnset = source.learnsets[sid]
        old_moves = old.get(sid)
        if old_moves is None:
            for move in learnset.moves:
                report.learnset_change(sid, 'added', (move, list(learnset.flags[move])))
            continue
        for move in learnset.moves:
            flags = learnset.flags[move]
            old_flags = old_moves.get(move)
            if old_flags is None:
                report.learnset_change(sid, 'added', (move, list(flags)))
            elif old_flags != flags:
                report.learnset_change(sid, 'changed', (move, old_flags, list(flags)))
        for move, old_flags in old_moves.items():
            if move not in learnset.flags:
                report.learnset_change(sid, 'removed', (move, old_flags))
        old_order = [move for move in old_moves if move in learnset.flags]
        new_order = [move for move in learnset.moves if move in old_moves]
        if old_order != new_order:
            report.learnset_change(sid, 'reordered', None)
    for sid in old:
        if sid not in source.learnsets:
            report.warnings.append(f'learnsets.ts has an entry for unknown species {sid}')
