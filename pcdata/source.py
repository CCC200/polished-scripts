"""Parsers for Polished Crystal decomp data (data/*.asm)."""

import os
import re

from . import names


class SourceError(Exception):
    """Polished's data is laid out differently than these parsers expect."""


STAT_KEYS = ('hp', 'atk', 'def', 'spa', 'spd', 'spe')


def _path(root, *parts):
    return os.path.join(root, *parts)


def _read(root, *parts):
    path = _path(root, *parts)
    if not os.path.exists(path):
        raise SourceError(f'missing file: {path}')
    with open(path, encoding='utf-8') as f:
        return f.read()


def _read_lines(root, *parts):
    return _read(root, *parts).splitlines()


def _find_marker(lines, marker, where):
    for i, line in enumerate(lines):
        if line.strip() == marker:
            return i
    raise SourceError(f'{where}: marker {marker!r} not found')


# --- conditionals ------------------------------------------------------------

_FAITHFUL_IF = re.compile(r'^if\s+(!?DEF\(FAITHFUL\))')
_OTHER_IF = re.compile(r'^(if|elif)\b')


def strip_faithful(lines, where):
    """Resolve `if DEF(FAITHFUL)` / `if !DEF(FAITHFUL)` blocks, keeping the data
    the normal game uses.

    Any other conditional in the data is an error: it means Polished changed
    its data layout and the parsers have to be updated instead of silently
    reading the wrong lines.
    """
    out = []
    stack = []
    for line in lines:
        s = line.strip()
        m = _FAITHFUL_IF.match(s)
        if m:
            stack.append(m.group(1).startswith('!'))
            continue
        if _OTHER_IF.match(s):
            raise SourceError(f'{where}: unsupported conditional: {s}')
        if s.startswith('else'):
            if not stack:
                raise SourceError(f'{where}: unexpected {s}')
            stack[-1] = not stack[-1]
            continue
        if s.startswith('endc'):
            if not stack:
                raise SourceError(f'{where}: unexpected endc')
            stack.pop()
            continue
        if all(stack):
            out.append(line)
    if stack:
        raise SourceError(f'{where}: unclosed conditional')
    return out


# --- species -----------------------------------------------------------------

_BST_MACRO = re.compile(
    r'^bst\s+(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)')
_BST_LEGACY = re.compile(
    r'^db\s+(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*;\s*(\d+)\s+BST')
_TYPES = re.compile(r'^db\s+(\w+)\s*,\s*(\w+)\s*;\s*type')
_ABILITIES = re.compile(r'^abilities_for\s+(\w+)\s*,\s*(\w+)\s*,\s*(\w+)\s*,\s*(\w+)')
_TMHM = re.compile(r'^tmhm(?:\s+(.*))?$')


class Species:
    def __init__(self, id, stem, stats, types, abilities, tmhm):
        self.id = id
        self.stem = stem
        self.stats = stats          # hp, atk, def, spa, spd, spe
        self.types = types          # ['Grass', 'Poison']
        self.abilities = abilities  # asm constants: [slot 1, slot 2, hidden]
        self.tmhm = tmhm            # asm move constants, in file order


def _parse_base_stats(path, sid, stem):
    with open(path, encoding='utf-8') as f:
        lines = f.read().splitlines()
    lines = strip_faithful(lines, os.path.basename(path))
    stats = types = abilities = tmhm = None
    for line in lines:
        s = line.strip()
        m = _BST_MACRO.match(s)
        if m:
            nums = [int(x) for x in m.groups()]
            if nums[0] != sum(nums[1:]):
                raise SourceError(f'{path}: bst {nums[0]} != total of {nums[1:]}')
            stats = dict(zip(STAT_KEYS, nums[1:]))
            continue
        m = _BST_LEGACY.match(s)
        if m:
            nums = [int(x) for x in m.groups()]
            hp, atk, df, spe, spa, spd = nums[:6]
            stats = {'hp': hp, 'atk': atk, 'def': df, 'spa': spa, 'spd': spd, 'spe': spe}
            continue
        m = _TYPES.match(s)
        if m:
            first, second = names.type_name(m.group(1)), names.type_name(m.group(2))
            if first is None or second is None:
                raise SourceError(f'{path}: species has no type')
            types = [first] if first == second else [first, second]
            continue
        m = _ABILITIES.match(s)
        if m:
            abilities = [m.group(2), m.group(3), m.group(4)]
            continue
        m = _TMHM.match(s)
        if m:
            payload = (m.group(1) or '').split(';')[0]
            tmhm = [token.strip() for token in payload.split(',') if token.strip()]
            continue
    missing = [name for name, value in
               (('stats', stats), ('types', types), ('abilities', abilities), ('tmhm', tmhm))
               if value is None]
    if missing:
        raise SourceError(f'{path}: could not read {", ".join(missing)}')
    return Species(sid, stem, stats, types, abilities, tmhm)


