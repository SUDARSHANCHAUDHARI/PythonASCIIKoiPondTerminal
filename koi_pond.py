#!/usr/bin/env python3
"""ASCII koi pond for the terminal (truecolor, no dependencies).

Run:       python3 koi_pond.py [--animal koi|butterfly|dragonfly|firefly] [--count N]
Snapshot:  python3 koi_pond.py --at 10 [same options]   (one plain-text frame)

Keys:  1-4 animal · F feed (koi) or startle · + / - how many · Space pause · R restart · Q/Esc quit
Mouse: click the pond: koi swim to the food, the other animals scatter.
Tip:   shrink the terminal font (Cmd -) for more detail; the pond scales to fit.

The simulation is a line-for-line port of the SIM-START ... SIM-END block in the three.js page
(ThreeJSASCIIKoiPond/index.html). Keep the two in step.
"""
import argparse
import math
import os
import re
import select
import shutil
import sys
import time

try:
    import termios
    import tty
except ImportError:  # non-POSIX: run without keyboard or mouse controls
    termios = tty = None

# ---------- simulation (port of the page's SIM block) ----------
TAU = math.tau
ANIMALS = ["koi", "butterfly", "dragonfly", "firefly"]
DEFAULT_COUNT = {"koi": 12, "butterfly": 16, "dragonfly": 10, "firefly": 70}
MAX_COUNT = {"koi": 30, "butterfly": 40, "dragonfly": 30, "firefly": 160}
KOI_PATTERNS = ["kohaku", "sanke", "showa", "ogon", "chagoi"]
WORLD_H = 80                     # the pond is 80 units tall; its width follows the terminal
EDGE = 8                         # animals turn back inside this margin
KOI_LEN, KOI_SEGS, KOI_SPEED, KOI_TURN = 12, 16, 6, 1.6
PELLET_RANGE, EAT_DIST, PELLET_LIFE, MAX_PELLETS = 28, 1.6, 15, 40
SCARE_RADIUS, SCARE_TIME = 30, 1.6
RIPPLE_LIFE, MAX_RIPPLES = 2.5, 16
M32 = 0xFFFFFFFF


def imul(a, b):
    return (a * b) & M32


class Rng:
    """mulberry32, bit for bit the same as the page's rng()."""

    def __init__(self, seed):
        self.a = seed & M32

    def __call__(self):
        self.a = (self.a + 0x6D2B79F5) & M32
        t = self.a
        t = imul(t ^ (t >> 15), t | 1)
        t ^= (t + imul(t ^ (t >> 7), t | 61)) & M32
        return ((t ^ (t >> 14)) & M32) / 4294967296

    def uniform(self, lo, hi):
        return lo + (hi - lo) * self()


def hash2(x, y):
    h = (imul(x & M32, 374761393) + imul(y & M32, 668265263)) & M32
    h = imul(h ^ (h >> 13), 1274126177)
    return ((h ^ (h >> 16)) & M32) / 4294967296


def vnoise(x, y):
    xi, yi = math.floor(x), math.floor(y)
    xf, yf = x - xi, y - yi
    u, v = xf * xf * (3 - 2 * xf), yf * yf * (3 - 2 * yf)
    a, b, c, d = hash2(xi, yi), hash2(xi + 1, yi), hash2(xi, yi + 1), hash2(xi + 1, yi + 1)
    return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v


def clamp(x, lo, hi):
    return min(hi, max(lo, x))


def wrap_angle(d):
    return (d + math.pi) % TAU - math.pi


def turn_toward(h, target, max_step):
    return h + clamp(wrap_angle(target - h), -max_step, max_step)


WHITE, RED, INK = (0.96, 0.94, 0.9), (0.92, 0.2, 0.08), (0.24, 0.24, 0.3)


def koi_colour(pattern, u, s, seed):
    """Koi colour at u (0 head .. 1 tail) and s (-1..1 across the back)."""
    n1 = vnoise(u * 4.2 + seed * 7.1, s * 1.3 + seed * 3.3)
    n2 = vnoise(u * 9.0 + seed * 2.7 + 40, s * 2.6 + seed)
    if pattern == "kohaku":
        return RED if n1 > 0.48 and u < 0.86 else WHITE
    if pattern == "sanke":
        return INK if n2 > 0.7 and u > 0.12 else (RED if n1 > 0.5 and u < 0.86 else WHITE)
    if pattern == "showa":
        return RED if n1 > 0.56 else (WHITE if n2 > 0.6 else INK)
    if pattern == "ogon":
        k = 0.8 + 0.2 * math.cos(s * 1.4)
        return (1.0 * k, 0.74 * k, 0.22 * k)
    k = 0.86 if (math.floor(u * KOI_SEGS * 1.5) + math.floor((s + 1) * 3)) % 2 else 1.0   # chagoi: bronze scales
    return (0.66 * k, 0.42 * k, 0.24 * k)


