"""Update the Showdown Polished Crystal mod data from a Polished Crystal checkout."""

import argparse
import json
import os

from . import changelog, learnsets, moves, pokedex, report as report_mod, showdown, source


class SourceData:
    def __init__(self, species, order, moves_by_id, learnsets_by_species):
        self.species = species
        self.order = order
        self.moves = moves_by_id
        self.learnsets = learnsets_by_species


def _default_version(polished_dir):
    base = os.path.basename(os.path.normpath(polished_dir))
    prefix = 'polishedcrystal-'
    return base[len(prefix):] if base.startswith(prefix) else base


def _write(path, text, check):
    current = showdown.read_text(path) if os.path.exists(path) else None
    if current == text:
        return False
    if not check:
        showdown.write_text(path, text)
    return True


def _print_summary(report, written, check):
    print(f'Polished Crystal {report.version} -> {report.mod_dir}')
    print(f'  species   : {len(report.stats_changes)} stat, {len(report.type_changes)} type, '
          f'{len(report.ability_changes)} ability changes; '
          f'{len(report.species_added)} added, {len(report.species_removed)} removed')
    print(f'  moves     : {len(report.move_changes)} field updates, '
          f'{len(report.move_overrides_removed)} overrides dropped, '
          f'{len(report.move_promoted)} promoted, {len(report.stubs_added)} stubs added, '
          f'{len(report.stubs_removed)} removed, {len(report.move_manual)} manual review')
    print(f'  learnsets : {len(report.learnset_changes)} species changed')
    for warning in report.warnings:
        print(f'  warning   : {warning}')
    if written:
        prefix = 'would write' if check else 'wrote'
        for path in written:
            print(f'  {prefix}: {path}')
    elif not report.changed:
        print('  up to date')


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog='update.py',
        description='Sync the Showdown Polished Crystal mod data (pokedex.ts, moves.ts, '
                    'learnsets.ts, unique-moves.ts and the per-version changelog) with a '
                    'Polished Crystal checkout.')
    parser.add_argument('polished', help='Polished Crystal source directory (e.g. polishedcrystal-3.3.0)')
    parser.add_argument('mod', help='Showdown mod directory (data/mods/polishedcrystal)')
    parser.add_argument('--base', help="Showdown data directory (default: the mod directory's grandparent)")
    parser.add_argument('--check', action='store_true', help='report changes without writing anything')
    parser.add_argument('--only', help='comma separated subset of: dex,moves,learnsets,changelog')
    parser.add_argument('--no-changelog', action='store_true', help='skip the changelog')
    parser.add_argument('--changelog-dir', help='changelog folder (default: <mod>/changes)')
    parser.add_argument('--version', help='version label (default: from the polished directory name)')
    parser.add_argument('--json', help='write the machine readable report to this file')
    args = parser.parse_args(argv)

    polished_dir = os.path.abspath(args.polished)
    mod_dir = os.path.abspath(args.mod)
    base_dir = os.path.abspath(args.base) if args.base else os.path.dirname(os.path.dirname(mod_dir))
    only = set(args.only.split(',')) if args.only else {'dex', 'moves', 'learnsets', 'changelog'}
    if args.no_changelog:
        only.discard('changelog')
    unknown = only - {'dex', 'moves', 'learnsets', 'changelog'}
    if unknown:
        parser.error(f'unknown --only values: {", ".join(sorted(unknown))}')
    if not os.path.isdir(mod_dir):
        parser.error(f'mod directory not found: {mod_dir}')

    report = report_mod.Report()
    report.version = args.version or _default_version(polished_dir)
    report.polished_dir = polished_dir
    report.mod_dir = mod_dir

    # read everything up front so a parse error cannot leave half written files
    species, order = source.load_species(polished_dir)
    source_moves = source.load_moves(polished_dir)
    data = SourceData(species, order, source_moves, source.load_learnsets(polished_dir, species))
    ability_names = source.load_ability_names(polished_dir)
    base_dex = showdown.load_base_pokedex(base_dir)
    base_moves = showdown.load_base_moves(base_dir)
    base_abilities = showdown.load_base_abilities(base_dir)

    written = []
    if 'dex' in only:
        path = os.path.join(mod_dir, 'pokedex.ts')
        old = pokedex.read_mod_pokedex(path)
        pokedex.diff(old, data, ability_names, base_abilities, report.warnings, report)
        text = pokedex.render(data, base_dex, ability_names, base_abilities, report.warnings)
        if _write(path, text, args.check):
            written.append('pokedex.ts')
    if 'learnsets' in only:
        path = os.path.join(mod_dir, 'learnsets.ts')
        old = learnsets.read_mod_learnsets(path)
        learnsets.diff(old, data, report)
        if _write(path, learnsets.render_learnsets(data), args.check):
            written.append('learnsets.ts')
        path = os.path.join(mod_dir, 'unique-moves.ts')
        if _write(path, learnsets.render_unique_moves(data), args.check):
            written.append('unique-moves.ts')
    if 'moves' in only:
        learnset_moves = set()
        for learnset in data.learnsets.values():
            learnset_moves.update(learnset.moves)
        text = moves.sync(mod_dir, source_moves, base_moves, learnset_moves, report)
        if _write(os.path.join(mod_dir, 'moves.ts'), text, args.check):
            written.append('moves.ts')
    report.warnings = list(dict.fromkeys(report.warnings))
    if 'changelog' in only and report.changed:
        changelog_dir = (os.path.abspath(args.changelog_dir) if args.changelog_dir
                         else os.path.join(mod_dir, 'changes'))
        path = os.path.join(changelog_dir, report.version + '.md')
        text = changelog.render(report, base_dex, report.version, changelog_dir)
        if not args.check:
            os.makedirs(changelog_dir, exist_ok=True)
        if _write(path, text, args.check):
            written.append(path)
    if args.json:
        with open(args.json, 'w', encoding='utf-8') as f:
            json.dump(report.to_dict(), f, indent=2)
            f.write('\n')

    _print_summary(report, written, args.check)
    return 1 if args.check and written else 0