"""Polished Crystal -> Showdown naming conventions and hardcoded Polished quirks."""

import re


def to_id(text):
    """Showdown id: lowercase alphanumerics."""
    return re.sub(r'[^a-z0-9]', '', text.lower())


# --- species -----------------------------------------------------------------

_SPECIES_SUFFIXES = (
    ('_plain', ''),
    ('_galarian', 'galar'),
    ('_alolan', 'alola'),
    ('_hisuian', 'hisui'),
    ('_paldean', 'paldea'),
)

_SPECIES_FIXES = (
    ('paldeafire', 'paldeablaze'),
    ('paldeawater', 'paldeaaqua'),
    ('taurospaldea', 'taurospaldeacombat'),
)


def species_id(stem):
    """base_stats file stem ('arcanine_hisuian') -> Showdown species id ('arcaninehisui')."""
    if stem == 'egg':
        return None
    for suffix, replacement in _SPECIES_SUFFIXES:
        if suffix in stem:
            stem = stem.replace(suffix, replacement)
            break
    stem = stem.replace('_', '')
    for old, new in _SPECIES_FIXES:
        if old in stem:
            return stem.replace(old, new)
    return stem


# Species that exist in Polished but not in Showdown's base data. Their whole
# entry has to be written by hand; `props` are the lines that go before the
# generated stats/types/abilities.
NEW_SPECIES = {
    'mewtwoarmored': {
        'props': [
            'num: -2000,',
            'name: "Mewtwo-Armored",',
            'baseSpecies: "Mewtwo",',
            'forme: "Armored",',
            'heightm: 2.2,',
            'weightkg: 137,',
            'color: "Purple",',
            'eggGroups: ["Undiscovered"],',
            'tags: ["Restricted Legendary"],',
        ],
    },
}

# Non-cosmetic formes defined by NEW_SPECIES, listed on their base species.
OTHER_FORMES = {
    'mewtwo': ['Mewtwo-Armored'],
}

# Purely cosmetic formes: the base species lists them in `cosmeticFormes` and
# `formeOrder`, and each forme gets its own `isCosmeticForme` entry that
# inherits everything from its base species (see sim/dex-species.ts).
# (base species id, base species name, forme suffixes) in Pokedex order.
COSMETIC_FORMES = (
    ('arbok', 'Arbok', ('Kanto', 'Agatha', 'Ariana', 'Koga')),
    ('dudunsparce', 'Dudunsparce', ('Three-Segment',)),
    ('gyarados', 'Gyarados', ('Red',)),
    ('magikarp', 'Magikarp', (
        'Bubbles', 'Calico-One', 'Calico-Two', 'Calico-Three', 'Dapples',
        'Diamonds', 'Forehead-One', 'Forehead-Two', 'Mask-One', 'Mask-Two',
        'Orca', 'Patches', 'Raindrop', 'Saucy', 'Skelly', 'Stripe', 'Tiger',
        'Two-Tone', 'Zebra',
    )),
    ('pichu', 'Pichu', ('Spiky-eared',)),
    ('pikachu', 'Pikachu', ('Chu-Chu', 'Fly', 'Pika', 'Spark', 'Surf')),
)


def cosmetic_forme_entries():
    """Yield (id, name, baseSpecies, forme) for every cosmetic forme entry."""
    for _base_id, base_name, formes in COSMETIC_FORMES:
        for forme in formes:
            yield to_id(base_name) + to_id(forme), f'{base_name}-{forme}', base_name, forme


# --- moves -------------------------------------------------------------------

# Polished move constants whose Showdown move id differs.
MOVE_RENAMES = {
    'rocksmash': 'brickbreak',
    'furystrikes': 'furyswipes',
    'healinglight': 'moonlight',
    'psychicm': 'psychic',
    'dazzlingleam': 'dazzlinggleam',
    'disarmvoice': 'disarmingvoice',
    'hijumpkick': 'highjumpkick',
    'freshsnack': 'softboiled',
}

# Polished reuses one move slot for two moves; the species picks the name.
SPECIES_MOVE_RENAMES = {
    'freshsnack': {'miltank': 'milkdrink'},
}


def move_id(const, species=None):
    """Polished move constant ('PSYCHIC_M') -> Showdown move id ('psychic')."""
    raw = const.lower().replace('_', '')
    if species:
        renamed = SPECIES_MOVE_RENAMES.get(raw, {}).get(species)
        if renamed:
            return renamed
    return MOVE_RENAMES.get(raw, raw)


# --- types -------------------------------------------------------------------

UNKNOWN_TYPE = 'UNKNOWN_T'


def type_name(const):
    """Polished type constant -> Showdown type name, or None if it has no type."""
    if const == UNKNOWN_TYPE:
        return None
    return const.title()


# --- learnsets ---------------------------------------------------------------

# Polished's Hidden Power can roll the Fairy type, which Showdown models as a
# separate move. Species that learn the TM also learn the extra move.
EXTRA_TM_MOVES = {'HIDDEN_POWER': ('hiddenpowerfairy',)}

# Unique wild moves are level-up moves at level 1, except the Friday Lapras.
UNIQUE_MOVE_LEVELS = {'lapras': 25}