def body_width(u):
    return 0.55 + 0.45 * math.sqrt(u / 0.2) if u < 0.2 else 0.12 + 0.88 * (1 - (u - 0.2) / 0.8) ** 1.3


class Agent:
    pass


class Sim:
    pass


def make_sim(animal, count, aspect, seed=1):
    sim = Sim()
    sim.animal, sim.Wu, sim.Hu, sim.t = animal, WORLD_H * aspect, WORLD_H, 0.0
    sim.agents, sim.pellets, sim.ripples, sim.eaten = [], [], [], 0
    sim.r = Rng(seed * 101 + ANIMALS.index(animal))
    for i in range(count):
        sim.agents.append(spawn(sim, i))
    return sim


def spawn(sim, i):
    r = sim.r
    x, y = r.uniform(EDGE, sim.Wu - EDGE), r.uniform(EDGE, sim.Hu - EDGE)
    h, ph = r() * TAU, r() * TAU
    a = Agent()
    a.i, a.x, a.y, a.h, a.ph, a.vx, a.vy, a.scared, a.seed, a.boost = i, x, y, h, ph, 0.0, 0.0, 0.0, r() * 100, 1.0
    if sim.animal == "koi":
        a.pattern = KOI_PATTERNS[i % len(KOI_PATTERNS)]
        a.len = KOI_LEN * r.uniform(0.75, 1.15)
        a.speed = KOI_SPEED * r.uniform(0.8, 1.2)
        a.seg = [[x - math.cos(h) * a.len * k / (KOI_SEGS - 1), y - math.sin(h) * a.len * k / (KOI_SEGS - 1)]
                 for k in range(KOI_SEGS)]
        a.body = koi_template(a)
    elif sim.animal == "butterfly":
        a.kind, a.flap = i % 4, r() * TAU
        a.vx, a.vy = math.cos(h) * 4, math.sin(h) * 4
    elif sim.animal == "dragonfly":
        a.kind, a.mode, a.timer, a.tx, a.ty = i % 3, "hover", r.uniform(0.5, 2.5), x, y
    else:
        a.period, a.glow = r.uniform(1.8, 3.6), 0.0
    return a


def koi_template(a):
    """The pattern never changes, so the terminal works out each body dot's colour once (the page does it per frame)."""
    max_w, steps, out = a.len * 0.13, math.ceil(a.len / 0.4), []
    for j in range(steps + 1):
        u = j / steps
        w = max_w * body_width(u)
        s = -w
        while s <= w + 1e-6:
            c, sh = koi_colour(a.pattern, u, s / w, a.seed), 0.72 + 0.28 * (1 - (s / w) ** 2)
            out.append((u, s, (c[0] * sh, c[1] * sh, c[2] * sh)))
            s += 0.42
    return out


def nearest_pellet(a, pellets):
    best, bd = None, PELLET_RANGE
    for p in pellets:
        d = math.hypot(p["x"] - a.x, p["y"] - a.y)
        if d < bd:
            bd, best = d, p
    return best


def near_wall(a, sim):
    return a.x < EDGE or a.x > sim.Wu - EDGE or a.y < EDGE or a.y > sim.Hu - EDGE


def koi_desire(a, sim):
    """Where a koi wants to go: (heading, speed factor). A pellet in range wins, then the walls, then its course."""
    p = nearest_pellet(a, sim.pellets)
    if p:
        return math.atan2(p["y"] - a.y, p["x"] - a.x), 1.7
    if near_wall(a, sim):
        return math.atan2(sim.Hu / 2 - a.y, sim.Wu / 2 - a.x), 1.2
    return a.ph + 1.2 * math.sin(sim.t * 0.05 + a.seed) + 0.6 * math.sin(sim.t * 0.13 + a.seed * 2), 1


def wall_push(a, sim, gain, dt):
    if near_wall(a, sim):
        a.ph = turn_toward(a.ph, math.atan2(sim.Hu / 2 - a.y, sim.Wu / 2 - a.x), 1.5 * dt)
        return (sim.Wu / 2 - a.x) * gain, (sim.Hu / 2 - a.y) * gain
    return 0.0, 0.0


def step_koi(a, sim, dt):
    want, sp = koi_desire(a, sim)
    wall_push(a, sim, 0, dt)
    a.h = turn_toward(a.h, want, KOI_TURN * (1.6 if sp > 1.5 else 1) * dt)
    a.boost += (sp - a.boost) * min(1, dt * 2)
    wob = 0.28 * math.sin(sim.t * 3.2 * a.boost + a.ph)
    v = a.speed * a.boost
    a.x += math.cos(a.h + wob) * v * dt
    a.y += math.sin(a.h + wob) * v * dt
    gap = a.len / (KOI_SEGS - 1)
    a.seg[0][0], a.seg[0][1] = a.x, a.y
    for k in range(1, KOI_SEGS):
        p, q = a.seg[k - 1], a.seg[k]
        dx, dy = q[0] - p[0], q[1] - p[1]
        d = math.hypot(dx, dy) or 1
        q[0], q[1] = p[0] + dx / d * gap, p[1] + dy / d * gap
    for j in range(len(sim.pellets) - 1, -1, -1):
        p = sim.pellets[j]
        if math.hypot(p["x"] - a.x, p["y"] - a.y) < EAT_DIST:
            del sim.pellets[j]
            sim.eaten += 1
            add_ripple(sim, p["x"], p["y"])


