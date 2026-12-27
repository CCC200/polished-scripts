import hashlib, json, os, sys
from PIL import Image

# Showdown expects 96x96 sprites; the frame itself is pasted 1:1 in the center
CANVAS = 96
MON_EXCEPTIONS = ['unown', 'magikarp', 'arbok', 'pikachu', 'pichu', 'dudunsparce']
DEFAULT_ALPHA_DIR = 'alpha'
# names used by the hand-made showdown sprite set
SPRITE_NAMES = {
    'magikarpcalico1': 'magikarpcalicoone',
    'magikarpcalico2': 'magikarpcalicotwo',
    'magikarpcalico3': 'magikarpcalicothree',
    'magikarpforehead1': 'magikarpforeheadone',
    'magikarpforehead2': 'magikarpforeheadtwo',
    'magikarpmask1': 'magikarpmaskone',
    'magikarpmask2': 'magikarpmasktwo',
    'pichuspiky': 'pichu-spikyeared',
}

def get_psname(n):
    # forme parsing
    if '_plain' in n:
        n = n.replace('_plain', '')
    elif '_galarian' in n:
        n = n.replace('_galarian', '-galar')
    elif '_alolan' in n:
        n = n.replace('_alolan', '-alola')
    elif '_hisuian' in n:
        n = n.replace('_hisuian', '-hisui')
    elif '_paldean' in n:
        n = n.replace('_paldean', '-paldea')
    elif '_bloodmoon' in n:
        n = n.replace('_bloodmoon', '-bloodmoon')
    elif 'unown' in n:
        n = n.replace('_', '-')
    # remove underscore
    if '_' in n:
        n = n.replace('_', '')
    # hardcodes
    if n == 'arbokjohto':
        n = 'arbok'
    if n == 'tauros-paldea':
        n = 'tauros-paldeacombat'
    elif 'tauros-paldea' in n:
        n = n.replace('water', 'aqua').replace('fire', 'blaze')
    if n == 'dudunsparcetwosegment':
        n = 'dudunsparce'
    if n == 'dudunsparcethreesegment':
        n = 'dudunsparce-threesegment'
    # formes that are numbered in the source but spelled out in showdown
    n = SPRITE_NAMES.get(n, n)
    return n

# --- source art ---

def to_shades(im):
    # decomp sprites are greyscale with shade steps 0/85/170/255 -> shade indices 0-3
    im = im.convert('L')
    width, height = im.size
    raw = im.tobytes()
    if raw and max(raw) <= 3:
        lut = bytes(range(4)) + bytes([3] * 252)
    else:
        lut = bytes(min(3, round(v / 85)) for v in range(256))
    raw = raw.translate(lut)
    return [list(raw[y * width:(y + 1) * width]) for y in range(height)]

def read_palette(path):
    # .pal holds the two middle colors, shades map to black, dark, light, white
    palette = [[0, 0, 0], [255, 255, 255]]
    pal_file = open(path, 'r')
    content = pal_file.read()
    pal_file.close()
    for line in content.split('\n'):
        line = line.split(';')[0].lstrip()
        if line.startswith('RGB'):
            rgbs = [int(c, 10) * 8 for c in line[3:].split(',')]
            assert not len(rgbs) % 3
            while rgbs:
                rgb, rgbs = tuple(rgbs[:3]), rgbs[3:]
                rgb_val = []
                for x in rgb:
                    rgb_val.append(x)
                palette.insert(1, rgb_val)
    return [tuple(color) for color in palette]

def load_shades(source_dir, mon, kind, ps=False):
    # shade indices of the sprite frame, normal and shiny art is the same
    if mon == 'gyarados' or ps and mon == 'egg':
        # special cases, see below for gyara
        return None
    if mon.find('gyarados') > -1 and kind == 'back':
        # hardcoded backsprite for red & normal gyarados
        sprite_path = source_dir + 'gyarados/back.png'
    else:
        sprite_path = f'{source_dir}{mon}/{kind}.png'
    if not os.path.exists(sprite_path):
        return None
    sprite = Image.open(sprite_path)
    if kind == 'front':
        # fronts are vertical animation strips, the first frame is the sprite
        width = sprite.size[0]
        sprite = sprite.crop((0, 0, width, width))
    return to_shades(sprite)

