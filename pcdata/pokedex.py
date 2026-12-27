"""Generate the mod's pokedex.ts from Polished's base_stats."""

import os

from . import names, showdown


def _ability_name(const, ability_names, base_abilities, where, warnings):
    display = ability_names.get(const.replace('_', '').lower())
    if display is None:
        warnings.append(f'{where}: ability {const} has no rawchar name in data/abilities/names.asm')
        display = const.replace('_', ' ').title()
    showdown_name = base_abilities.get(names.to_id(display))
    if showdown_name is None:
        warnings.append(
            f'{where}: ability {display!r} is not a Showdown ability '
            f'(add it to the mod\'s abilities.ts)')
        return display
    return showdown_name


def _ability_slots(species, ability_names, base_abilities, warnings):
    first, second, hidden = species.abilities
    slots = {'0': _ability_name(first, ability_names, base_abilities, species.id, warnings)}
    if first == second:
        if hidden != first:
            slots['H'] = _ability_name(hidden, ability_names, base_abilities, species.id, warnings)
    else:
        slots['1'] = _ability_name(second, ability_names, base_abilities, species.id, warnings)
        if hidden not in (first, second):
            slots['H'] = _ability_name(hidden, ability_names, base_abilities, species.id, warnings)
    return slots


def _stats_text(stats):
    return 'baseStats: {hp: %d, atk: %d, def: %d, spa: %d, spd: %d, spe: %d},' % (
        stats['hp'], stats['atk'], stats['def'], stats['spa'], stats['spd'], stats['spe'])


def _types_text(types):
    return 'types: [' + ', '.join(f'"{t}"' for t in types) + '],'


def _abilities_text(slots):
    return 'abilities: {' + ', '.join(f'{key}: "{slots[key]}"' for key in ('0', '1', 'H')
                                      if key in slots) + '},'


def _quote_list(items):
    return '[' + ', '.join(f'"{item}"' for item in items) + ']'


def render(source, base_dex, ability_names, base_abilities, warnings):
    """Build the full pokedex.ts text."""
    lines = ['export const Pokedex: {[k: string]: ModdedSpeciesData} = {']
    cosmetic = {base_id: (base_name, formes)
                for base_id, base_name, formes in names.COSMETIC_FORMES}
    for sid in source.order:
        species = source.species[sid]
        base = base_dex.get(sid)
        if base is None and sid not in names.NEW_SPECIES:
            raise showdown.DataError(
                f'{sid} is not in Showdown\'s pokedex; add a hand written entry to '
                f'pcdata/names.py NEW_SPECIES')
        lines.append(f'\t{sid}: {{')
        if sid in names.NEW_SPECIES:
            lines.extend('\t\t' + prop for prop in names.NEW_SPECIES[sid]['props'])
        else:
            lines.append('\t\tinherit: true,')
        if base is None or base.get('stats') != species.stats:
            lines.append('\t\t// BST update')
        lines.append('\t\t' + _stats_text(species.stats))
        if base is None or base.get('types') != species.types:
            lines.append('\t\t// Types update')
        lines.append('\t\t' + _types_text(species.types))
        slots = _ability_slots(species, ability_names, base_abilities, warnings)
        if base is None or base.get('abilities') != slots:
            lines.append('\t\t// Abilities update')
        lines.append('\t\t' + _abilities_text(slots))
        if sid in cosmetic:
            base_name, formes = cosmetic[sid]
            forme_names = [f'{base_name}-{forme}' for forme in formes]
            lines.append('\t\tcosmeticFormes: ' + _quote_list(forme_names) + ',')
            lines.append('\t\tformeOrder: ' + _quote_list([base_name] + forme_names) + ',')
        if sid in names.OTHER_FORMES:
            others = names.OTHER_FORMES[sid]
            if base is None:
                raise showdown.DataError(f'{sid}: base data has no species name')
            lines.append('\t\totherFormes: ' + _quote_list(others) + ',')
            lines.append('\t\tformeOrder: ' + _quote_list([base['name']] + others) + ',')
        lines.append('\t},')
    lines.append('\t// COSMETIC FORMES')
    lines.append('\t// Inherit all data from their base species (see sim/dex-species.ts)')
    for fid, name, base_species, forme in names.cosmetic_forme_entries():
        lines.append(f'\t{fid}: {{')
        lines.append('\t\tisCosmeticForme: true,')
        lines.append(f'\t\tname: "{name}",')
        lines.append(f'\t\tbaseSpecies: "{base_species}",')
        lines.append(f'\t\tforme: "{forme}",')
        lines.append('\t},')
    lines.append('};')
    return '\n'.join(lines) + '\n'


def read_mod_pokedex(path):
    """{species id: {'stats'/'types'/'abilities': ...}} of the current mod file."""
    if not os.path.exists(path):
        return {}
    lines = showdown.read_text(path).split('\n')
    result = {}
    for key, entry in showdown.find_entries(lines, path).items():
        props = showdown.find_props(lines, entry)
        info = {}
        if 'baseStats' in props:
            info['stats'] = showdown.parse_stats(props['baseStats'][1])
        if 'types' in props:
            info['types'] = showdown.parse_string_list(props['types'][1])
        if 'abilities' in props:
            info['abilities'] = showdown.parse_ability_map(props['abilities'][1])
        result[key] = info
    return result


def diff(old, source, ability_names, base_abilities, warnings, report):
    """Fill the species part of the report by comparing the old mod file to the new data."""
    cosmetic_ids = {fid for fid, _n, _b, _f in names.cosmetic_forme_entries()}
    new_ids = set(source.order) | set(names.NEW_SPECIES) | cosmetic_ids
    report.species_removed = sorted(key for key in old if key not in new_ids)
    for sid in source.order:
        species = source.species[sid]
        record = old.get(sid)
        if record is None:
            report.species_added.append(sid)
            continue
        old_stats = record.get('stats')
        if old_stats is not None:
            for stat in ('hp', 'atk', 'def', 'spa', 'spd', 'spe'):
                if old_stats.get(stat) != species.stats[stat]:
                    report.stats_changes.append((sid, stat, old_stats.get(stat), species.stats[stat]))
        old_types = record.get('types')
        if old_types is not None and old_types != species.types:
            report.type_changes.append((sid, old_types, species.types))
        old_abilities = record.get('abilities')
        slots = _ability_slots(species, ability_names, base_abilities, warnings)
        if old_abilities is not None and old_abilities != slots:
            report.ability_changes.append((sid, old_abilities, slots))
    for fid in sorted(cosmetic_ids | set(names.NEW_SPECIES)):
        if fid not in old:
            report.species_added.append(fid)