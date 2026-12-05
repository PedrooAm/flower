import math
import random
import sys
import numpy as np
import pygame

COLS, ROWS = 150, 56
FONT_SIZE = 11
FPS = 30
VH = 800.0
RAMP = " .'`^\",:;Il!i><~+_-?][}{1)(|\\/tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*#MW&8%B@$"
BG = (4, 6, 12)
PALETTE = [(190, 210, 255), (255, 70, 70), (70, 230, 110), (95, 115, 140), (255, 225, 130)]
MOON, ROSE, LEAF, GROUND, FIREFLY = 0, 1, 2, 3, 4
HUD_COLOR = (130, 140, 160)
HANDLE = ""

GOLDEN = math.radians(137.507764)
RMAX = 170.0
SQUASH_OPEN = 1.9
N_PETALS = 16
N_FLIES = 13
FALL_START = 30.0

AMBIENT = 0.3
DIFFUSE = 1.05
RIM = 0.25
LIFT = 22.0
CUP = 0.5

LEAVES = [
    dict(s0=0.27, side=1, angle=math.radians(30), length=190, width=36, sag=0.55, phase=0.0),
    dict(s0=0.50, side=-1, angle=math.radians(34), length=160, width=31, sag=0.5, phase=2.1),
]

LAYERS = [
    dict(k=1.00, lobes=8),
    dict(k=0.84, lobes=7),
    dict(k=0.68, lobes=6),
    dict(k=0.52, lobes=5),
    dict(k=0.36, lobes=4),
    dict(k=0.20, lobes=3),
]


def clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def lerp(a, b, t):
    return a + (b - a) * t


def ease_out_cubic(t):
    return 1 - (1 - t) ** 3


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def build_glyphs(font):
    return [[font.render(ch, True, color).convert_alpha() for ch in RAMP] for color in PALETTE]


class Canvas:
    def __init__(self, px, py):
        self.px = px
        self.py = py
        self.H = VH
        self.W = VH * (COLS * px) / (ROWS * py)
        self.cw = self.W / COLS
        self.ch = self.H / ROWS
        self.ground = self.H * 0.9
        self.stem_x = self.W * 0.42
        self.stem_top = self.H * 0.38
        self.span = self.ground - self.stem_top
        xs = (np.arange(COLS) + 0.5) * self.cw
        ys = (np.arange(ROWS) + 0.5) * self.ch
        self.X, self.Y = np.meshgrid(xs, ys)
        self.level = np.zeros((ROWS, COLS))
        self.height = np.zeros((ROWS, COLS))
        self.pal = np.zeros((ROWS, COLS), dtype=int)
        light = np.array([-0.5, -0.55, 0.67])
        self.light = light / np.linalg.norm(light)

    def clear(self):
        self.level[:] = 0
        self.height[:] = 0

    def set_light(self, fx, fy):
        lx = clamp(fx - 0.5, -0.75, 0.75) * 2
        ly = clamp(fy - 0.5, -0.75, 0.75) * 2
        vec = np.array([lx, ly, 0.8])
        self.light = vec / np.linalg.norm(vec)

    def paint(self, field, palette, height=None):
        mask = field > 0.04
        self.level[mask] = field[mask]
        self.pal[mask] = palette
        self.height[mask] = 0.0 if height is None else height[mask]

    def paint_under(self, field, palette):
        mask = (field > 0.04) & (self.level < field)
        self.level[mask] = field[mask]
        self.pal[mask] = palette

    def paint_window(self, r0, r1, c0, c1, field, palette, under, height=None):
        level = self.level[r0:r1, c0:c1]
        pal = self.pal[r0:r1, c0:c1]
        mask = field > 0.04
        if under:
            mask &= level < field
        level[mask] = field[mask]
        pal[mask] = palette
        if not under:
            win = self.height[r0:r1, c0:c1]
            win[mask] = 0.0 if height is None else height[mask]

    def shade(self):
        gy, gx = np.gradient(self.height, self.ch, self.cw)
        nz = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
        facing = (-gx * self.light[0] - gy * self.light[1] + self.light[2]) * nz
        diffuse = np.clip(facing, 0.0, 1.0)
        rim = (1.0 - nz) ** 2
        flat = AMBIENT + DIFFUSE * self.light[2]
        scale = (AMBIENT + DIFFUSE * diffuse + RIM * rim) / flat
        return np.clip(self.level * scale, 0.0, 1.0)

    def draw(self, screen, glyphs):
        level = self.shade()
        top = len(RAMP) - 1
        idx = np.clip((level * top).astype(int), 0, top)
        rows, cols = np.nonzero(idx)
        shades = idx[rows, cols].tolist()
        pals = self.pal[rows, cols].tolist()
        px, py = self.px, self.py
        screen.blits(
            [
                (glyphs[p][s], (c * px, r * py))
                for p, s, r, c in zip(pals, shades, rows.tolist(), cols.tolist())
            ],
            False,
        )
        return len(shades)