def load_colors(source_dir, mon, kind, pal, ps=False):
    if mon == 'gyarados' or ps and mon == 'egg':
        return None
    # exception handling: formes use the standard palette of their base mon
    pal_dir = mon
    for exception in MON_EXCEPTIONS:
        if mon.find(exception) > -1:
            pal_dir = exception
    pal_path = f'{source_dir}{pal_dir}/{pal}.pal'
    if not os.path.exists(pal_path):
        print(f'No {pal} palette for {mon}, skipping')
        return None
    colors = read_palette(pal_path)
    if mon == 'growlithe_hisuian' and kind == 'back':
        # hardcoded shade swap for growlithe hisui back
        colors[1], colors[2] = colors[2], colors[1]
    return colors

def load_art(source_dir, mon, kind, pal, ps=False):
    # returns (shades, colors) or None when the sprite should be skipped
    shades = load_shades(source_dir, mon, kind, ps)
    if shades is None:
        return None
    colors = load_colors(source_dir, mon, kind, pal, ps)
    if colors is None:
        return None
    return shades, colors

# --- alpha masks ---

def art_signature(shades):
    flat = bytes(shade for row in shades for shade in row)
    size = f'{len(shades[0])}x{len(shades)}'.encode()
    return hashlib.sha1(flat + size).hexdigest()[:16]

def flood_background(shades):
    # white pixels connected to the outside of the frame (4-connected)
    # the frame is padded by one white pixel, so background patches that only
    # touch the canvas edge are still connected to the outside (the magic wand
    # problem when a sprite's leg or arm cuts the canvas edge)
    height, width = len(shades), len(shades[0])
    seen = [[False] * (width + 2) for _ in range(height + 2)]
    stack = [(0, 0)]
    seen[0][0] = True
    while stack:
        y, x = stack.pop()
        for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if not (0 <= ny < height + 2 and 0 <= nx < width + 2) or seen[ny][nx]:
                continue
            if ny == 0 or nx == 0 or ny == height + 1 or nx == width + 1:
                is_white = True
            else:
                is_white = shades[ny - 1][nx - 1] == 3
            if is_white:
                seen[ny][nx] = True
                stack.append((ny, nx))
    return [row[1:-1] for row in seen[1:-1]]

def auto_mask(shades):
    # anything that is not background is opaque; white pockets that are fully
    # enclosed by the sprite stay opaque, they cannot be told apart from white
    # details of the sprite itself without looking at it
    background = flood_background(shades)
    return [[not cell for cell in row] for row in background]

def white_component(shades, x, y):
    # 4-connected white region around (x, y), used by the alpha editor
    height, width = len(shades), len(shades[0])
    if not (0 <= x < width and 0 <= y < height) or shades[y][x] != 3:
        return []
    region = []
    seen = {(x, y)}
    stack = [(x, y)]
    while stack:
        cx, cy = stack.pop()
        region.append((cx, cy))
        for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
            if 0 <= nx < width and 0 <= ny < height and (nx, ny) not in seen and shades[ny][nx] == 3:
                seen.add((nx, ny))
                stack.append((nx, ny))
    return region

# --- mask store ---
# alpha/<kind>/<mon>.png is a frame-sized 1-bit mask (1 = opaque) and
# alpha/manifest.json records which art version it was verified against
# status: 'verified' = matches this art and was reviewed, 'stale' = made for
# another version of the art, anything else is flagged for review by the editor

def load_manifest(alpha_dir):
    path = os.path.join(alpha_dir, 'manifest.json')
    if not os.path.exists(path):
        return {}
    manifest_file = open(path, 'r')
    manifest = json.load(manifest_file)
    manifest_file.close()
    return manifest

def save_manifest(alpha_dir, manifest):
    os.makedirs(alpha_dir, exist_ok=True)
    manifest_file = open(os.path.join(alpha_dir, 'manifest.json'), 'w')
    json.dump(manifest, manifest_file, indent='\t', sort_keys=True)
    manifest_file.write('\n')
    manifest_file.close()

def mask_path(alpha_dir, kind, mon):
    return os.path.join(alpha_dir, kind, mon + '.png')

def read_mask(path):
    mask = Image.open(path).convert('L')
    width, height = mask.size
    raw = mask.tobytes()
    return [[raw[y * width + x] > 127 for x in range(width)] for y in range(height)]

def write_mask(path, mask):
    height, width = len(mask), len(mask[0])
    image = Image.new('1', (width, height))
    image.putdata([1 if cell else 0 for row in mask for cell in row])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    image.save(path)

def mask_status(manifest, alpha_dir, mon, kind, shades):
    path = mask_path(alpha_dir, kind, mon)
    if os.path.exists(path):
        width, height = Image.open(path).size
        if (height, width) == (len(shades), len(shades[0])):
            entry = manifest.get(f'{kind}/{mon}', {})
            if entry.get('status') == 'verified' and entry.get('sig') == art_signature(shades):
                return 'verified'
            return 'stale'
    return 'auto'

