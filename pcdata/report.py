"""The diff report produced by an update run."""


class Report:
    def __init__(self):
        self.version = ''
        self.polished_dir = ''
        self.mod_dir = ''
        self.warnings = []

        # species
        self.species_added = []
        self.species_removed = []
        self.stats_changes = []     # (species, stat, old, new)
        self.type_changes = []      # (species, old types, new types)
        self.ability_changes = []   # (species, old slots, new slots)

        # moves
        self.move_changes = []          # (move, field, old text, new text, old source)
        self.move_overrides_removed = []  # (move, field, old override, base value)
        self.move_manual = []           # (move, field, base value, polished value, reason)
        self.move_missing = []          # polished moves without a Showdown move
        self.move_promoted = []         # stubs moved to the updated section
        self.stubs_added = []
        self.stubs_removed = []

        # learnsets
        self.learnset_changes = {}      # species -> {'added': [...], 'removed': [...], 'changed': [...]}

    def learnset_change(self, species, kind, detail):
        entry = self.learnset_changes.setdefault(
            species, {'added': [], 'removed': [], 'changed': [], 'reordered': []})
        entry[kind].append(detail)

    @property
    def changed(self):
        return bool(
            self.species_added or self.species_removed or self.stats_changes or
            self.type_changes or self.ability_changes or self.move_changes or
            self.move_overrides_removed or self.move_promoted or self.stubs_added or
            self.stubs_removed or self.learnset_changes)

    def to_dict(self):
        return {
            'version': self.version,
            'polished': self.polished_dir,
            'mod': self.mod_dir,
            'species': {
                'added': self.species_added,
                'removed': self.species_removed,
                'stats': self.stats_changes,
                'types': self.type_changes,
                'abilities': self.ability_changes,
            },
            'moves': {
                'changes': self.move_changes,
                'overrides_removed': self.move_overrides_removed,
                'manual': self.move_manual,
                'missing': self.move_missing,
                'promoted': self.move_promoted,
                'stubs_added': self.stubs_added,
                'stubs_removed': self.stubs_removed,
            },
            'learnsets': self.learnset_changes,
            'warnings': self.warnings,
        }
