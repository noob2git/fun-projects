#!/usr/bin/env python3
"""
rain_clouds_hscroll_direction.py

Terminal animation: rain + drifting layered clouds + horizontal bullet scroller.
Scroller supports Left->Right and Right->Left; toggle with 'd'.

Usage:
    python3 rain_clouds_hscroll_direction.py

Controls (no on-screen HUD):
    q       quit
    SPACE   pause/resume
    + / -   increase / decrease rain density
    ] / [   increase / decrease scroll speed (chars/sec)
    d       toggle scroll direction
"""

import curses
import random
import time
import math
import sys
from pathlib import Path

# -------------------- CONFIG --------------------
FPS = 20
INITIAL_RAIN_DENSITY = 0.06
MAX_DROPS = 1500
DROP_CHARS = ['|', '¦', 'I', 'i', '1', "'"]
CLOUD_PATTERNS = [
    ["      .--.      ",
     "   .-(    ).    ",
     "  (___.__)__)   "],
    ["   .--.    .--. ",
     " ( (  )  (  ) ) ",
     "  '--'    '--'  "],
    ["     .--.        ",
     "  .-(    )-.     ",
     " (___.__)__ )    "]
]
BULLETS_FILE = "bullets.txt"
MIN_RAIN_DENSITY = 0.01
MAX_RAIN_DENSITY = 0.25
DEFAULT_SCROLL_CPS = 10.0  # chars per second
SCROLL_SPEED_STEP = 1.0
# ------------------------------------------------

def clamp(a, lo, hi): return lo if a < lo else hi if a > hi else a

class Drop:
    def __init__(self, x, y, speed, ch, color_pair=2):
        self.x = int(x)
        self.y = float(y)
        self.speed = speed
        self.ch = ch
        self.color_pair = color_pair

class Cloud:
    def __init__(self, left, top, speed, pattern_idx, layer):
        self.left = float(left)
        self.top = int(top)
        self.speed = float(speed)
        self.pattern_idx = pattern_idx
        self.layer = layer

    def width(self):
        return len(CLOUD_PATTERNS[self.pattern_idx][0])

    def height(self):
        return len(CLOUD_PATTERNS[self.pattern_idx])

class HorizontalScroller:
    """
    Scroller that renders bullets one-by-one on a single row.
    direction: 'ltr' (left->right) or 'rtl' (right->left).
    Use reset_current(maxx) to initialize the starting x for current terminal width.
    """
    def __init__(self, lines, cps=DEFAULT_SCROLL_CPS, direction='ltr'):
        self.lines = lines[:] if lines else ["(no bullets found)"]
        self.idx = 0
        self.cps = cps
        self.direction = direction  # 'ltr' or 'rtl'
        self.x = None
        self.current = ""
        # caller should call reset_current(maxx) with actual width after creating
        self.reset_current(80)

    def reset_current(self, maxx):
        """Set current message and its starting x for the given screen width."""
        if not self.lines:
            self.current = "(no bullets found)"
        else:
            self.current = self.lines[self.idx % len(self.lines)]
        if self.direction == 'ltr':
            # start off-screen left
            self.x = -len(self.current)
        else:
            # start off-screen right
            self.x = maxx
        self.idx += 1

    def step(self, dt):
        """Advance position by cps * dt; sign depends on direction."""
        if self.direction == 'ltr':
            self.x += self.cps * dt
        else:
            self.x -= self.cps * dt

    def draw(self, stdscr, row, maxx, color_pair=5):
        """Draw current message at integer position floor(self.x)."""
        msg = self.current
        left = int(math.floor(self.x))
        for i, ch in enumerate(msg):
            px = left + i
            if px < 0 or px >= maxx:
                continue
            try:
                stdscr.addch(row, px, ch, curses.color_pair(color_pair))
            except curses.error:
                pass

    def finished_for_width(self, maxx):
        """Return True when the message has fully exited the visible area."""
        if self.direction == 'ltr':
            return self.x > maxx
        else:  # rtl
            return (self.x + len(self.current)) < 0

    def next(self, maxx):
        """Advance to next message and initialize it for screen width `maxx`."""
        self.reset_current(maxx)