def blob(canvas, x, y, rx, ry, angle, intensity, palette, hard, under):
    reach = max(rx, ry) * 1.6
    c0 = max(int((x - reach) // canvas.cw), 0)
    c1 = min(int((x + reach) // canvas.cw) + 1, COLS)
    r0 = max(int((y - reach) // canvas.ch), 0)
    r1 = min(int((y + reach) // canvas.ch) + 1, ROWS)
    if c0 >= c1 or r0 >= r1:
        return

    dx = canvas.X[r0:r1, c0:c1] - x
    dy = canvas.Y[r0:r1, c0:c1] - y
    ca, sa = math.cos(angle), math.sin(angle)
    u = (dx * ca + dy * sa) / rx
    v = (-dx * sa + dy * ca) / ry
    d2 = u * u + v * v

    if hard:
        field = (1 - smoothstep(0.55, 1.0, np.sqrt(d2))) * intensity
        height = 16.0 * np.sqrt(np.clip(1.0 - d2, 0.0, 1.0))
    else:
        field = np.exp(-d2 * 1.6) * intensity
        height = None

    canvas.paint_window(r0, r1, c0, c1, field, palette, under, height)


class Petal:
    def __init__(self, index):
        self.release = FALL_START + index * 2.4
        self.vy = random.uniform(40, 62)
        self.amp = random.uniform(22, 48)
        self.freq = random.uniform(0.9, 1.6)
        self.phase = random.uniform(0, math.tau)
        self.spin = random.uniform(1.2, 2.4)
        self.born = False
        self.landed = False
        self.t0 = 0.0
        self.x0 = 0.0
        self.y0 = 0.0
        self.x = 0.0
        self.y = 0.0
        self.angle = 0.0
        self.flip = 0.0
        self.rest = 0.0

    def update(self, canvas, elapsed, head):
        if self.landed or elapsed < self.release:
            return

        if not self.born:
            if head is None:
                return
            hx, hy, R = head
            a = random.uniform(0, math.tau)
            self.x0 = hx + math.cos(a) * R * 0.8
            self.y0 = hy + math.sin(a) * R * 0.45
            self.t0 = elapsed
            self.born = True

        age = elapsed - self.t0
        self.x = self.x0 + self.amp * (math.sin(self.freq * age + self.phase) - math.sin(self.phase))
        self.y = self.y0 + self.vy * age
        self.angle = self.phase + 0.9 * math.sin(self.freq * age + self.phase)
        self.flip = self.spin * age

        if self.y >= canvas.ground - 6:
            self.y = canvas.ground - 6
            self.rest = self.angle * 0.3
            self.landed = True

    def draw(self, canvas):
        if not self.born:
            return
        if self.landed:
            blob(canvas, self.x, self.y, 18.0, 6.0, self.rest, 0.7, ROSE, True, False)
        else:
            squeeze = abs(math.cos(self.flip))
            blob(canvas, self.x, self.y, 18.0, 5.0 + 10.0 * squeeze, self.angle,
                 0.6 + 0.3 * squeeze, ROSE, True, False)


class Firefly:
    def __init__(self, canvas):
        self.bx = random.uniform(0.1, 0.9) * canvas.W
        self.by = random.uniform(0.3, 0.8) * canvas.H
        self.ax = random.uniform(80, 200)
        self.ay = random.uniform(30, 80)
        self.fx = random.uniform(0.15, 0.4)
        self.fy = random.uniform(0.2, 0.5)
        self.fb = random.uniform(0.8, 1.6)
        self.px = random.uniform(0, math.tau)
        self.py = random.uniform(0, math.tau)
        self.pb = random.uniform(0, math.tau)

    def draw(self, canvas, t, visibility):
        x = self.bx + self.ax * math.sin(self.fx * t + self.px)
        y = self.by + self.ay * math.sin(self.fy * t + self.py)
        blink = (0.5 + 0.5 * math.sin(self.fb * t + self.pb)) ** 2
        blob(canvas, x, y, 9.0, 9.0, 0.0, 0.8 * blink * visibility, FIREFLY, False, True)


def stem_cx(canvas, s, t):
    return canvas.stem_x + 24 * np.sin(s * 2.6) + 5 * math.sin(t * 0.9) * s ** 2


def moon(canvas, t):
    cx = canvas.W * 0.8
    cy = canvas.H * 0.2 + math.sin(t * 0.6) * 8
    radius = 85.0
    d = np.hypot(canvas.X - cx, canvas.Y - cy)
    texture = 0.75 + 0.25 * np.sin(canvas.X * 0.07 + 1.0) * np.sin(canvas.Y * 0.09 + 0.5)
    disc = (1 - smoothstep(radius - 4, radius, d)) * 0.45 * texture
    halo = np.exp(-(np.maximum(d - radius, 0) / 50) ** 2) * 0.1
    sphere = np.sqrt(np.maximum(radius * radius - d * d, 0.0))
    canvas.paint(np.where(d < radius, disc, halo), MOON, sphere)


def ground(canvas):
    d = canvas.Y - canvas.ground
    texture = 0.55 + 0.45 * np.sin(canvas.X * 0.22) * np.sin(canvas.X * 0.083 + 1.3)
    line = np.exp(-((d / 6.0) ** 2)) * texture * 0.35
    below = np.where(d > 0, 0.12 * np.exp(-d / 70.0), 0.0)
    canvas.paint(np.maximum(line, below), GROUND)


def stem(canvas, g, t):
    s = (canvas.ground - canvas.Y) / canvas.span
    cx = stem_cx(canvas, s, t)
    half = 13.0 - 4.0 * s
    across = canvas.X - cx
    side = 1 - smoothstep(half - 3.5, half + 0.5, np.abs(across))
    reached = smoothstep(0.0, 0.08, g - s)
    grounded = s > -0.03
    round_section = np.sqrt(np.maximum(half * half - across * across, 0.0))
    canvas.paint(side * reached * grounded * 0.5, LEAF, round_section)


def leaf(canvas, g, t, s0, side, angle, length, width, sag, phase):
    u = ease_out_cubic(clamp((g - s0 - 0.04) / 0.3))
    if u <= 0.001:
        return

    bx = stem_cx(canvas, s0, t)
    by = canvas.ground - s0 * canvas.span
    a = angle + 0.05 * math.sin(t * 1.1 + phase)
    ax, ay = side * math.cos(a), -math.sin(a)
    px, py = -ay, ax

    L = max(length * u, 2.0)
    dx = canvas.X - bx
    dy = canvas.Y - by
    along = dx * ax + dy * ay
    p = along / L
    pc = np.clip(p, 0.0, 1.0)

    dy_bent = dy - sag * pc ** 2 * L
    across = dx * px + dy_bent * py

    half = np.maximum(width * u * np.sin(np.pi * pc ** 0.8), 0.01)
    body = 1 - smoothstep(half - 3.0, half + 0.7, np.abs(across))
    vein = np.exp(-((across / 3.5) ** 2)) * 0.2
    shade = 0.45 + 0.3 * (1 - np.minimum(np.abs(across) / half, 1.0))

    inside = (p > 0) & (p < 1)
    field = np.where(inside, body * np.minimum(shade + vein, 0.75), 0.0)
    fold = np.where(inside, np.maximum(half - np.abs(across), 0.0) * 0.8, 0.0)
    canvas.paint(field, LEAF, fold)


def rose(canvas, g, t, rise, bloom):
    if rise < 0.02:
        return None

    tip_x = stem_cx(canvas, g, t)
    tip_y = canvas.ground - g * canvas.span
    squash = lerp(0.75, SQUASH_OPEN, ease_out_cubic(bloom))

    opens = [ease_out_cubic(clamp((bloom - j * 0.1) / 0.5)) for j in range(len(LAYERS))]
    radii = [RMAX * L["k"] * rise * (0.38 + 0.62 * o) for L, o in zip(LAYERS, opens)]
    size = radii[0] / RMAX

    hx = tip_x
    hy = tip_y - radii[0] / squash + 6

    dx = canvas.X - hx
    dy = (canvas.Y - hy) * squash
    r = np.hypot(dx, dy)
    th = np.arctan2(dy, dx)

    glow = np.exp(-(np.maximum(r - radii[0], 0) / 55.0) ** 2) * 0.22 * rise
    canvas.paint_under(glow, ROSE)

    cd = np.hypot(
        (canvas.X - hx) / (radii[0] * 0.6 + 1),
        (canvas.Y - (hy + radii[0] / squash * 0.8)) / (radii[0] * 0.28 / squash + 1),
    )
    canvas.paint((1 - smoothstep(0.8, 1.0, cd)) * 0.45, LEAF)

    for j, (spec, o, R) in enumerate(zip(LAYERS, opens, radii)):
        if R < 2.5:
            continue
        n = spec["lobes"]
        rot = j * GOLDEN
        amp = 0.05 + 0.15 * o

        lobe = np.abs(np.cos(n * (th - rot) / 2)) ** 0.7
        edge_r = np.maximum(R * (1 - amp + amp * lobe), 1.0)
        d = r / edge_r
        w = 5.0 / edge_r
        dd = np.minimum(d, 1.0)

        soft = 1 - smoothstep(1 - w, 1 + 0.2 * w, d)
        ramp = smoothstep(0.7, 1.0, d)
        body = 0.3 + 0.65 * ramp ** 1.3
        rim = np.exp(-(((1 - d) / 0.06) ** 2)) * 0.2

        relief = j * LIFT * size + R * (CUP * dd ** 1.5 + 0.12 * dd * np.cos(n * (th - rot)))
        canvas.paint(soft * np.clip(body + rim, 0.0, 0.98), ROSE, relief)

    return hx, hy, radii[0]


def draw_hud(screen, font, now, elapsed, opened, fallen, letters):
    w, h = screen.get_size()
    pulse = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(now * 4.0))
    label = font.render(f"t {elapsed:.2f}s", True, HUD_COLOR)
    lx = w - label.get_width() - 18
    screen.blit(label, (lx, 14))
    dot = (int(255 * pulse), int(70 * pulse), int(70 * pulse))
    pygame.draw.circle(screen, dot, (lx - 12, 14 + label.get_height() // 2), 4)

    lines = [
        HANDLE,
        f"petals open {opened}/{N_PETALS}    fallen {fallen}    fireflies {N_FLIES}",
        f"letters {letters:,}",
    ]
    lines = [text for text in lines if text]
    step = font.get_linesize() + 3
    y = h - step * len(lines) - 10
    for text in lines:
        screen.blit(font.render(text, True, HUD_COLOR), (18, y))
        y += step


def main():
    pygame.init()
    families = "menlo,consolas,couriernew,dejavusansmono,monospace"
    font = pygame.font.SysFont(families, FONT_SIZE)
    hud_font = pygame.font.SysFont(families, 13)
    px = font.size("M")[0]
    py = font.get_linesize()
    sw, sh = COLS * px, ROWS * py
    screen = pygame.display.set_mode((sw, sh))
    pygame.display.set_caption("ASCII Rose")
    clock = pygame.time.Clock()

    glyphs = build_glyphs(font)
    canvas = Canvas(px, py)
    flies = [Firefly(canvas) for _ in range(N_FLIES)]
    petals = [Petal(i) for i in range(N_PETALS)]
    start = pygame.time.get_ticks() / 1000

    while True:
        now = pygame.time.get_ticks() / 1000

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                pygame.quit()
                sys.exit()
            if event.type == pygame.KEYDOWN and event.key == pygame.K_SPACE:
                start = now
                petals = [Petal(i) for i in range(N_PETALS)]

        if pygame.mouse.get_focused():
            mx, my = pygame.mouse.get_pos()
            canvas.set_light(mx / sw, my / sh)

        elapsed = now - start
        g = ease_out_cubic(clamp((elapsed - 1.0) / 7.0))
        rise = ease_out_cubic(clamp((g - 0.45) / 0.5))
        bloom = clamp((elapsed - 6.5) / 7.0)
        fly_vis = clamp((elapsed - 2.0) / 4.0)

        canvas.clear()
        moon(canvas, now)
        ground(canvas)
        stem(canvas, g, now)
        for spec in LEAVES:
            leaf(canvas, g, now, **spec)
        head = rose(canvas, g, now, rise, bloom)

        for fly in flies:
            fly.draw(canvas, now, fly_vis)
        for petal in petals:
            petal.update(canvas, elapsed, head)
            petal.draw(canvas)

        fallen = sum(p.landed for p in petals)
        opened = min(N_PETALS, int(bloom * (N_PETALS + 3)))

        screen.fill(BG)
        letters = canvas.draw(screen, glyphs)
        draw_hud(screen, hud_font, now, elapsed, opened, fallen, letters)

        pygame.display.flip()
        clock.tick(FPS)


if __name__ == "__main__":
    main()