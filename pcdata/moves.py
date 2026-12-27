"""Keep the mod's moves.ts in sync with Polished's moves.asm.

Only the scalar fields in MANAGED_FIELDS are touched. Everything else in the
file (hand written callbacks, descriptions and comments) is left alone, and
the list of `inherit: true` stubs at the bottom is maintained automatically.
"""

import os

from . import showdown

# Managed fields, in the order they are written into an entry.
MANAGED_FIELDS = ('basePower', 'accuracy', 'type', 'pp', 'category', 'priority')

IMPORTED_MARKER = '\t// IMPORTED MOVES'
STUB_LINE = '\t\tinherit: true,'


def _ts_value(value):
    if value == 'true':
        return 'true'
    return str(value)


def _base_value(base, field):
    value = base.get(field)
    if value is None:
        return '?'
    if field == 'type':
        return f'"{value}"'
    return _ts_value(value)


def _desired_fields(move, base, report):
    """{field: raw TS text} for overrides this move needs, {field: None} when the
    mod must not override it, and nothing for fields that are not managed."""
    fields = {}
    variable = move.power == 1 or (move.power == 0 and move.category != 'Status')
    if not variable:
        base_power = base.get('basePower')
        if base['computed'] or base_power is None:
            if base_power != move.power:
                report.move_manual.append((
                    move.id, 'basePower', _base_value(base, 'basePower'), str(move.power),
                    'Showdown calculates this base power in move code'))
        else:
            fields['basePower'] = None if base_power == move.power else str(move.power)
    accuracy = 'true' if move.accuracy == -1 else move.accuracy
    base_accuracy = base.get('accuracy')
    if base_accuracy is not None:
        # `accuracy: true` and 100% accuracy play the same for the moves
        # Polished leaves at 100, so don't add overrides just for that.
        if not (base_accuracy == 'true' and accuracy == 100):
            fields['accuracy'] = None if base_accuracy == accuracy else _ts_value(accuracy)
    if move.type is not None:
        base_type = base.get('type')
        if base_type is not None:
            fields['type'] = None if base_type == move.type else f'"{move.type}"'
    for attr, field in (('pp', 'pp'), ('category', 'category'), ('priority', 'priority')):
        value = getattr(move, attr)
        base_value = base.get(field)
        if base_value is None:
            continue
        raw = f'"{value}"' if field == 'category' else str(value)
        fields[field] = None if base_value == value else raw
    return fields


def _entry_block(mid, overrides):
    block = [f'\t{mid}: {{', STUB_LINE]
    for field in MANAGED_FIELDS:
        value = overrides.get(field)
        if value is not None:
            block.append(f'\t\t{field}: {value},')
    block.append('\t},')
    return block


def _stub_block(mid):
    return [f'\t{mid}: {{', STUB_LINE, '\t},']


def _rebuild_entry(lines, entry, sets, adds, removes):
    out = []
    inherit_at = None
    for line in lines[entry.start + 1:entry.end]:
        m = showdown.PROP_LINE.match(line)
        key = m.group(1) if m else None
        if key in removes:
            continue
        if key in sets:
            out.append(f'\t\t{key}: {sets[key]},')
            continue
        out.append(line)
        if line == STUB_LINE:
            inherit_at = len(out) - 1
    if adds:
        if inherit_at is None:
            raise showdown.DataError(
                f'{entry.key}: no `inherit: true` line to add properties after')
        new_lines = [f'\t\t{field}: {adds[field]},' for field in MANAGED_FIELDS if field in adds]
        out[inherit_at + 1:inherit_at + 1] = new_lines
    return [lines[entry.start]] + out + [lines[entry.end]]


def _apply(lines, ops):
    """Apply (start, end, replacement) edits; `start == end` inserts before start."""
    result = list(lines)
    ordered = sorted(enumerate(ops), key=lambda item: (item[1][0], item[1][1], item[0]))
    for _index, (start, end, new_lines) in reversed(ordered):
        result[start:end] = new_lines
    return result


def sync(mod_dir, source_moves, base_moves, learnset_moves, report):
    """Return the new moves.ts text (which is the old text if nothing changed)."""
    path = os.path.join(mod_dir, 'moves.ts')
    text = showdown.read_text(path)
    lines = text.split('\n')
    entries = showdown.find_entries(lines, path)
    if IMPORTED_MARKER not in lines:
        raise showdown.DataError(f'{path}: could not find {IMPORTED_MARKER.strip()!r}')
    marker = lines.index(IMPORTED_MARKER)

    fields_by_move = {}
    for mid, move in source_moves.items():
        base = base_moves.get(mid)
        if base is None:
            if mid not in report.move_missing:
                report.move_missing.append(mid)
            continue
        fields_by_move[mid] = _desired_fields(move, base, report)

    ops = []
    for mid, entry in entries.items():
        body = lines[entry.start + 1:entry.end]
        is_stub = body == [STUB_LINE]
        if is_stub and mid not in learnset_moves:
            ops.append((entry.start, entry.end + 1, []))
            report.stubs_removed.append(mid)
            continue
        if mid not in fields_by_move:
            continue
        has_inherit = STUB_LINE in body
        in_imported = entry.start > marker
        props = showdown.find_props(lines, entry)
        base = base_moves[mid]
        sets, adds, removes = {}, {}, []
        for field in MANAGED_FIELDS:
            if field not in fields_by_move[mid]:
                continue
            target = fields_by_move[mid][field]
            current = props[field][1] if field in props else None
            if target is None:
                if current is not None:
                    removes.append(field)
                    report.move_overrides_removed.append(
                        (mid, field, current, _base_value(base, field)))
                continue
            if current is None:
                if not has_inherit:
                    report.move_manual.append((
                        mid, field, 'missing', target,
                        'entry has no inherit: true; add the field by hand'))
                    continue
                adds[field] = target
                report.move_changes.append((mid, field, None, target, 'inherited'))
            elif current != target:
                sets[field] = target
                report.move_changes.append((mid, field, current, target, 'mod'))
        if is_stub and in_imported and adds:
            # the stub now overrides something: move it up with the updated moves
            ops.append((entry.start, entry.end + 1, []))
            ops.append((marker, marker, _entry_block(mid, adds)))
            report.move_promoted.append(mid)
        elif sets or adds or removes:
            ops.append((entry.start, entry.end + 1, _rebuild_entry(lines, entry, sets, adds, removes)))

    closing = None
    for i in range(len(lines) - 1, -1, -1):
        if lines[i] == '};':
            closing = i
            break
    if closing is None:
        raise showdown.DataError(f'{path}: could not find the end of the Moves table')

    new_stubs = []
    for mid in sorted(learnset_moves - set(entries)):
        fields = fields_by_move.get(mid, {})
        overrides = {field: fields[field] for field in MANAGED_FIELDS
                     if fields.get(field) is not None}
        if overrides:
            ops.append((marker, marker, _entry_block(mid, overrides)))
            for field in MANAGED_FIELDS:
                if field in overrides:
                    report.move_changes.append((mid, field, None, overrides[field], 'inherited'))
        else:
            if mid not in fields_by_move:
                report.warnings.append(
                    f'move {mid} is in a learnset but has no Showdown base move; add it to moves.ts')
            new_stubs.extend(_stub_block(mid))
            report.stubs_added.append(mid)
    if new_stubs:
        ops.append((closing, closing, new_stubs))

    if not ops:
        return text
    return '\n'.join(_apply(lines, ops))