def step_butterfly(a, sim, dt):
    a.scared = max(0.0, a.scared - dt)
    a.flap += (16 if a.scared > 0 else 8 + 2 * math.sin(a.ph)) * dt
    wh = a.ph + 1.6 * math.sin(sim.t * 0.3 + a.seed) + 0.8 * math.sin(sim.t * 0.9 + a.seed * 3)
    px, py = wall_push(a, sim, 0.4, dt)
    tvx, tvy = math.cos(wh) * 5 + px, math.sin(wh) * 5 + 1.5 * math.sin(a.flap) + py
    k = min(1, dt * (0.5 if a.scared > 0 else 1.5))
    a.vx += (tvx - a.vx) * k
    a.vy += (tvy - a.vy) * k
    a.x += a.vx * dt
    a.y += a.vy * dt
    a.h = math.atan2(a.vy, a.vx)


def step_dragonfly(a, sim, dt):
    a.scared = max(0.0, a.scared - dt)
    a.timer -= dt
    if a.mode == "hover":
        tvx, tvy = 1.5 * math.sin(sim.t * 2.3 + a.ph), 1.5 * math.cos(sim.t * 1.9 + a.ph)
        if a.timer <= 0:
            ang, dist = sim.r() * TAU, 10 + 15 * sim.r()
            a.tx = clamp(a.x + math.cos(ang) * dist, EDGE, sim.Wu - EDGE)
            a.ty = clamp(a.y + math.sin(ang) * dist, EDGE, sim.Hu - EDGE)
            a.mode, a.timer = "dart", 0.6
    else:
        dx, dy = a.tx - a.x, a.ty - a.y
        d = math.hypot(dx, dy)
        sp = min(40, d * 6) / (d or 1)
        tvx, tvy = dx * sp, dy * sp
        if a.timer <= 0 or d < 1:
            a.mode, a.timer = "hover", 0.8 + 1.8 * sim.r()
    a.vx += (tvx - a.vx) * min(1, dt * 8)
    a.vy += (tvy - a.vy) * min(1, dt * 8)
    a.x += a.vx * dt
    a.y += a.vy * dt
    if math.hypot(a.vx, a.vy) > 3:
        a.h = turn_toward(a.h, math.atan2(a.vy, a.vx), 10 * dt)


def step_firefly(a, sim, dt):
    a.scared = max(0.0, a.scared - dt)
    wh = a.ph + 2.0 * math.sin(sim.t * 0.2 + a.seed) + math.sin(sim.t * 0.7 + a.seed * 2)
    px, py = wall_push(a, sim, 0.3, dt)
    tvx, tvy = math.cos(wh) * 2 + px, math.sin(wh) * 2 + py
    k = min(1, dt * (0.6 if a.scared > 0 else 1.2))
    a.vx += (tvx - a.vx) * k
    a.vy += (tvy - a.vy) * k
    a.x += a.vx * dt
    a.y += a.vy * dt
    pulse = max(0.0, math.sin(TAU * sim.t / a.period + a.ph))
    a.glow = 1.0 if a.scared > 0 else pulse * pulse * pulse


STEP = {"koi": step_koi, "butterfly": step_butterfly, "dragonfly": step_dragonfly, "firefly": step_firefly}


def add_ripple(sim, x, y):
    sim.ripples.append({"x": x, "y": y, "age": 0.0})
    if len(sim.ripples) > MAX_RIPPLES:
        sim.ripples.pop(0)


def step_sim(sim, dt):
    sim.t += dt
    for p in sim.pellets:
        p["age"] += dt
        p["x"] += 0.3 * math.sin(sim.t * 0.7 + p["age"]) * dt
    sim.pellets = [p for p in sim.pellets if p["age"] < PELLET_LIFE]
    for w in sim.ripples:
        w["age"] += dt
    sim.ripples = [w for w in sim.ripples if w["age"] < RIPPLE_LIFE]
    step = STEP[sim.animal]
    for a in sim.agents:
        step(a, sim, dt)


