"""Render the per-version markdown changelog."""

import datetime
import os
import re

STAT_LABELS = (
    ('hp', 'HP'), ('atk', 'Atk'), ('def', 'Def'),
    ('spa', 'SpA'), ('spd', 'SpD'), ('spe', 'Spe'),
)


def _species_name(base_dex, sid):
    info = base_dex.get(sid)
    return info['name'] if info and info.get('name') else sid


def _flags(flags):
    return ','.join(flags)


def _abilities(slots):
    return ', '.join(f'{key}: {slots[key]}' for key in ('0', '1', 'H') if key in slots)


def _previous_version(changelog_dir, version):
    if not os.path.isdir(changelog_dir):
        return None
    versions = []
    for name in os.listdir(changelog_dir):
        if name.endswith('.md') and name[:-3] != version:
            versions.append(name[:-3])
    if not versions:
        return None

    def key(text):
        return [int(part) if part.isdigit() else part for part in re.split(r'[.\-]', text)]

    return sorted(versions, key=key)[-1]


def _table(out, headers, rows):
    out.append('| ' + ' | '.join(headers) + ' |')
    out.append('|' + '|'.join('---' for _ in headers) + '|')
    for row in rows:
        out.append('| ' + ' | '.join(str(cell) for cell in row) + ' |')
    out.append('')


def render(report, base_dex, version, changelog_dir, date=None):
    date = date or datetime.date.today().isoformat()
    previous = _previous_version(changelog_dir, version)
    out = [f'# Polished Crystal {version} data update', '']
    out.append(f'Generated {date} from `{os.path.basename(report.polished_dir)}` '
               f'for `data/mods/polishedcrystal`.')
    if previous:
        out.append(f'Diffed against the previous update in `{previous}.md`.')
    else:
        out.append('Diffed against the mod data as it was before this run.')
    out.append('')

    out.append('## Summary')
    out.append('')
    out.append(f'- Species: {len(report.stats_changes)} stat changes, '
               f'{len(report.type_changes)} type changes, '
               f'{len(report.ability_changes)} ability changes, '
               f'{len(report.species_added)} added, {len(report.species_removed)} removed')
    out.append(f'- Moves: {len(report.move_changes)} field updates, '
               f'{len(report.move_overrides_removed)} overrides dropped, '
               f'{len(report.move_promoted)} promoted from the unchanged list, '
               f'{len(report.stubs_added)} moves added, {len(report.stubs_removed)} removed, '
               f'{len(report.move_manual)} left for manual review')
    out.append(f'- Learnsets: {len(report.learnset_changes)} species changed')
    if report.warnings:
        out.append(f'- Warnings: {len(report.warnings)}')
    out.append('')

    _render_species(out, report, base_dex)
    _render_moves(out, report)
    _render_learnsets(out, report)
    _render_warnings(out, report)
    return '\n'.join(out).rstrip('\n') + '\n'


def _render_species(out, report, base_dex):
    out.append('## Species')
    out.append('')
    if report.species_added:
        out.append('Added: ' + ', '.join(f'`{sid}`' for sid in report.species_added))
        out.append('')
    if report.species_removed:
        out.append('Removed: ' + ', '.join(f'`{sid}`' for sid in report.species_removed))
        out.append('')
    if report.stats_changes:
        labels = dict(STAT_LABELS)
        out.append('### Base stats')
        out.append('')
        _table(out, ('Species', 'Stat', 'Old', 'New'), [
            (_species_name(base_dex, sid), labels[stat], old, new)
            for sid, stat, old, new in report.stats_changes])
    if report.type_changes:
        out.append('### Types')
        out.append('')
        _table(out, ('Species', 'Old', 'New'), [
            (_species_name(base_dex, sid), ' / '.join(old), ' / '.join(new))
            for sid, old, new in report.type_changes])
    if report.ability_changes:
        out.append('### Abilities')
        out.append('')
        _table(out, ('Species', 'Old', 'New'), [
            (_species_name(base_dex, sid), _abilities(old), _abilities(new))
            for sid, old, new in report.ability_changes])


def _render_moves(out, report):
    out.append('## Moves')
    out.append('')
    if report.move_changes:
        out.append('### Data changes')
        out.append('')
        rows = []
        for move, field, old, new, _old_source in report.move_changes:
            before = 'inherited' if old is None else f'{old} (override)'
            rows.append((f'`{move}`', field, before, new))
        _table(out, ('Move', 'Field', 'Before', 'After'), rows)
    if report.move_overrides_removed:
        out.append('### Overrides dropped (they match the base game again)')
        out.append('')
        _table(out, ('Move', 'Field', 'Was', 'Base value'), [
            (f'`{move}`', field, old, base)
            for move, field, old, base in report.move_overrides_removed])
    if report.move_promoted:
        out.append('### Moved from the unchanged list to the updated moves')
        out.append('')
        out.append(', '.join(f'`{move}`' for move in report.move_promoted))
        out.append('')
    if report.stubs_added or report.stubs_removed:
        out.append(f'- Available moves added: {", ".join(report.stubs_added) or "none"}')
        out.append(f'- Available moves removed: {", ".join(report.stubs_removed) or "none"}')
        out.append('')
    if report.move_manual:
        out.append('### Left for manual review')
        out.append('')
        _table(out, ('Move', 'Field', 'Showdown', 'Polished', 'Why'), [
            (f'`{move}`', field, base, polished, reason)
            for move, field, base, polished, reason in report.move_manual])
    if report.move_missing:
        out.append('### Polished moves without a Showdown move')
        out.append('')
        out.append(', '.join(f'`{move}`' for move in report.move_missing))
        out.append('')


def _render_learnsets(out, report):
    out.append('## Learnsets')
    out.append('')
    if not report.learnset_changes:
        out.append('No learnset changes.')
        out.append('')
        return
    for sid in sorted(report.learnset_changes):
        changes = report.learnset_changes[sid]
        out.append(f'### {sid}')
        out.append('')
        for move, flags in changes['added']:
            out.append(f'- + `{move}` [{_flags(flags)}]')
        for move, flags in changes['removed']:
            out.append(f'- - `{move}` [{_flags(flags)}]')
        for move, old, new in changes['changed']:
            out.append(f'- `{move}`: [{_flags(old)}] -> [{_flags(new)}]')
        if changes['reordered']:
            out.append('- (move order changed)')
        out.append('')


def _render_warnings(out, report):
    if not report.warnings:
        return
    out.append('## Warnings')
    out.append('')
    for warning in report.warnings:
        out.append(f'- {warning}')
    out.append('')