def load_species(root):
    """Return ({species id: Species}, [species id in base_stats file order])."""
    directory = _path(root, 'data', 'pokemon', 'base_stats')
    if not os.path.isdir(directory):
        raise SourceError(f'missing directory: {directory}')
    species = {}
    order = []
    for filename in sorted(os.listdir(directory)):
        if not filename.endswith('.asm'):
            continue
        stem = filename[:-4]
        sid = names.species_id(stem)
        if sid is None:
            continue
        if sid in species:
            raise SourceError(f'duplicate species id {sid!r} ({filename})')
        species[sid] = _parse_base_stats(os.path.join(directory, filename), sid, stem)
        order.append(sid)
    if not species:
        raise SourceError(f'no species found in {directory}')
    return species, order


# --- names -------------------------------------------------------------------

_ABILITY_NAME = re.compile(r'^\s*(\w+):\s+rawchar\s+"([^"]*)"')


def load_ability_names(root):
    """{normalized ability constant: display name} from data/abilities/names.asm."""
    text = _read(root, 'data', 'abilities', 'names.asm')
    result = {}
    for line in text.splitlines():
        m = _ABILITY_NAME.match(line)
        if m:
            key = m.group(1).replace('_', '').lower()
            result[key] = m.group(2).rstrip('@')
    if not result:
        raise SourceError('data/abilities/names.asm: no rawchar ability names found')
    return result


# --- moves -------------------------------------------------------------------

_MOVE = re.compile(
    r'^move\s+(\w+)\s*,\s*(\w+)\s*,\s*(-?\d+)\s*,\s*(\w+)\s*,\s*(-?\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\w+)')
_PRIORITY = re.compile(r'^db\s+(\w+)\s*,\s*(-?\d+)')


class Move:
    def __init__(self, id, const, effect, power, type, accuracy, pp, chance, category):
        self.id = id
        self.const = const
        self.effect = effect
        self.power = power          # 0 = status move, 1 = variable power
        self.type = type            # None for UNKNOWN_T
        self.accuracy = accuracy    # -1 = ignores accuracy checks
        self.pp = pp
        self.chance = chance
        self.category = category    # Physical / Special / Status
        self.priority = 0


def load_moves(root):
    """Return {move id: Move}."""
    lines = _read_lines(root, 'data', 'moves', 'moves.asm')
    start = _find_marker(lines, 'Moves::', 'data/moves/moves.asm')
    lines = strip_faithful(lines[start + 1:], 'data/moves/moves.asm')
    moves = {}
    for line in lines:
        m = _MOVE.match(line.strip())
        if not m:
            continue
        const = m.group(1)
        mid = names.move_id(const)
        if mid in moves:
            raise SourceError(f'data/moves/moves.asm: duplicate move id {mid!r} ({const})')
        moves[mid] = Move(
            id=mid, const=const, effect=m.group(2), power=int(m.group(3)),
            type=names.type_name(m.group(4)), accuracy=int(m.group(5)),
            pp=int(m.group(6)), chance=int(m.group(7)), category=m.group(8).title(),
        )
    if not moves:
        raise SourceError('data/moves/moves.asm: no moves found')
    for line in _read_lines(root, 'data', 'moves', 'priorities.asm'):
        m = _PRIORITY.match(line.strip())
        if not m or m.group(1) == 'NO_MOVE':
            continue
        mid = names.move_id(m.group(1))
        if mid not in moves:
            raise SourceError(f'data/moves/priorities.asm: unknown move {m.group(1)}')
        moves[mid].priority = int(m.group(2))
    return moves