def poke(sim, x, y):
    """A click at (x, y): koi get five pellets, every other animal close by flees."""
    add_ripple(sim, x, y)
    if sim.animal == "koi":
        for _ in range(5):
            px = x + (sim.r() - 0.5) * 3
            sim.pellets.append({"x": px, "y": y + (sim.r() - 0.5) * 3, "age": 0.0})
        while len(sim.pellets) > MAX_PELLETS:
            sim.pellets.pop(0)
        return "fed"
    n = 0
    for a in sim.agents:
        dx, dy = a.x - x, a.y - y
        d = math.hypot(dx, dy) or 0.01
        if d > SCARE_RADIUS:
            continue
        imp = 30 * (1 - d / SCARE_RADIUS) + 12
        a.vx += dx / d * imp
        a.vy += dy / d * imp
        a.scared = SCARE_TIME
        n += 1
        if sim.animal == "dragonfly":
            a.mode, a.timer = "dart", 0.6
            a.tx = clamp(a.x + dx / d * 25, EDGE, sim.Wu - EDGE)
            a.ty = clamp(a.y + dy / d * 25, EDGE, sim.Hu - EDGE)
    return "scattered %d" % n


# ---------- drawing as points: push(x, y, rgb, size, layer); 0 under the pads, 1 above, 2 soft additive glow ----------
BUTTERFLY_COLOURS = [
    ((0.2, 0.55, 1.0), (0.05, 0.12, 0.35)),   # morpho blue
    ((1.0, 0.55, 0.1), (0.16, 0.08, 0.04)),   # monarch orange
    ((0.95, 0.95, 0.9), (0.45, 0.45, 0.45)),  # cabbage white
    ((1.0, 0.88, 0.25), (0.6, 0.42, 0.1)),    # sulphur yellow
]
DRAGONFLY_COLOURS = [(0.2, 0.6, 1.0), (0.3, 0.9, 0.4), (0.95, 0.25, 0.2)]


def _wing():
    out, x = [], -1.7
    while x <= 1.6:
        y = 0.15
        while y <= 3.0:
            fore = ((x - 0.35) / 1.0) ** 2 + ((y - 1.45) / 1.4) ** 2
            hind = ((x + 0.6) / 0.8) ** 2 + ((y - 1.0) / 1.0) ** 2
            e = min(fore, hind)
            if e <= 1:
                out.append((x, y, e > 0.62))
            y += 0.3
        x += 0.3
    return out


WING = _wing()


def chain_at(seg, f):
    i = min(KOI_SEGS - 2, math.floor(f))
    k = f - i
    p, q = seg[i], seg[i + 1]
    dx, dy = p[0] - q[0], p[1] - q[1]
    d = math.hypot(dx, dy) or 1
    return p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k, dx / d, dy / d


def emit(sim, push):
    t = sim.t
    if sim.animal == "koi":
        for a in sim.agents:
            emit_koi(a, t, push)
        for p in sim.pellets:
            f = min(1, (PELLET_LIFE - p["age"]) / 3)
            push(p["x"], p["y"], (0.9 * f, 0.62 * f, 0.3 * f), 0.7, 1)
    elif sim.animal == "butterfly":
        for a in sim.agents:
            emit_butterfly(a, push)
    elif sim.animal == "dragonfly":
        for a in sim.agents:
            emit_dragonfly(a, t, push)
    else:
        for a in sim.agents:
            g = a.glow
            push(a.x, a.y, (0.5 * 0.22 * g, 0.85 * 0.22 * g, 0.15 * 0.22 * g), 4.5 * (0.5 + g), 2)
        for a in sim.agents:
            k = 0.2 + 0.8 * a.glow
            push(a.x, a.y, (0.85 * k, 1.0 * k, 0.3 * k), 0.8, 1)


def emit_koi(a, t, push):
    max_w, swing = a.len * 0.13, math.sin(t * 3.2 * a.boost + a.ph + 2)
    fin = (0.9, 0.66, 0.2) if a.pattern == "ogon" else (0.6, 0.4, 0.24) if a.pattern == "chagoi" else (0.85, 0.85, 0.82)
    tx, ty, fx, fy = chain_at(a.seg, KOI_SEGS - 1.001)
    for f in range(7):
        ang = math.pi + (f / 6 - 0.5) * 1.1 + 0.35 * swing
        ca, sa = math.cos(ang), math.sin(ang)
        dx, dy = fx * ca - fy * sa, fx * sa + fy * ca
        l = 0.3
        while l <= max_w * 2.2:
            k = 0.55 * (1 - 0.5 * l / (max_w * 2.2))
            push(tx + dx * l, ty + dy * l, (fin[0] * k, fin[1] * k, fin[2] * k), 0.5, 0)
            l += 0.4
    px, py, gx, gy = chain_at(a.seg, 3)
    for side in (-1, 1):
        for f in range(3):
            ang = side * (math.pi / 2 + 0.5 + f * 0.25 + 0.2 * math.sin(t * 4 + a.ph))
            ca, sa = math.cos(ang), math.sin(ang)
            dx, dy = gx * ca - gy * sa, gx * sa + gy * ca
            l = max_w * 0.6
            while l <= max_w * 1.9:
                push(px + dx * l, py + dy * l, (fin[0] * 0.5, fin[1] * 0.5, fin[2] * 0.5), 0.5, 0)
                l += 0.4
    last_u, x = None, 0
    for u, s, c in a.body:
        if u != last_u:
            x, y, dx, dy = chain_at(a.seg, u * (KOI_SEGS - 1.001))
            last_u = u
        push(x - dy * s, y + dx * s, c, 0.55, 0)