# -------------------- Curses init --------------------
def init_colors():
    curses.start_color()
    curses.use_default_colors()
    try:
        curses.init_pair(1, curses.COLOR_GREEN, -1)   # rain trail
        curses.init_pair(2, curses.COLOR_CYAN, -1)    # rain head
        curses.init_pair(3, curses.COLOR_WHITE, -1)   # clouds
        curses.init_pair(4, curses.COLOR_BLUE, -1)    # splash / accents
        curses.init_pair(5, curses.COLOR_YELLOW, -1)  # scroller text
        curses.init_pair(6, curses.COLOR_MAGENTA, -1) # alt cloud shade
    except Exception:
        pass  # terminals may not support colors; drawing will still attempt gracefully

def draw_cloud(stdscr, cloud: Cloud, t, maxx):
    pattern = CLOUD_PATTERNS[cloud.pattern_idx]
    left = int(cloud.left)
    top_bob = int(math.sin(t/5.0 + cloud.left/7.0) * (0.5 + 0.3*cloud.layer))
    top = cloud.top + top_bob
    color = 3 if cloud.layer == 0 else 6
    for r, line in enumerate(pattern):
        px = left
        if px + len(line) < 0 or px >= maxx:
            continue
        try:
            stdscr.addstr(top + r, px, line, curses.color_pair(color))
        except curses.error:
            pass

