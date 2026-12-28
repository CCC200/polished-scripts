import hashlib, json, os, re, sys, unicodedata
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

# --- items ---

# Showdown item ids that differ from the id of the Polished item name
ITEM_ALIASES = {
    'weakpolicy': 'weaknesspolicy',
    'safegoggles': 'safetygoggles',
    'protectpads': 'protectivepads',
    'heavyboots': 'heavydutyboots',
    'blundrpolicy': 'blunderpolicy',
    'punchinglove': 'punchingglove',
    # non-faithful build item names
    'guardstats': 'guardspec',
    'cakeofrage': 'ragecandybar',
    # special items are not Showdown items, but keep the names readable
    'dex': 'pokedex',
    'gear': 'pokegear',
}

# conditionals in the item data are resolved for the default non-faithful color build
ITEM_DEFINES = {
    'FAITHFUL': False,
    'MONOCHROME': False,
    'HGSS': False,
    'NOIR': False,
    'NO_RTC': False,
}

def to_id(text):
    # drop accents so e.g. "Poké Ball" becomes pokeball like Showdown's id
    text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9]', '', text.lower())

def strip_conditionals(lines):
    # resolve if/elif/else/endc blocks for ITEM_DEFINES
    out = []
    stack = []
    for line in lines:
        s = line.strip()
        m = re.match(r'^(if|elif)\s+(!?)DEF\((\w+)\)', s)
        if m:
            value = ITEM_DEFINES.get(m.group(3), False)
            take = not value if m.group(2) == '!' else value
            if m.group(1) == 'elif' and stack:
                branch = take and not stack[-1][1]
                stack[-1] = [branch, stack[-1][1] or branch]
            else:
                stack.append([take, take])
            continue
        if s.startswith('else') and stack:
            branch = not stack[-1][1]
            stack[-1] = [branch, True]
            continue
        if s.startswith('endc') and stack:
            stack.pop()
            continue
        if all(branch for branch, _taken in stack):
            out.append(line)
    return out

def read_item_palettes(path):
    # every pair of RGB lines is one palette, in the same order as read_palette()
    lines = strip_conditionals(open(path, 'r', encoding='utf-8').read().splitlines())
    palettes = []
    rgbs = []
    for line in lines:
        line = line.split(';')[0].strip()
        if not line.startswith('RGB'):
            continue
        rgbs.append(tuple(int(c, 10) * 8 for c in line[3:].split(',')))
        if len(rgbs) == 2:
            light, dark = rgbs
            palettes.append([(0, 0, 0), dark, light, (255, 255, 255)])
            rgbs = []
    if rgbs:
        print(f'warning: odd number of RGB lines in {path}')
    return palettes

def read_palette_labels(path):
    # comment line directly before each palette, used for the TM/HM type names
    lines = strip_conditionals(open(path, 'r', encoding='utf-8').read().splitlines())
    labels = []
    comment = None
    for line in lines:
        s = line.strip()
        if s.startswith(';'):
            comment = s.lstrip('; ').strip()
            continue
        s = s.split(';')[0].strip()
        if s.startswith('RGB'):
            if comment is not None:
                labels.append(comment)
                comment = None
    return labels

def read_name_list(path, label):
    lines = strip_conditionals(open(path, 'r', encoding='utf-8').read().splitlines())
    names = []
    started = False
    for line in lines:
        s = line.strip()
        if s.startswith(label + '::'):
            started = True
            continue
        if not started:
            continue
        if s.startswith('assert_list_length'):
            break
        m = re.match(r'^li\s+"([^"]*)"', s)
        if m:
            names.append(m.group(1))
    return names

def read_icon_labels(source_root):
    # gfx/items.asm: labels before an INCBIN all point at the same icon file
    path = os.path.join(source_root, 'gfx', 'items.asm')
    labels = {}
    pending = []
    for line in open(path, 'r', encoding='utf-8').read().splitlines():
        for label in re.findall(r'(\w+)::', line):
            pending.append(label)
        m = re.search(r'INCBIN\s+"gfx/items/([^"]+)\.2bpp', line)
        if m:
            for label in pending:
                labels[label] = m.group(1)
            pending = []
    return labels

def read_icon_tables(source_root):
    path = os.path.join(source_root, 'data', 'items', 'icon_pointers.asm')
    tables = {}
    name = None
    for line in open(path, 'r', encoding='utf-8').read().splitlines():
        s = line.split(';')[0].strip()
        m = re.match(r'^(\w+):$', s)
        if m:
            name = m.group(1)
            tables[name] = []
            continue
        m = re.match(r'^dba\s+(\w+)$', s)
        if m and name:
            tables[name].append(m.group(1))
    return tables