def emit_butterfly(a, push):
    wing, edge = BUTTERFLY_COLOURS[a.kind]
    opened = 0.2 + 0.8 * abs(math.cos(a.flap))
    ca, sa, S = math.cos(a.h), math.sin(a.h), 1.3
    for side in (-1, 1):
        for x, y, e in WING:
            lx, ly = x * S, side * y * S * opened
            push(a.x + lx * ca - ly * sa, a.y + lx * sa + ly * ca, edge if e else wing, 0.5, 1)
    x = -1.0
    while x <= 0.9:
        push(a.x + x * S * ca, a.y + x * S * sa, (0.35, 0.3, 0.25), 0.5, 1)
        x += 0.3


def emit_dragonfly(a, t, push):
    r, g, b = DRAGONFLY_COLOURS[a.kind]
    ca, sa, S = math.cos(a.h), math.sin(a.h), 1.1

    def at(lx, ly):
        return a.x + lx * S * ca - ly * S * sa, a.y + lx * S * sa + ly * S * ca

    blur = 0.55 if a.mode == "hover" else 0.8
    for w in range(4):
        fore, side = w < 2, 1 if w % 2 else -1
        root, sweep = (1.4, 0.15) if fore else (0.9, -0.15)
        shimmer = blur * (0.6 + 0.4 * math.sin(t * 40 + w * 1.7 + a.ph))
        l = 0.4
        while l <= 3.4:
            q = -0.3
            while q <= 0.31:
                x, y = at(root + sweep * l + q, side * l)
                push(x, y, (0.55 * shimmer, 0.65 * shimmer, 0.75 * shimmer), 0.45, 1)
                q += 0.3
            l += 0.35
    x = -3.5
    while x <= 2.6:
        half = 0.55 if x > 2 else 0.45 if x > 1 else 0.22
        band = 0.55 if x < 1 and math.floor((x + 4) / 0.7) % 2 else 1
        y = -half
        while y <= half + 1e-6:
            px, py = at(x, y)
            push(px, py, (r * band, g * band, b * band), 0.45, 1)
            y += 0.35
        x += 0.35


def make_pads(Wu, Hu):
    r = Rng(7)
    return [(r.uniform(6, Wu - 6), r.uniform(6, Hu - 6), r.uniform(3.2, 6.5), r() * TAU) for _ in range(7)]

# ---------- terminal rendering ----------
RAMP = " .,:-~=+*vxo%#&W@"
BG = (4, 6, 14)
FPS = 24
MIN_W, MIN_H = 40, 16
MOUSE_ON, MOUSE_OFF = "\x1b[?1000h\x1b[?1006h", "\x1b[?1000l\x1b[?1006l"   # SGR click reports
MOUSE_RE = re.compile(r"\x1b\[<(\d+);(\d+);(\d+)([Mm])")
ESC_PREFIX_RE = re.compile(r"\x1b[\[O](<[\d;]*)?")


# Each animal gets its own place: koi the open pond, butterflies a flower meadow, dragonflies and (at night)
# fireflies the reedy edge of the pond. Same as BACKDROP in the three.js page.
BACKDROP = {"koi": 0, "butterfly": 1, "dragonfly": 2, "firefly": 2}


def smooth(a, b, x):
    k = clamp((x - a) / (b - a), 0.0, 1.0)
    return k * k * (3 - 2 * k)


def mix3(a, b, k):
    return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k)


