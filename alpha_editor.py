import os, sys, tkinter as tk
from PIL import Image, ImageDraw, ImageTk
import restore

ZOOM_TARGET = 560
CHECKER = ((205, 205, 205), (160, 160, 160))
HELP = ('click: toggle white region    left drag: erase    right drag: restore\n'
        'a: auto mask    l: load stored mask    s: save + next    n/p: next/prev    q: quit')

class AlphaEditor:
    def __init__(self, root, source_dir, alpha_dir, review_all=False, items=False, source_root=None):
        self.root = root
        self.source_dir = source_dir
        self.source_root = source_root or source_dir
        self.alpha_dir = alpha_dir
        self.manifest = restore.load_manifest(alpha_dir)
        self.items = self.build_queue(review_all, items)
        self.index = 0
        self.current = None
        self.photo = None
        self.zoom = 1
        self.last = None
        self.moved = False

        self.canvas = tk.Canvas(root, width=ZOOM_TARGET, height=ZOOM_TARGET, highlightthickness=0)
        self.canvas.pack(side='top')
        self.status = tk.Label(root, anchor='w', font=('Consolas', 10))
        self.status.pack(side='top', fill='x')
        self.help = tk.Label(root, anchor='w', justify='left', font=('Consolas', 9), text=HELP)
        self.help.pack(side='top', fill='x')
        self.canvas.bind('<Button-1>', self.on_left_down)
        self.canvas.bind('<B1-Motion>', self.on_left_move)
        self.canvas.bind('<ButtonRelease-1>', self.on_left_up)
        self.canvas.bind('<Button-3>', self.on_right)
        self.canvas.bind('<B3-Motion>', self.on_right)
        for key in ('a', 'l', 's', 'n', 'p', 'q'):
            root.bind(key, self.on_key)
        root.bind('<Right>', lambda event: self.step(1))
        root.bind('<Left>', lambda event: self.step(-1))
        root.bind('<Escape>', lambda event: root.destroy())
        self.load_item()

    def build_queue(self, review_all, items_mode=False):
        if items_mode:
            return self.build_item_queue(review_all)
        # sprites without a reviewed mask for their current art come first
        items = []
        for mon in sorted(next(os.walk(self.source_dir))[1]):
            for kind in ('front', 'back'):
                art = restore.load_art(self.source_dir, mon, kind, 'normal', True)
                if art is None:
                    continue
                shades, colors = art
                status = restore.mask_status(self.manifest, self.alpha_dir, mon, kind, shades)
                if status != 'verified' or review_all:
                    items.append({'mon': mon, 'kind': kind, 'shades': shades, 'colors': colors, 'status': status})
        return items

    def build_item_queue(self, review_all):
        # item icons share art between items, so the queue is keyed by icon art
        queue = []
        seen = set()
        for entry in restore.load_item_catalog(self.source_root):
            icon = entry['icon']
            if icon in seen:
                continue
            seen.add(icon)
            path = os.path.join(self.source_root, 'gfx', 'items', icon + '.png')
            shades = restore.to_shades(Image.open(path))
            status = restore.mask_status(self.manifest, self.alpha_dir, icon, 'items', shades)
            if status != 'verified' or review_all:
                queue.append({'mon': icon, 'kind': 'items', 'shades': shades,
                              'colors': entry['colors'], 'status': status})
        return queue

    def load_item(self):
        self.canvas.delete('all')
        if not self.items:
            self.current = None
            self.status.config(text='all sprites have a verified alpha mask')
            return
        self.index %= len(self.items)
        item = self.items[self.index]
        mask, status = restore.resolve_mask(self.manifest, self.alpha_dir, item['mon'], item['kind'], item['shades'])
        item['mask'] = mask
        item['status'] = status
        self.current = item
        self.draw()

    def draw(self):
        item = self.current
        if item is None:
            return
        shades, mask = item['shades'], item['mask']
        height, width = len(shades), len(shades[0])
        self.zoom = max(1, ZOOM_TARGET // max(width, height))
        zoom = self.zoom
        checker = Image.new('RGB', (width * zoom, height * zoom))
        draw = ImageDraw.Draw(checker)
        for ty in range(height):
            for tx in range(width):
                color = CHECKER[(tx + ty) % 2]
                draw.rectangle([tx * zoom, ty * zoom, (tx + 1) * zoom - 1, (ty + 1) * zoom - 1], fill=color)
        frame = restore.render_frame(shades, item['colors'], mask)
        frame = frame.resize((width * zoom, height * zoom), Image.NEAREST)
        checker.paste(frame, (0, 0), frame)
        self.photo = ImageTk.PhotoImage(checker)
        self.canvas.delete('all')
        self.canvas.create_image(0, 0, anchor='nw', image=self.photo)
        pending = sum(1 for other in self.items if other['status'] != 'verified')
        self.status.config(text=f"{self.index + 1}/{len(self.items)}  {item['kind']}/{item['mon']}  "
                                f"{width}x{height}  mask: {item['status']}  pending: {pending}")
        self.root.title(f"Alpha Editor - {item['kind']}/{item['mon']}")

    def pixel(self, event):
        if self.current is None:
            return None
        x = event.x // self.zoom
        y = event.y // self.zoom
        if 0 <= y < len(self.current['shades']) and 0 <= x < len(self.current['shades'][0]):
            return x, y
        return None

    def on_left_down(self, event):
        self.last = self.pixel(event)
        self.moved = False

    def on_left_move(self, event):
        position = self.pixel(event)
        if position is None or self.last is None:
            return
        self.moved = True
        if self.paint(self.last, position, False):
            self.draw()
        self.last = position

    def on_left_up(self, event):
        position = self.pixel(event)
        if position is not None and not self.moved:
            self.toggle_region(*position)
            self.draw()
        self.last = None

    def on_right(self, event):
        position = self.pixel(event)
        if position is None:
            return
        if self.paint(self.last or position, position, True):
            self.draw()
        self.last = position

    def paint(self, start, end, value):
        # brush stroke between two pixels, only white pixels can change
        shades = self.current['shades']
        mask = self.current['mask']
        steps = max(abs(end[0] - start[0]), abs(end[1] - start[1]), 1)
        changed = False
        for step in range(steps + 1):
            x = round(start[0] + (end[0] - start[0]) * step / steps)
            y = round(start[1] + (end[1] - start[1]) * step / steps)
            if shades[y][x] == 3 and mask[y][x] != value:
                mask[y][x] = value
                changed = True
        return changed

    def toggle_region(self, x, y):
        # one click flips a whole white pocket instead of magic wanding each patch
        region = restore.white_component(self.current['shades'], x, y)
        if not region:
            return
        make_opaque = not self.current['mask'][y][x]
        for cx, cy in region:
            self.current['mask'][cy][cx] = make_opaque

    def save(self):
        item = self.current
        restore.store_mask(self.alpha_dir, self.manifest, item['mon'], item['kind'], item['shades'], item['mask'])
        item['status'] = 'verified'
        self.step(1)

    def load_stored(self):
        item = self.current
        path = restore.mask_path(self.alpha_dir, item['kind'], item['mon'])
        if not os.path.exists(path):
            return
        mask = restore.read_mask(path)
        if len(mask) == len(item['shades']) and len(mask[0]) == len(item['shades'][0]):
            item['mask'] = mask
            self.draw()

    def step(self, delta):
        if not self.items:
            return
        self.index = (self.index + delta) % len(self.items)
        self.load_item()

    def on_key(self, event):
        key = event.keysym.lower()
        if key == 'q':
            self.root.destroy()
        elif key == 'n':
            self.step(1)
        elif key == 'p':
            self.step(-1)
        elif key == 'a' and self.current:
            self.current['mask'] = restore.auto_mask(self.current['shades'])
            self.draw()
        elif key == 'l' and self.current:
            self.load_stored()
        elif key == 's' and self.current:
            self.save()

def main(argv):
    if len(argv) < 2:
        print('Usage: python alpha_editor.py /path/to/polishedcrystal [-alpha DIR] [-all] [-items]')
        sys.exit(1)
    source_root = argv[1]
    source_dir = source_root + '/gfx/pokemon/'
    flags = restore.get_flags(argv)
    root = tk.Tk()
    root.title('Alpha Editor')
    editor = AlphaEditor(root, source_dir, flags['alpha_dir'], '-all' in argv,
                         flags['items'], source_root)
    if not editor.items:
        root.destroy()
        print('all item icons have a verified alpha mask' if flags['items']
              else 'all sprites have a verified alpha mask')
        return
    noun = 'item icon' if flags['items'] else 'sprite'
    print(f'{len(editor.items)} {noun}(s) in the review queue')
    root.mainloop()

if __name__ == '__main__':
    main(sys.argv)