def read_exp_candy_palette(source_root):
    # ExpCandyIconPalette is defined inline in engine/gfx/color.asm
    path = os.path.join(source_root, 'engine', 'gfx', 'color.asm')
    started = False
    rgbs = []
    for line in open(path, 'r', encoding='utf-8').read().splitlines():
        s = line.split(';')[0].strip()
        if s == 'ExpCandyIconPalette:':
            started = True
            continue
        if not started:
            continue
        if s.startswith('RGB'):
            rgbs.append(tuple(int(c, 10) * 8 for c in s[3:].split(',')))
            if len(rgbs) == 2:
                light, dark = rgbs
                return [(0, 0, 0), dark, light, (255, 255, 255)]
        elif s and rgbs:
            break
    return None

def read_mod_item_ids(path):
    # top-level keys of the Items object in a Showdown mod's items.ts
    if os.path.isdir(path):
        path = os.path.join(path, 'items.ts')
    indent = None
    ids = []
    for line in open(path, 'r', encoding='utf-8').read().splitlines():
        if line.lstrip().startswith('//'):
            continue
        m = re.match(r'^(\s+)([a-z0-9]+):\s*\{', line)
        if not m:
            continue
        if indent is None:
            indent = m.group(1)
        if m.group(1) == indent:
            ids.append(m.group(2))
    return ids

def load_item_catalog(source_root):
    # returns [{'id': showdown id, 'name': source name, 'group': ..., 'icon': png stem, 'colors': palette}]
    items_dir = os.path.join(source_root, 'gfx', 'items')
    names_dir = os.path.join(source_root, 'data', 'items')
    labels = read_icon_labels(source_root)
    tables = read_icon_tables(source_root)

    item_names = read_name_list(os.path.join(names_dir, 'names.asm'), 'ItemNames')
    item_pals = read_item_palettes(os.path.join(items_dir, 'items.pal'))
    key_names = read_name_list(os.path.join(names_dir, 'key_names.asm'), 'KeyItemNames')
    key_pals = read_item_palettes(os.path.join(items_dir, 'key_items.pal'))
    candy_names = read_name_list(os.path.join(names_dir, 'exp_candy_names.asm'), 'ExpCandyNames')
    candy_pal = read_exp_candy_palette(source_root)
    special_names = read_name_list(os.path.join(names_dir, 'special_names.asm'), 'SpecialItemNames')
    special_pals = read_item_palettes(os.path.join(items_dir, 'special_items.pal'))
    apricorn_names = read_name_list(os.path.join(names_dir, 'apricorn_names.asm'), 'ApricornNames')
    apricorn_pals = read_item_palettes(os.path.join(items_dir, 'apricorns.pal'))
    wing_names = read_name_list(os.path.join(names_dir, 'wing_names.asm'), 'WingNames')
    wing_pals = read_item_palettes(os.path.join(items_dir, 'wings.pal'))
    tmhm_path = os.path.join(items_dir, 'tm_hm_types.pal')
    tmhm_pals = read_item_palettes(tmhm_path)
    tmhm_labels = read_palette_labels(tmhm_path)

    catalog = []

    def add(name, label, colors, group, item_id=None):
        icon = labels.get(label)
        if icon is None or icon == 'no_item' or colors is None:
            return
        raw_id = to_id(name) if item_id is None else item_id
        catalog.append({
            'id': ITEM_ALIASES.get(raw_id, raw_id),
            'name': name,
            'group': group,
            'icon': icon,
            'colors': colors,
        })

    # regular items: index 0 is Park Ball, whose pointer is NoItemIcon
    if len(item_names) == len(item_pals) == len(tables.get('ItemIconPointers', [])):
        add(item_names[0], 'ParkBallIcon', item_pals[0], 'item')
        for index in range(1, len(item_names)):
            add(item_names[index], tables['ItemIconPointers'][index], item_pals[index], 'item')
    else:
        print('items: names, palettes and icon pointers do not line up, skipping regular items')

    # key items: index 0 is Cancel/NoItemIcon
    if len(key_names) - 1 == len(key_pals) == len(tables.get('KeyItemIconPointers', [])) - 1:
        for index in range(1, len(key_names)):
            add(key_names[index], tables['KeyItemIconPointers'][index], key_pals[index - 1], 'key')
    else:
        print('items: key item names, palettes and icon pointers do not line up, skipping key items')

    # exp candies share one palette
    if len(candy_names) + 1 == len(tables.get('ExpCandyIconPointers', [])) and candy_pal is not None:
        for index, name in enumerate(candy_names):
            add(name, tables['ExpCandyIconPointers'][index + 1], candy_pal, 'candy')
    else:
        print('items: exp candy names, palette and icon pointers do not line up, skipping exp candies')

    # special items: Map/Radio/Expn cards have no icon; Pokegear has one palette
    # per player gender, use the first one (Chris) until variants are needed
    special_pointers = tables.get('SpecialItemIconPointers', [])
    if len(special_names) == len(special_pointers) and len(special_pals) >= len(special_names):
        for index, name in enumerate(special_names):
            palette_index = 4 if name == '#gear' else index
            add(name, special_pointers[index], special_pals[palette_index], 'special')
    else:
        print('items: special item names, palettes and icon pointers do not line up, skipping special items')

    if len(apricorn_names) == len(apricorn_pals):
        for index, name in enumerate(apricorn_names):
            add(name, 'ApricornIcon', apricorn_pals[index], 'apricorn')
    else:
        print('items: apricorn names and palettes do not line up, skipping apricorns')

    if len(wing_names) == len(wing_pals):
        for index, name in enumerate(wing_names):
            add(name, 'WingIcon', wing_pals[index], 'wing')
    else:
        print('items: wing names and palettes do not line up, skipping wings')

    # TM/HM share one icon that is colored by move type
    if len(tmhm_labels) == len(tmhm_pals):
        for index, label in enumerate(tmhm_labels):
            add('TM/HM ' + label, 'TMHMIcon', tmhm_pals[index], 'tmhm', 'tm_hm_' + to_id(label))
    else:
        print('items: TM/HM type palettes do not line up, skipping TM/HM')

    return catalog