class Canvas:
    """Static per-size, per-animal layers: two noise fields for the water, the meadow or reedy bank cells
    (colour and how much they cover the water) and the lily pad cells."""

    def __init__(self, W, rows, sim):
        self.W, self.rows = W, rows
        self.cu, self.ru = sim.Wu / W, sim.Hu / rows          # pond units per column and per row
        self.n1 = [[self.fbm((c + 0.5) * self.cu * 0.07, (sim.Hu - (r + 0.5) * self.ru) * 0.07) for c in range(W)] for r in range(rows)]
        self.n2 = [[self.fbm((c + 0.5) * self.cu * 0.11 + 7, (sim.Hu - (r + 0.5) * self.ru) * 0.11 + 7) for c in range(W)] for r in range(rows)]
        scene = BACKDROP[sim.animal]
        self.ground = {}                                      # (r, c) -> (colour, cover 0..1)
        if scene:
            for r in range(rows):
                y = sim.Hu - (r + 0.5) * self.ru
                for c in range(W):
                    x = (c + 0.5) * self.cu
                    if scene == 1:
                        self.ground[(r, c)] = (self.meadow(x, y), 1.0)
                    else:
                        b = self.bank(x, y, sim.Wu)
                        if b > 0:
                            self.ground[(r, c)] = (self.reeds(x, y), b)
        self.pads = {}
        for i, (px, py, pr, notch) in enumerate(make_pads(sim.Wu, sim.Hu) if scene != 1 else []):
            for r in range(rows):
                y = sim.Hu - (r + 0.5) * self.ru
                for c in range(W):
                    x = (c + 0.5) * self.cu
                    dx, dy = x - px, y - py
                    d = math.hypot(dx, dy)
                    if d > pr or (r, c) in self.pads:
                        continue
                    if scene == 2 and self.ground.get((r, c), (None, 0))[1] > 0.5:   # no pads in the reeds
                        continue
                    a = math.atan2(dy, dx)
                    if abs((a - notch + math.pi) % TAU - math.pi) < 0.32 and d > pr * 0.12:
                        continue
                    k = d / pr
                    vein = 0.85 + 0.15 * math.cos(a * 11)
                    g =((0.1 + (0.06 - 0.1) * k) * vein, (0.36 + (0.22 - 0.36) * k) * vein, (0.14 + (0.09 - 0.14) * k) * vein)
                    if k > 0.86:
                        g = (g[0] + 0.08, g[1] + 0.14, g[2] + 0.06)
                    if i < 2 and k < 0.32:
                        g = (1.0, 0.88, 0.4) if k < 0.12 else (0.98, 0.55, 0.78)
                    self.pads[(r, c)] = g

    @staticmethod
    def fbm(x, y):
        s, a = 0.0, 0.5
        for _ in range(3):
            s += a * vnoise(x, y)
            x, y, a = x * 2.03, y * 2.03, a * 0.5
        return s / 0.875

    @staticmethod
    def bank(x, y, Wu):
        """1 on the reedy bank along the left, right and bottom edges, 0 on open water."""
        e = min(x, Wu - x, y)
        w = 9.0 + 5.0 * vnoise(x * 0.08 + 3, y * 0.08 + 3)
        return smooth(w, w - 2.0, e)

    @staticmethod
    def reeds(x, y):
        stalk = smooth(0.55, 0.9, vnoise(x * 1.7, y * 0.12))
        g = mix3((0.04, 0.07, 0.03), (0.2, 0.3, 0.08), stalk)
        if hash2(math.floor(x / 2), math.floor(y / 6)) > 0.8 and (y / 6) % 1 > 0.72 and abs((x / 2) % 1 - 0.5) < 0.25:
            g = (0.34, 0.19, 0.08)                                       # cattails
        return g

    @classmethod
    def meadow(cls, x, y):
        g = mix3((0.05, 0.13, 0.04), (0.11, 0.24, 0.07), cls.fbm(x * 0.09, y * 0.09))
        k = 0.8 + 0.25 * vnoise(x * 1.6, y * 0.25)                     # grass blades
        g = (g[0] * k, g[1] * k, g[2] * k)
        cx, cy = math.floor(x / 3), math.floor(y / 3)
        h = hash2(cx, cy)
        if h > 0.84:                                                     # a flower in some cells
            fx = (cx + 0.3 + 0.4 * hash2(cx + 7, cy + 7)) * 3
            fy = (cy + 0.3 + 0.4 * hash2(cx + 13, cy + 13)) * 3
            if math.hypot(x - fx, y - fy) < 0.9:                        # wider than the page's 0.6: cells are coarser
                g = (0.95, 0.82, 0.3) if h > 0.95 else (0.95, 0.45, 0.7) if h > 0.9 else (0.9, 0.9, 0.95)
        return g


