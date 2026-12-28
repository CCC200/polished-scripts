# Polished Scripts
A collection of tools for working with Polished Crystal data.

## restore
Restore colors to Pokemon Crystal decomp sprites - made specifically for Polished Crystal.

The *sprites* folder will then contain front and back sprites + shiny variants as
96x96 RGBA images with a transparent background. The frame is pasted 1:1 in the
center of the canvas, which is what Showdown expects.

### Alpha masks
The decomp art has no transparency: white is both the background and the brightest
color of the sprite. `restore.py` takes the alpha channel from a mask store in
`alpha/`:

* `alpha/front/<mon>.png`, `alpha/back/<mon>.png` - frame sized 1 bit masks (1 = opaque)
* `alpha/manifest.json` - the art version each mask was verified against

If there is no reviewed mask for a sprite, the background is guessed by flood filling
white from the outside of the (padded) frame. That handles gaps at the canvas edge,
but white areas fully enclosed by the sprite (a gap between a wing and a tail, for
example) stay opaque, so `restore.py` prints the sprites that still need a look.

### Workflow
1. Take over the masks from an existing verified set (e.g. the Showdown
   `sprites/polishedcrystal` folder). Masks are only imported when the white pixels
   of the sprite did not change:
   `python import_alpha.py /path/to/polishedcrystal /path/to/verified/sprites`
2. Review the rest in the Tkinter editor:
   `python alpha_editor.py /path/to/polishedcrystal`
   click toggles a whole white pocket, left drag erases, right drag restores,
   `a` resets to the automatic mask, `l` loads the stored mask, `s` saves the mask
   and moves on, `n`/`p` skip back and forth, `q` quits.
3. Build the sprites:
   `python restore.py /path/to/polishedcrystal -crop -ps -alpha alpha`
   `-nopad` keeps the original frame size, `-list` only reports pending sprites.

### Item icons
`-items` builds Showdown-compatible 24x24 item icons into `sprites/items/`:

* `python restore.py /path/to/polishedcrystal -items` - every item icon (regular
  and key items, exp candies, special items, apricorns, wings, and one
  `tm_hm_<type>.png` per move type).
* `python restore.py /path/to/polishedcrystal -items /path/to/data/mods/polishedcrystal`
  - only items whose id is a key in that mod's `items.ts` (a mod directory or the
  `items.ts` file itself; `-mod PATH` works too). Unmatched keys are reported.
  This is useful because key items and other items without an in-battle function
  are not in the Showdown mod.

Colors come from the `.pal` files in `gfx/items/`; icons shared by several items
(Potion, Antidote, vitamins, battle items, ...) are recolored per item. Background
removal uses the same alpha store, keyed by icon art: masks live in
`alpha/items/<icon>.png` and can be reviewed with
`python alpha_editor.py /path/to/polishedcrystal -items`. `-list` also works in
item mode.

## update
Sync the Showdown Polished Crystal mod with a Polished Crystal checkout. This
replaces the old `dex.py` and `learnset.py` scripts and also keeps move data and
the changelog in sync. The parsers live in `pcdata/`.

### Usage
`python3 update.py /path/to/polishedcrystal /path/to/data/mods/polishedcrystal`

Without options it runs the whole chain:

* `pokedex.ts` - base stats, types, abilities and the cosmetic formes (each forme
  gets an `isCosmeticForme` entry naming its base species and forme, and the base
  species lists it in `cosmeticFormes`/`formeOrder`). `// BST update`,
  `// Types update` and `// Abilities update` mark the fields that differ from
  the base game; `calcpatch.py` reads those markers.
* `learnsets.ts` and `unique-moves.ts` - level-up, TM/HM, egg and unique wild
  moves. Species are matched to their learnset and egg move tables through the
  pointer tables (`base_stats.asm` include order), so aliases like
  `raticate_alolan` -> `RaticatePlain` work.
* `moves.ts` - base power, accuracy, type, pp, category and priority are synced.
  Only those scalar fields are touched; callbacks, descriptions and comments are
  left alone. Overrides that match the base game again are dropped, and the
  `inherit: true` list of unchanged moves at the bottom is maintained
  automatically. Moves that set their own base power in the game code, and
  variable power moves, are reported instead of touched.
* `changes/<version>.md` - the diff against the mod data before the run, one
  file per Polished version.

### Options
* `--check` - report what would change and write nothing (exit code 1 if anything would change)
* `--only dex,moves,learnsets,changelog` - run part of the chain
* `--no-changelog`, `--changelog-dir DIR`
* `--base DIR` - Showdown's `data/` directory (default: two levels above the mod)
* `--json report.json` - also write the report as JSON

`calcpatch.py` still reads `pokedex.ts` from its working directory: copy the
mod's `pokedex.ts` (and Showdown's `pokedex-base.ts`) next to it to rebuild
`calc-patch.ts`.

The asm parsers understand the 3.2.x and 3.3.0 layouts (`db ... ; n BST` and the
`bst` macro, `if DEF(FAITHFUL)` blocks, `if !DEF(FAITHFUL)`, shared evo/attack
tables) and fail with a clear message instead of silently writing wrong data
when Polished changes its data layout again.