def run_items(source_root, flags):
    catalog = load_item_catalog(source_root)
    if flags['mod']:
        mod_ids = read_mod_item_ids(flags['mod'])
        wanted = set(mod_ids)
        known = {entry['id'] for entry in catalog}
        unmatched = [item for item in mod_ids if item not in known]
        if unmatched:
            print('mod items with no matching polished item icon: ' + ', '.join(unmatched))
        catalog = [entry for entry in catalog if entry['id'] in wanted]
    catalog.sort(key=lambda entry: entry['id'])
    alpha_dir = flags['alpha_dir']
    manifest = load_manifest(alpha_dir)
    os.makedirs('sprites/items', exist_ok=True)
    counts = {'verified': 0, 'stale': 0, 'auto': 0}
    pending = []
    written = {}
    clashes = []
    icon_cache = {}
    for entry in catalog:
        icon = entry['icon']
        if icon not in icon_cache:
            path = os.path.join(source_root, 'gfx', 'items', icon + '.png')
            shades = to_shades(Image.open(path))
            mask, status = resolve_mask(manifest, alpha_dir, icon, 'items', shades)
            icon_cache[icon] = (shades, mask)
            counts[status] += 1
            if status != 'verified':
                pending.append(f'items/{icon}')
        if not flags['write_sprites']:
            continue
        shades, mask = icon_cache[icon]
        image = render_frame(shades, entry['colors'], mask)
        name = entry['id']
        key = f'items/{name}'
        if key in written and written[key] != entry['name']:
            if (entry['name'], written[key]) not in clashes:
                clashes.append((entry['name'], written[key]))
                print(f"name clash: {key} is written by {written[key]} and by {entry['name']}")
        written[key] = entry['name']
        image.save(f'sprites/items/{name}.png')
    if flags['write_sprites']:
        removed = []
        for file in sorted(os.listdir('sprites/items')):
            if not file.endswith('.png') or f'items/{file[:-4]}' not in written:
                os.remove(f'sprites/items/{file}')
                removed.append(file)
        if removed:
            print(f'removed {len(removed)} stale file(s) from sprites/items/: ' + ', '.join(removed))
    total = counts['verified'] + counts['stale'] + counts['auto']
    print(f"item icons: {len(catalog)} (masks verified {counts['verified']}, stale {counts['stale']}, auto {counts['auto']})")
    if pending:
        print(f'{len(pending)} item icon(s) need an alpha review, run alpha_editor.py -items to fix them:')
        for item in pending:
            print('  ' + item)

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
    flags = {'ps': False, 'canvas': CANVAS, 'alpha_dir': DEFAULT_ALPHA_DIR, 'write_sprites': True,
             'items': False, 'mod': None}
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
    if '-items' in argv:
        flags['items'] = True
        # an optional Showdown mod folder may directly follow -items
        index = argv.index('-items')
        if index + 1 < len(argv) and not argv[index + 1].startswith('-'):
            flags['mod'] = argv[index + 1]
    if '-mod' in argv:
        flags['mod'] = argv[argv.index('-mod') + 1]
    return flags

def main(argv):
    if len(argv) < 2:
        print('Point to polishedcrystal directory')
        sys.exit(1)
    flags = get_flags(argv)
    if flags['items']:
        run_items(argv[1], flags)
        return
    source_dir = argv[1] + '/gfx/pokemon/'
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