# --- learnsets ---------------------------------------------------------------

class Learnset:
    def __init__(self):
        self.moves = []     # move ids, in the order they were first found
        self.flags = {}     # move id -> ['9L1', '9M', '9E', ...]
        self.unique = []    # unique wild moves (for unique-moves.ts)


def _add(learnset, move, flag):
    flags = learnset.flags.get(move)
    if flags is None:
        learnset.moves.append(move)
        learnset.flags[move] = [flag]
    elif flag not in flags:
        flags.append(flag)


def _base_stats_order(root):
    text = _read(root, 'data', 'pokemon', 'base_stats.asm')
    stems = re.findall(r'INCLUDE\s+"data/pokemon/base_stats/(\w+)\.asm"', text)
    if not stems:
        raise SourceError('data/pokemon/base_stats.asm: no base_stats includes found')
    return stems


def _pointer_labels(root, filename):
    return re.findall(r'^\s*dw\s+(\w+)', _read(root, 'data', 'pokemon', filename), re.M)


def _load_evos_attacks(root):
    """{table label: [(level, move constant)]}."""
    lines = _read_lines(root, 'data', 'pokemon', 'evos_attacks.asm')
    lines = lines[_find_marker(lines, 'EvosAttacks::', 'data/pokemon/evos_attacks.asm') + 1:]
    tables = {}
    active = []
    for line in strip_faithful(lines, 'data/pokemon/evos_attacks.asm'):
        s = line.split(';')[0].strip()
        m = re.match(r'evos_attacks\s+(\w+)$', s)
        if m:
            if m.group(1) in tables:
                raise SourceError(f'data/pokemon/evos_attacks.asm: duplicate table {m.group(1)}')
            tables[m.group(1)] = []
            active = [m.group(1)]
            continue
        m = re.match(r'(\w+)EvosAttacks:$', s)
        if m:
            # A bare label inside a block: the pre-evolution's table runs into
            # the evolved species' table, so both share the same learnset.
            if m.group(1) in tables:
                raise SourceError(f'data/pokemon/evos_attacks.asm: duplicate table {m.group(1)}')
            tables[m.group(1)] = []
            active.append(m.group(1))
            continue
        m = re.match(r'learnset\s+(\d+)\s*,\s*(\w+)$', s)
        if m:
            if not active:
                raise SourceError(f'data/pokemon/evos_attacks.asm: learnset outside a table: {s}')
            entry = (int(m.group(1)), m.group(2))
            for label in active:
                tables[label].append(entry)
    return tables


def _load_egg_moves(root):
    """{table label: [move constant]}."""
    tables = {}
    current = None
    for line in _read_lines(root, 'data', 'pokemon', 'egg_moves.asm'):
        s = line.strip()
        m = re.match(r'(\w+)EggSpeciesMoves:$', s)
        if m:
            current = m.group(1) + 'EggSpeciesMoves'
            if current in tables:
                raise SourceError(f'data/pokemon/egg_moves.asm: duplicate table {current}')
            tables[current] = []
            continue
        if current is None:
            continue
        m = re.match(r'db\s+(.+)$', s)
        if not m:
            continue
        payload = m.group(1).split(';')[0].strip()
        if payload == '$ff':
            current = None
            continue
        tables[current].append(payload)
    return tables


def _load_odd_eggs(root):
    """{species constant: [move constant]}."""
    lines = _read_lines(root, 'data', 'events', 'odd_eggs.asm')
    result = {}
    for i, line in enumerate(lines):
        m = re.match(r'dp\s+(\w+)\s*,\s*(.+)$', line.strip())
        if not m or 'IS_EGG_MASK' not in m.group(2):
            continue
        moves = result.setdefault(m.group(1), [])
        if i + 1 >= len(lines):
            continue
        mm = re.match(r'db\s+(.+)$', lines[i + 1].strip())
        if not mm:
            raise SourceError(f'data/events/odd_eggs.asm: {m.group(1)} has no move row')
        for token in mm.group(1).split(';')[0].split(','):
            token = token.strip()
            if token and token != 'NO_MOVE' and token not in moves:
                moves.append(token)
    return result