# -------------------- Main --------------------
def main(stdscr):
    curses.curs_set(0)
    stdscr.nodelay(True)
    stdscr.leaveok(True)
    init_colors()

    # Load bullets file (one bullet per line)
    bullets_path = Path(BULLETS_FILE)
    if bullets_path.exists():
        try:
            with bullets_path.open('r', encoding='utf-8') as f:
                bullets = [line.strip() for line in f if line.strip()]
        except Exception:
            bullets = ["(error reading bullets file)"]
    else:
        bullets = [
            "Example bullets:",
            "Monitor RSSI, retries, and throughput",
            "Aggregate per-minute features",
            "Store raw pcap archives to S3",
            "Train nightly and validate with labels"
        ]

    # scroller: default direction LTR; we'll reset with actual width below
    scroller = HorizontalScroller(bullets, cps=DEFAULT_SCROLL_CPS, direction='ltr')

    # initial layout
    maxy, maxx = stdscr.getmaxyx()
    scroller.reset_current(maxx)

    # clouds
    clouds = []
    for i in range(4):
        pat = random.randrange(0, len(CLOUD_PATTERNS))
        left = random.uniform(0, maxx)
        top = random.randint(0, max(1, maxy//7))
        speed = random.uniform(0.02, 0.25) * (0.7 + 0.6*(i%2))
        layer = i % 2
        clouds.append(Cloud(left, top, speed, pat, layer))

    # drops
    drops = []
    rain_density = INITIAL_RAIN_DENSITY
    target_drops = min(MAX_DROPS, int(maxx * rain_density * (maxy / 12)))
    for _ in range(max(10, target_drops // 3)):
        x = random.randrange(0, maxx)
        y = random.uniform(0, maxy)
        speed = random.uniform(6, 22) / FPS
        ch = random.choice(DROP_CHARS)
        drops.append(Drop(x, y, speed, ch))

    paused = False
    last = time.time()
    t0 = last

    try:
        while True:
            now = time.time()
            dt = now - last
            last = now
            t = now - t0

            maxy, maxx = stdscr.getmaxyx()
            stdscr.erase()

            # clouds update & draw
            for cloud in clouds:
                cloud.left += cloud.speed
                # wrap around
                if cloud.left > maxx + cloud.width():
                    cloud.left = -cloud.width() - random.uniform(0, maxx/6)
                    cloud.top = random.randint(0, max(1, maxy//7))
                    cloud.speed = random.uniform(0.02, 0.25)
                draw_cloud(stdscr, cloud, t, maxx)

            # spawn/update drops
            target_drops = min(MAX_DROPS, int(maxx * rain_density * (maxy / 12)))
            while len(drops) < target_drops:
                drops.append(Drop(random.randrange(0, maxx), -random.uniform(0, maxy/4),
                                  random.uniform(6, 22)/FPS, random.choice(DROP_CHARS)))
            new_drops = []
            for d in drops:
                if not paused:
                    d.y += d.speed
                    if random.random() < 0.02:
                        d.x += random.choice([-1, 0, 1])
                    if random.random() < 0.002:
                        d.speed *= random.uniform(1.0, 1.6)
                if d.y >= maxy - 2:
                    # splash one row above the scroller
                    try:
                        stdscr.addch(maxy - 3, clamp(int(d.x), 0, maxx-1), '.', curses.color_pair(4))
                    except curses.error:
                        pass
                    if random.random() < 0.9:
                        d.y = -random.uniform(0, maxy/6)
                        d.x = random.randrange(0, maxx)
                        d.speed = random.uniform(6, 22)/FPS
                        d.ch = random.choice(DROP_CHARS)
                        new_drops.append(d)
                else:
                    x = clamp(int(d.x), 0, maxx - 1)
                    y = clamp(int(d.y), 0, maxy - 1)
                    try:
                        stdscr.addch(y, x, d.ch, curses.color_pair(2))
                    except curses.error:
                        pass
                    if y-1 >= 0:
                        try:
                            stdscr.addch(y-1, x, '|', curses.color_pair(1))
                        except curses.error:
                            pass
                    new_drops.append(d)
            drops = new_drops

            # scroller update & draw (bottom row)
            if not paused:
                scroller.step(dt)
            # if message fully exited, advance to next and initialize with current width
            if scroller.finished_for_width(maxx):
                scroller.next(maxx)
            bottom_row = maxy - 2
            scroller.draw(stdscr, bottom_row, maxx, color_pair=5)

            stdscr.refresh()

            # input handling (no on-screen hints)
            c = stdscr.getch()
            if c != -1:
                if c in (ord('q'), ord('Q')):
                    break
                elif c == ord(' '):
                    paused = not paused
                elif c == ord('+'):
                    rain_density = clamp(rain_density + 0.01, MIN_RAIN_DENSITY, MAX_RAIN_DENSITY)
                elif c == ord('-'):
                    rain_density = clamp(rain_density - 0.01, MIN_RAIN_DENSITY, MAX_RAIN_DENSITY)
                elif c == ord(']'):
                    scroller.cps = clamp(scroller.cps + SCROLL_SPEED_STEP, 0.5, 200.0)
                elif c == ord('['):
                    scroller.cps = clamp(scroller.cps - SCROLL_SPEED_STEP, 0.5, 200.0)
                elif c in (ord('d'), ord('D')):
                    # toggle direction; restart current message from appropriate edge
                    scroller.direction = 'rtl' if scroller.direction == 'ltr' else 'ltr'
                    scroller.reset_current(maxx)
                elif c == curses.KEY_RESIZE:
                    # on resize re-init current message start position so it enters from the right edge for RTL or left for LTR
                    maxy, maxx = stdscr.getmaxyx()
                    scroller.reset_current(maxx)

            # frame pacing
            elapsed = time.time() - now
            to_sleep = max(0, (1.0 / FPS) - elapsed)
            time.sleep(to_sleep)

    except KeyboardInterrupt:
        pass
    finally:
        curses.curs_set(1)

if __name__ == "__main__":
    try:
        curses.wrapper(main)
    except Exception as e:
        print("Animation error:", e, file=sys.stderr)
        raise
