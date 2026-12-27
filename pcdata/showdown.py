"""Reading and patching Showdown's TypeScript data files.

Showdown's data files are one big object literal with entries indented by one
tab and their properties indented by two. This module relies on that layout
instead of parsing TypeScript: it finds entries and single-line properties by
line, which is enough for the scalar fields the updater manages and keeps the
hand written parts of the mod files (callbacks, comments) untouched.
"""

import os
import re


class DataError(Exception):
    """A Showdown data file does not have the layout this code expects."""


_ENTRY_START = re.compile(r'^\t([a-z0-9]+): \{$')
PROP_LINE = re.compile(r'^\t\t([A-Za-z_][A-Za-z_0-9]*): (.+),$')
PROP_KEY = re.compile(r'^\t\t([A-Za-z_][A-Za-z_0-9]*)[:(]')

# Properties that mean a move computes its own base power in the sim; the
# updater must not overwrite basePower for these.
COMPUTED_POWER_KEYS = frozenset((
    'basePowerCallback', 'onBasePower', 'onModifyMove', 'damage', 'damageCallback',
))


class Entry:
    def __init__(self, key, start, end):
        self.key = key
        self.start = start  # line index of "\tkey: {"
        self.end = end      # line index of "\t},"


def read_text(path):
    if not os.path.exists(path):
        raise DataError(f'missing file: {path}')
    with open(path, encoding='utf-8') as f:
        return f.read()


def write_text(path, text):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text)


def find_entries(lines, where):
    """{key: Entry} for every top level entry of the file's object literal."""
    entries = {}
    start = key = None
    for i, line in enumerate(lines):
        if start is None:
            m = _ENTRY_START.match(line)
            if m:
                key, start = m.group(1), i
        elif line == '\t},':
            entries[key] = Entry(key, start, i)
            start = None
    if start is not None:
        raise DataError(f'{where}: entry {key!r} is not closed')
    return entries


def find_props(lines, entry):
    """{name: (line index, raw value)} for single-line properties of an entry."""
    props = {}
    for i in range(entry.start + 1, entry.end):
        m = PROP_LINE.match(lines[i])
        if m and m.group(1) not in props:
            props[m.group(1)] = (i, m.group(2))
    return props


def entry_keys(lines, entry):
    keys = set()
    for i in range(entry.start + 1, entry.end):
        m = PROP_LINE.match(lines[i]) or PROP_KEY.match(lines[i])
        if m:
            keys.add(m.group(1))
    return keys


def unquote(text):
    text = text.strip()
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        return text[1:-1]
    return text


def parse_stats(raw):
    """'baseStats: { hp: 45, ... }' -> {'hp': 45, ...}"""
    return {key: int(value) for key, value in re.findall(r'(\w+):\s*(-?\d+)', raw)}


def parse_string_list(raw):
    """'types: ["Grass", "Poison"]' -> ['Grass', 'Poison']"""
    return re.findall(r'"([^"]*)"', raw)


def parse_ability_map(raw):
    """'abilities: { 0: "Overgrow", H: "Chlorophyll" }' -> {'0': 'Overgrow', 'H': 'Chlorophyll'}"""
    return {key: unquote(value) for key, value in re.findall(r'(\w+):\s*("[^"]*")', raw)}


# --- base data ---------------------------------------------------------------

def load_base_pokedex(data_dir):
    path = os.path.join(data_dir, 'pokedex.ts')
    lines = read_text(path).split('\n')
    entries = find_entries(lines, path)
    result = {}
    for key, entry in entries.items():
        props = find_props(lines, entry)
        info = {'name': unquote(props['name'][1]) if 'name' in props else key}
        if 'baseStats' in props:
            info['stats'] = parse_stats(props['baseStats'][1])
        if 'types' in props:
            info['types'] = parse_string_list(props['types'][1])
        if 'abilities' in props:
            info['abilities'] = parse_ability_map(props['abilities'][1])
        result[key] = info
    if not result:
        raise DataError(f'{path}: no entries found')
    return result


def _parse_accuracy(raw):
    raw = raw.strip()
    if raw == 'true':
        return 'true'
    if re.fullmatch(r'-?\d+', raw):
        return int(raw)
    raise DataError(f'unexpected accuracy value: {raw!r}')


def load_base_moves(data_dir):
    path = os.path.join(data_dir, 'moves.ts')
    lines = read_text(path).split('\n')
    entries = find_entries(lines, path)
    result = {}
    for key, entry in entries.items():
        props = find_props(lines, entry)
        keys = entry_keys(lines, entry)
        info = {'computed': bool(keys & COMPUTED_POWER_KEYS)}
        if 'basePower' in props and props['basePower'][1].isdigit():
            info['basePower'] = int(props['basePower'][1])
        else:
            info['basePower'] = None
        if 'accuracy' in props:
            info['accuracy'] = _parse_accuracy(props['accuracy'][1])
        if 'type' in props:
            info['type'] = unquote(props['type'][1])
        if 'pp' in props and props['pp'][1].isdigit():
            info['pp'] = int(props['pp'][1])
        if 'category' in props:
            info['category'] = unquote(props['category'][1])
        if 'priority' in props and re.fullmatch(r'-?\d+', props['priority'][1]):
            info['priority'] = int(props['priority'][1])
        result[key] = info
    if not result:
        raise DataError(f'{path}: no entries found')
    return result


def load_base_abilities(data_dir):
    path = os.path.join(data_dir, 'abilities.ts')
    lines = read_text(path).split('\n')
    entries = find_entries(lines, path)
    result = {}
    for key, entry in entries.items():
        props = find_props(lines, entry)
        result[key] = unquote(props['name'][1]) if 'name' in props else key
    if not result:
        raise DataError(f'{path}: no entries found')
    return result