def render(sim, cv):
    """Return (chars, colours) for the pond rows: water, layer 0, pads, layer 1, glow."""
    W, rows, t = cv.W, cv.rows, sim.t
    night = 0.45 if sim.animal == "firefly" else 1.0
    o1, o2 = int(t * 0.6) % W, int(t * 0.4) % rows
    col = []
    for r in range(rows):
        f = 1 - r / rows                                   # 0 at the bottom row, 1 at the top
        base = 0.02 + (0.01 - 0.02) * f, 0.05 + (0.035 - 0.05) * f, 0.085 + (0.065 - 0.085) * f
        n1r, n2r = cv.n1[r], cv.n2[(r + o2) % rows]
        row = []
        for c in range(W):
            v = 1 - abs(n1r[(c + o1) % W] + n2r[c] - 1) * 2
            k = v ** 8 if v > 0 else 0.0
            row.append([base[0] + 0.03 * k, base[1] + 0.08 * k, base[2] + 0.1 * k])
        col.append(row)
    for w in sim.ripples:
        R, fade = w["age"] * 9, 1 - w["age"] / RIPPLE_LIFE
        r0, r1 = max(0, int((sim.Hu - w["y"] - R - 2) / cv.ru)), min(rows, int((sim.Hu - w["y"] + R + 2) / cv.ru) + 1)
        c0, c1 = max(0, int((w["x"] - R - 2) / cv.cu)), min(W, int((w["x"] + R + 2) / cv.cu) + 1)
        for r in range(r0, r1):
            y = sim.Hu - (r + 0.5) * cv.ru
            for c in range(c0, c1):
                d = math.hypot((c + 0.5) * cv.cu - w["x"], y - w["y"])
                e = math.exp(-((d - R) / 0.8) ** 2) * fade
                if e > 0.01:
                    cell = col[r][c]
                    cell[0] += 0.3 * e
                    cell[1] += 0.42 * e
                    cell[2] += 0.5 * e
    for (r, c), (g, b) in cv.ground.items():                  # meadow, or the reedy bank over the water
        cell = col[r][c]
        cell[0] += (g[0] - cell[0]) * b
        cell[1] += (g[1] - cell[1]) * b
        cell[2] += (g[2] - cell[2]) * b
    if night != 1.0:
        for row in col:
            for cell in row:
                cell[0] *= night
                cell[1] *= night
                cell[2] *= night

    layers = ([], [], [])
    emit(sim, lambda x, y, rgb, size, layer: layers[layer].append((x, y, rgb, size)))

    def stamp(points):
        for x, y, rgb, _ in points:
            c, r = int(x / cv.cu), int((sim.Hu - y) / cv.ru)
            if 0 <= c < W and 0 <= r < rows:
                col[r][c] = list(rgb)

    stamp(layers[0])
    for (r, c), g in cv.pads.items():
        col[r][c] = [g[0] * night, g[1] * night, g[2] * night]
    stamp(layers[1])
    for x, y, rgb, size in layers[2]:
        rad = size / 2
        r0, r1 = max(0, int((sim.Hu - y - rad) / cv.ru)), min(rows, int((sim.Hu - y + rad) / cv.ru) + 1)
        c0, c1 = max(0, int((x - rad) / cv.cu)), min(W, int((x + rad) / cv.cu) + 1)
        for r in range(r0, r1):
            cy = sim.Hu - (r + 0.5) * cv.ru
            for c in range(c0, c1):
                d = math.hypot((c + 0.5) * cv.cu - x, cy - y) / rad
                if d < 1:
                    f = (1 - d) ** 2
                    cell = col[r][c]
                    cell[0] += rgb[0] * f
                    cell[1] += rgb[1] * f
                    cell[2] += rgb[2] * f

    chars, colours = [], []
    for row in col:
        crow, ccol = [], []
        for rr, gg, bb in row:
            lum = max(rr, gg, bb)
            idx = int(min(0.999, max(0.0, lum ** 0.75 * 1.1 if lum > 0 else 0.0)) * len(RAMP))
            crow.append(RAMP[idx])
            k = (0.45 + 0.75 * lum) / max(lum, 1e-3)
            ccol.append((min(255, int(rr * k * 255)), min(255, int(gg * k * 255)), min(255, int(bb * k * 255))))
        chars.append(crow)
        colours.append(ccol)
    return chars, colours


def status(sim, paused, W, last_poke):
    if sim.animal == "koi":
        hungry = sum(1 for a in sim.agents if nearest_pellet(a, sim.pellets))
        info = "pellets %d  eaten %d  to food %d" % (len(sim.pellets), sim.eaten, hungry)
    elif sim.animal == "firefly":
        info = "lit %d  startled %d" % (sum(1 for a in sim.agents if a.glow > 0.3), sum(1 for a in sim.agents if a.scared > 0))
    else:
        info = "startled %d%s" % (sum(1 for a in sim.agents if a.scared > 0), ("  " + last_poke) if last_poke else "")
    line = " koi pond · %s x %d · %s · t %.1fs%s · 1-4 F +/- click Space R Q" % (
        sim.animal, len(sim.agents), info, sim.t, " · paused" if paused else "")
    return line[:W].ljust(W)


def to_ansi(ch, co, line):
    out = ["\x1b[H", "\x1b[48;2;%d;%d;%dm" % BG]
    last = None
    for crow, ccol in zip(ch, co):
        for s, rgb in zip(crow, ccol):
            if rgb != last:
                out.append("\x1b[38;2;%d;%d;%dm" % rgb)
                last = rgb
            out.append(s)
        out.append("\r\n")
    out.append("\x1b[38;2;125;130;153m" + line)
    return "".join(out)


_pending = ""   # unfinished escape sequence carried over to the next read


def read_keys(fd):
    """Return keys pressed since the last frame: names, plus ("mouse", b, x, y, down) for SGR mouse events."""
    global _pending
    fresh = ""
    while select.select([fd], [], [], 0)[0]:
        chunk = os.read(fd, 64)
        if not chunk:
            break
        fresh += chunk.decode(errors="ignore")
    data, _pending = _pending + fresh, ""
    keys, i = [], 0
    while i < len(data):
        if data[i] == "\x1b":
            if data[i + 1:i + 2] in ("[", "O") and data[i + 2:i + 3] in ("A", "B", "C", "D"):
                i += 3                                   # arrow keys do nothing here
                continue
            m = MOUSE_RE.match(data, i)
            if m:
                keys.append(("mouse", int(m[1]), int(m[2]), int(m[3]), m[4] == "M"))
                i = m.end()
                continue
            if fresh and ESC_PREFIX_RE.fullmatch(data, i):   # split mid-sequence: finish it next frame
                _pending = data[i:]
                break
            if data.startswith("\x1b[<", i):   # malformed mouse report: skip it, never treat it as Esc
                i += 3
                continue
            keys.append("esc")
        else:
            keys.append(data[i].lower())
        i += 1
    return keys


