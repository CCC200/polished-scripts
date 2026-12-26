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

## dex
Build showdown-compatible dex list from Polished data, including stats, types, abilities and formes.

## learnset
Build showdown-compatible move list + learnset data from polished.

### Usage
For each script, simply call it and point to the path of your Polished source directory:
`python3 [script].py /path/to/polishedcrystal`