def resolve_mask(manifest, alpha_dir, mon, kind, shades):
    status = mask_status(manifest, alpha_dir, mon, kind, shades)
    if status == 'auto':
        return auto_mask(shades), status
    return read_mask(mask_path(alpha_dir, kind, mon)), status

def store_mask(alpha_dir, manifest, mon, kind, shades, mask):
    # save a reviewed mask and mark it verified for this exact art
    write_mask(mask_path(alpha_dir, kind, mon), mask)
    manifest[f'{kind}/{mon}'] = {'sig': art_signature(shades), 'status': 'verified'}
    save_manifest(alpha_dir, manifest)

# --- output ---

def render_frame(shades, colors, mask):
    height, width = len(shades), len(shades[0])
    buf = bytearray()
    for y in range(height):
        for x in range(width):
            r, g, b = colors[shades[y][x]]
            buf += bytes((r, g, b, 255 if mask[y][x] else 0))
    return Image.frombytes('RGBA', (width, height), bytes(buf))

def place_on_canvas(image, canvas=CANVAS):
    # grow the canvas, the sprite itself keeps its size in the center
    width, height = image.size
    result = Image.new('RGBA', (canvas, canvas), (255, 255, 255, 0))
    result.paste(image, ((canvas - width) // 2, (canvas - height) // 2))
    return result

def get_flags(argv):
    flags = {'ps': False, 'canvas': CANVAS, 'alpha_dir': DEFAULT_ALPHA_DIR, 'write_sprites': True}
    if '-ps' in argv:
        # Showdown name formatting
        flags['ps'] = True
    if '-nopad' in argv:
        # keep the original frame size instead of a 96x96 canvas
        flags['canvas'] = 0
    if '-list' in argv:
        # only report which sprites still need an alpha review
        flags['write_sprites'] = False
    if '-alpha' in argv:
        flags['alpha_dir'] = argv[argv.index('-alpha') + 1]
    return flags

def main(argv):
    if len(argv) < 2:
        print('Point to polishedcrystal directory')
        sys.exit(1)
    source_dir = argv[1] + '/gfx/pokemon/'
    flags = get_flags(argv)
    alpha_dir = flags['alpha_dir']
    manifest = load_manifest(alpha_dir)
    mons = next(os.walk(source_dir))[1]
    for folder in ['sprites', 'sprites/front', 'sprites/front-shiny', 'sprites/back', 'sprites/back-shiny']:
        os.makedirs(folder, exist_ok=True)
    counts = {'verified': 0, 'stale': 0, 'auto': 0}
    pending = []
    written = {}
    clashes = []
    for mon in sorted(mons):
        for kind in ('front', 'back'):
            shades = load_shades(source_dir, mon, kind, flags['ps'])
            if shades is None:
                continue
            mask, status = resolve_mask(manifest, alpha_dir, mon, kind, shades)
            counts[status] += 1
            if status != 'verified':
                pending.append(f'{kind}/{mon}')
            if not flags['write_sprites']:
                continue
            for pal in ('normal', 'shiny'):
                colors = load_colors(source_dir, mon, kind, pal, flags['ps'])
                if colors is None:
                    continue
                image = render_frame(shades, colors, mask)
                if flags['canvas']:
                    image = place_on_canvas(image, flags['canvas'])
                name = get_psname(mon) if flags['ps'] else mon
                folder = kind + ('-shiny' if pal == 'shiny' else '')
                key = f'{folder}/{name}'
                if key in written and written[key] != mon and (mon, written[key]) not in clashes:
                    clashes.append((mon, written[key]))
                    print(f'name clash: {key} is written by {written[key]} and by {mon}')
                written[key] = mon
                image.save(f'sprites/{folder}/{name}.png')
    if flags['write_sprites']:
        removed = []
        for folder in ['front', 'front-shiny', 'back', 'back-shiny']:
            path = f'sprites/{folder}'
            for file in sorted(os.listdir(path)):
                if not file.endswith('.png') or f'{folder}/{file[:-4]}' in written:
                    continue
                os.remove(f'{path}/{file}')
                removed.append(f'{folder}/{file}')
        if removed:
            print(f'removed {len(removed)} stale file(s) from sprites/: ' + ', '.join(removed))
    total = counts['verified'] + counts['stale'] + counts['auto']
    print(f"sprites: {total} (masks verified {counts['verified']}, stale {counts['stale']}, auto {counts['auto']})")
    if pending:
        print(f'{len(pending)} sprite(s) need an alpha review, run alpha_editor.py to fix them:')
        for item in pending:
            print('  ' + item)

if __name__ == '__main__':
    main(sys.argv)