def parse_args(argv):
    ap = argparse.ArgumentParser(description="ASCII koi pond for the terminal.")
    ap.add_argument("--at", type=float, metavar="T", help="print one plain-text frame at T seconds and exit")
    ap.add_argument("--animal", choices=ANIMALS, default="koi")
    ap.add_argument("--count", type=int, help="how many animals (default depends on the animal)")
    return ap.parse_args(argv)


def pond_size():
    W, H = shutil.get_terminal_size((100, 40))
    return W, H - 1                      # the last row is the status line


def main():
    args = parse_args(sys.argv[1:])
    animal = args.animal
    count = clamp(args.count or DEFAULT_COUNT[animal], 1, MAX_COUNT[animal])

    def new_sim(W, rows):
        return make_sim(animal, count, W / (rows * 2))   # a terminal cell is about twice as tall as it is wide

    if args.at is not None:
        W, rows = pond_size()
        if W < MIN_W or rows < MIN_H - 1:
            print("Make the terminal at least %dx%d." % (MIN_W, MIN_H))
            return
        sim = new_sim(W, rows)
        while sim.t + 1e-9 < args.at:
            step_sim(sim, min(1 / 30, args.at - sim.t))
        ch, _ = render(sim, Canvas(W, rows, sim))
        print("\n".join("".join(r).rstrip() for r in ch))
        print(status(sim, False, W, "").rstrip())
        return

    out = sys.stdout
    fd = sys.stdin.fileno()
    old = None
    if termios and sys.stdin.isatty():
        old = termios.tcgetattr(fd)
        tty.setcbreak(fd)
    out.write("\x1b[?1049h\x1b[?25l\x1b[48;2;%d;%d;%dm\x1b[2J" % BG + (MOUSE_ON if old else ""))
    sim, cv, size, paused, last_poke = None, None, None, False, ""
    last = time.monotonic()
    try:
        while True:
            now = time.monotonic()
            dt, last = min(0.1, now - last), now
            W, rows = pond_size()
            if (W, rows) != size:
                size = (W, rows)
                out.write("\x1b[2J")
                if W >= MIN_W and rows >= MIN_H - 1:
                    sim = new_sim(W, rows)
                    cv = Canvas(W, rows, sim)
                    last = time.monotonic()        # building the canvas is not pond time
            for k in read_keys(fd) if old else []:
                if isinstance(k, tuple):
                    _, b, x, y, down = k
                    if down and not b & 64 and not b & 3 and sim:   # left button press; wheel ignored
                        last_poke = poke(sim, (x - 0.5) * cv.cu, sim.Hu - (y - 0.5) * cv.ru)
                    continue
                if k in ("q", "esc"):
                    return
                if not sim:
                    continue
                if k == " ":
                    paused = not paused
                elif k == "r":
                    sim, last_poke = new_sim(W, rows), ""
                elif k == "f":
                    last_poke = poke(sim, sim.r.uniform(EDGE, sim.Wu - EDGE), sim.r.uniform(EDGE, sim.Hu - EDGE))
                elif k in ("1", "2", "3", "4"):
                    animal = ANIMALS[int(k) - 1]
                    count, last_poke = DEFAULT_COUNT[animal], ""
                    sim = new_sim(W, rows)
                    cv = Canvas(W, rows, sim)          # each animal has its own backdrop
                    last = time.monotonic()
                elif k in ("+", "=", "-", "_"):
                    step = 10 if animal == "firefly" else 1
                    count = clamp(count + (step if k in ("+", "=") else -step), 1, MAX_COUNT[animal])
                    sim = new_sim(W, rows)
            if not sim:
                out.write("\x1b[H\x1b[38;2;255;255;255mMake the terminal at least %dx%d." % (MIN_W, MIN_H))
                out.flush()
                time.sleep(0.3)
                continue
            if not paused:
                step_sim(sim, dt)
            ch, co = render(sim, cv)
            out.write(to_ansi(ch, co, status(sim, paused, W, last_poke)))
            out.flush()
            time.sleep(max(0.0, 1 / FPS - (time.monotonic() - now)))
    except KeyboardInterrupt:
        pass
    finally:
        if old:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
        out.write((MOUSE_OFF if old else "") + "\x1b[0m\x1b[2J\x1b[?25h\x1b[?1049l")
        out.flush()


if __name__ == "__main__":
    main()
