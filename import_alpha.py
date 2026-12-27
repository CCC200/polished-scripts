import os, sys
from PIL import Image
import restore

# alternate sprite names a collection may use, mapped to the get_psname() output
ALIASES = {
    'magikarpcalico1': 'magikarpcalicoone',
    'magikarpcalico2': 'magikarpcalicotwo',
    'magikarpcalico3': 'magikarpcalicothree',
    'magikarpforehead1': 'magikarpforeheadone',
    'magikarpforehead2': 'magikarpforeheadtwo',
    'magikarpmask1': 'magikarpmaskone',
    'magikarpmask2': 'magikarpmasktwo',
    'pichuspiky': 'pichu-spikyeared',
    'pichuspikyeared': 'pichu-spikyeared',
    'dudunsparcethreesegment': 'dudunsparce-threesegment',
    'dudunsparcetwosegment': 'dudunsparce',
}

def collection_masks(image, width, height):
    # returns (mask, white) cropped to the centered frame, or None if the
    # collection sprite does not have its pixels inside that frame
    if image.size != (restore.CANVAS, restore.CANVAS):
        return None
    raw = image.tobytes()
    stride = restore.CANVAS * 4
    offset_x = (restore.CANVAS - width) // 2
    offset_y = (restore.CANVAS - height) // 2
    opaque_total = 0
    for y in range(restore.CANVAS):
        row = raw[y * stride:(y + 1) * stride]
        opaque_total += sum(1 for i in range(3, stride, 4) if row[i])
    mask = []
    white = []
    opaque = 0
    for y in range(height):
        row = raw[(offset_y + y) * stride:(offset_y + y + 1) * stride]
        mask_row = []
        white_row = []
        for x in range(width):
            index = (offset_x + x) * 4
            r, g, b, a = row[index], row[index + 1], row[index + 2], row[index + 3]
            mask_row.append(a > 0)
            white_row.append(a == 0 or (r, g, b) == (255, 255, 255))
            if a:
                opaque += 1
        mask.append(mask_row)
        white.append(white_row)
    if opaque != opaque_total:
        return None
    return mask, white

def import_kind(source_dir, collection_dir, kind, psnames, alpha_dir, manifest):
    counts = {'verified': 0, 'stale': 0, 'unmatched': 0, 'skipped': 0, 'kept': 0}
    stale = {}
    unmatched = []
    shiny_differ = []
    folder = os.path.join(collection_dir, kind)
    for file in sorted(os.listdir(folder)):
        if not file.endswith('.png'):
            continue
        name = file[:-4]
        mon = psnames.get(name) or psnames.get(ALIASES.get(name))
        if not mon:
            counts['unmatched'] += 1
            unmatched.append(name)
            continue
        art = restore.load_art(source_dir, mon, kind, 'normal', True)
        if art is None:
            counts['skipped'] += 1
            continue
        shades, _colors = art
        height, width = len(shades), len(shades[0])
        image = Image.open(os.path.join(folder, file)).convert('RGBA')
        result = collection_masks(image, width, height)
        if result is None:
            counts['skipped'] += 1
            print(f'{kind}/{file}: not a {restore.CANVAS}x{restore.CANVAS} centered sprite, skipping')
            continue
        mask, white = result
        # the white pixels of the old art are either transparent or opaque white
        art_white = [[cell == 3 for cell in row] for row in shades]
        status = 'verified' if white == art_white else 'stale'
        entry = manifest.get(f'{kind}/{mon}', {})
        if entry.get('status') == 'verified' and entry.get('sig') == restore.art_signature(shades):
            # already reviewed for this exact art, keep it
            counts['kept'] += 1
            continue
        restore.write_mask(restore.mask_path(alpha_dir, kind, mon), mask)
        manifest[f'{kind}/{mon}'] = {'sig': restore.art_signature(shades), 'status': status}
        counts[status] += 1
        if status == 'stale':
            diff = sum(1 for y in range(height) for x in range(width) if white[y][x] != art_white[y][x])
            stale[mon] = diff
        shiny = os.path.join(collection_dir, kind + '-shiny', file)
        if os.path.exists(shiny):
            alpha = Image.open(shiny).convert('RGBA')
            if alpha.size == image.size:
                shiny_mask, _white = collection_masks(alpha, width, height)
                if shiny_mask is not None and shiny_mask != mask:
                    shiny_differ.append(f'{kind}/{mon}')
    return counts, stale, unmatched, shiny_differ

def main(argv):
    if len(argv) < 3:
        print('Usage: python import_alpha.py /path/to/polishedcrystal /path/to/verified/sprites [-alpha DIR]')
        sys.exit(1)
    source_dir = argv[1] + '/gfx/pokemon/'
    collection_dir = argv[2]
    flags = restore.get_flags(argv)
    alpha_dir = flags['alpha_dir']
    manifest = restore.load_manifest(alpha_dir)
    psnames = {}
    for mon in sorted(next(os.walk(source_dir))[1]):
        psnames[restore.get_psname(mon)] = mon
    for kind in ('front', 'back'):
        counts, stale, unmatched, shiny_differ = import_kind(source_dir, collection_dir, kind, psnames, alpha_dir, manifest)
        print(f"{kind}: imported verified {counts['verified']}, stale {counts['stale']}, kept {counts['kept']}, unmatched {counts['unmatched']}, skipped {counts['skipped']}")
        if stale:
            print('  needs an alpha review (art changed since the mask was made):')
            for mon in sorted(stale):
                print(f'    {kind}/{mon} ({stale[mon]} px)')
        if unmatched:
            print('  no matching mon in the source: ' + ', '.join(unmatched))
        if shiny_differ:
            print('  normal and shiny masks differ in the collection, using the normal one: ' + ', '.join(shiny_differ))
    restore.save_manifest(alpha_dir, manifest)
    print(f'masks stored in {alpha_dir}/')

if __name__ == '__main__':
    main(sys.argv)