def _load_unique_wild_moves(root):
    """[(species constant, form constant or None, move constant)]."""
    lines = _read_lines(root, 'data', 'pokemon', 'unique_wild_moves.asm')
    lines = lines[_find_marker(lines, 'UniqueWildMoves:', 'data/pokemon/unique_wild_moves.asm') + 1:]
    result = []
    for line in lines:
        s = line.strip()
        if not s or s.startswith(';'):
            continue
        m = re.match(r'unique_moves\s+(.+)$', s)
        if not m:
            continue
        args = [arg.strip() for arg in m.group(1).split(';')[0].split(',')]
        if len(args) == 3:
            _landmark, species, move = args
            form = None
        elif len(args) == 4:
            _landmark, species, form, move = args
        else:
            raise SourceError(f'data/pokemon/unique_wild_moves.asm: unexpected entry: {s}')
        if species == '0' or move == '0':
            continue
        result.append((species, form, move))
    return result


def _species_const_id(const):
    return const.lower().replace('_', '')


def load_learnsets(root, species):
    """Return {species id: Learnset}."""
    stems = _base_stats_order(root)
    evo_labels = _pointer_labels(root, 'evos_attacks_pointers.asm')
    egg_labels = _pointer_labels(root, 'egg_move_pointers.asm')
    for i, label in enumerate(evo_labels):
        if not label.endswith('EvosAttacks'):
            raise SourceError(
                f'data/pokemon/evos_attacks_pointers.asm: unexpected pointer {label}')
        evo_labels[i] = label[:-len('EvosAttacks')]
    if not len(stems) == len(evo_labels) == len(egg_labels):
        raise SourceError(
            f'learnset pointer tables are out of sync: data/pokemon/base_stats.asm has '
            f'{len(stems)} entries, evos_attacks_pointers.asm {len(evo_labels)}, '
            f'egg_move_pointers.asm {len(egg_labels)}')
    evo_tables = _load_evos_attacks(root)
    egg_tables = _load_egg_moves(root)
    odd_eggs = {_species_const_id(const): moves
                for const, moves in _load_odd_eggs(root).items()}
    wild_moves = _load_unique_wild_moves(root)

    # The pointer tables are indexed by the base_stats.asm include order.
    tables_by_stem = {}
    for index, stem in enumerate(stems):
        labels = (evo_labels[index], egg_labels[index])
        if stem in tables_by_stem:
            if tables_by_stem[stem] != labels:
                raise SourceError(
                    f'data/pokemon/base_stats.asm includes {stem}.asm twice with different tables')
            continue
        tables_by_stem[stem] = labels

    learnsets = {sid: Learnset() for sid in species}
    for sid, sp in species.items():
        if sp.stem not in tables_by_stem:
            raise SourceError(f'{sp.stem}.asm is not included in data/pokemon/base_stats.asm')
        evo_label, egg_label = tables_by_stem[sp.stem]
        learnset = learnsets[sid]
        for level, const in evo_tables.get(evo_label, ()):
            _add(learnset, names.move_id(const, sid), f'9L{level}')
        for const in sp.tmhm:
            _add(learnset, names.move_id(const, sid), '9M')
        for const, extras in names.EXTRA_TM_MOVES.items():
            if const in sp.tmhm:
                for extra in extras:
                    _add(learnset, extra, '9M')
        for const in egg_tables.get(egg_label, ()):
            _add(learnset, names.move_id(const, sid), '9E')
        for const in odd_eggs.get(sid, ()):
            _add(learnset, names.move_id(const, sid), '9E')

    for const, _form, move_const in wild_moves:
        sid = _species_const_id(const)
        if sid not in learnsets:
            raise SourceError(
                f'data/pokemon/unique_wild_moves.asm: unknown species constant {const}')
        learnset = learnsets[sid]
        move = names.move_id(move_const, sid)
        level = names.UNIQUE_MOVE_LEVELS.get(sid, 1)
        _add(learnset, move, f'9L{level}')
        if move not in learnset.unique:
            learnset.unique.append(move)

    return learnsets
