#!/usr/bin/env python3
"""Liquid-relief wallpapers for an iPhone 14 Pro (1179 x 2556 px).

The look it imitates (a swirled-liquid relief image) reads like this: a picture is
swirled like stirred liquid, its brightness is used as height, and the result is drawn as a lit
3D terrain. Bright parts stand up as peaks; the front of every tall part is drawn as
vertical streaks of its own colour (the "voxel space" way of drawing terrain, column
by column), and fine bands in the picture, once swirled, become layered contours.

This program does the same from a generated source instead of a photo:
  1. source  fractal noise, a brighter central mass, fine wavy bands (strata)
  2. swirl   a few vortices plus noise make a flow; each pixel is traced back along it
  3. height  brightness, sharpened and a little terraced, becomes height
  4. light   normals from the height: diffuse light plus a sharp wet highlight
  5. render  every screen column drawn front to back as vertical spans

A GEOMETRY (steps 1-3, the slow part) is computed once per seed; each LOOK
(palette, light, contrast) only relights and recolours it, in a few seconds.

Usage:
  python3 relief.py [--draft] [--geom marble] [--seeds 1 2] [--looks reference raking ...]
  python3 relief.py --playground [--draft]     maps of the favourite shapes for playground/index.html
  python3 relief.py --new-shape --seed 7 --knobs '{"eddies": 9}'   one new playground shape
  python3 relief.py --refresh-looks             after editing LOOKS, update the playground's presets
  python3 relief.py --full [names ...]          full-quality maps for the playground's draft shapes
Writes renders/<geom>-s<seed>-<look>.png and renders/sheet.png (everything this run made).
"""
import argparse
import hashlib
import json
import os
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi

W, H = 1179, 2556
OUT = Path(__file__).resolve().parent / 'renders'


def hexc(h):
    return [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]


# ---------- palettes: ramps from dark to light ----------
# A palette is a list of ramps; a slow "hue" field picks between them, so colour
# drifts across the picture the way it does in a photo.
STEEL = [(0, '#040506'), (0.22, '#161c22'), (0.45, '#3c4d58'), (0.65, '#7790a0'), (0.82, '#bccace'), (1, '#f6f4ee')]
BONE = [(0, '#060405'), (0.22, '#211814'), (0.45, '#5a4434'), (0.65, '#9b8169'), (0.82, '#d6c7b0'), (1, '#f8f1e4')]
INK = [(0, '#000000'), (0.3, '#0b1220'), (0.55, '#2c3e5c'), (0.75, '#8ea3c0'), (0.9, '#dfe7f2'), (1, '#ffffff')]
RUST = [(0, '#050201'), (0.3, '#2a0f06'), (0.55, '#7a3415'), (0.75, '#c06a32'), (0.9, '#e8b48a'), (1, '#fff1e0')]
VERDIGRIS = [(0, '#010504'), (0.3, '#062320'), (0.55, '#1e6b60'), (0.75, '#5fae9c'), (0.9, '#bfe3d6'), (1, '#f2fffa')]
LILAC = [(0, '#07040a'), (0.3, '#2b1d33'), (0.55, '#7a6690'), (0.75, '#c2b2d6'), (0.9, '#efe6f7'), (1, '#ffffff')]
SEAFOAM = [(0, '#03070a'), (0.3, '#173039'), (0.55, '#5d8e99'), (0.75, '#a9d3d6'), (0.9, '#e6f6f3'), (1, '#ffffff')]
CYAN = [(0, '#020405'), (0.25, '#06262a'), (0.5, '#007f86'), (0.72, '#00e5e5'), (1, '#e8ffff')]
MAGENTA = [(0, '#050205'), (0.25, '#2a0626'), (0.5, '#8a0079'), (0.72, '#e500cc'), (1, '#ffe8fb')]
YELLOW = [(0, '#050402'), (0.25, '#2a2706'), (0.5, '#8a8200'), (0.72, '#e5d800'), (1, '#fffbe0')]


def R5(*c):
    """A ramp of five colours, evenly spaced from shadow to peak."""
    return list(zip([0, 0.25, 0.5, 0.75, 1], c))


OBSIDIAN = R5('#000000', '#07080a', '#1a1d22', '#5a6270', '#e8eef8')
GOLD = R5('#050302', '#2a1a06', '#7a5414', '#d4a73c', '#fff2c4')
BRONZE = R5('#040302', '#1a120a', '#4a3520', '#a07a48', '#f0dcb0')
EMBER_A = R5('#050101', '#2a0603', '#8a1d06', '#e2571a', '#ffd08a')
EMBER_B = R5('#030202', '#1a0a08', '#5a1a10', '#b8401e', '#ffb070')
MOON_A = R5('#010205', '#071022', '#1d3358', '#6f8fc0', '#e4eeff')
MOON_B = R5('#020306', '#0c1420', '#2c3e52', '#8aa0b8', '#f0f4fa')
IVORY_A = R5('#0a0806', '#3a3026', '#8c7a64', '#d8ccb8', '#fffaf0')
IVORY_B = R5('#0a0908', '#34302c', '#847c72', '#d2ccc4', '#fbf8f2')
ABYSS_A = R5('#000306', '#021a24', '#06505e', '#3aa0a8', '#c8f4f0')
ABYSS_B = R5('#01020a', '#0a0e2e', '#262e78', '#6670c8', '#dfe2ff')
ROSE_A = R5('#070305', '#2a1018', '#7a3a50', '#d890a8', '#fff0f4')
ROSE_B = R5('#060406', '#221a20', '#64505e', '#bca4b4', '#faf2f6')
CHROME = R5('#000000', '#101112', '#4a4d52', '#b8bcc2', '#ffffff')
SEPIA_A = R5('#070503', '#2c2016', '#6e5640', '#b89c78', '#f4e8d2')
SEPIA_B = R5('#060605', '#24221e', '#5e5a52', '#a8a298', '#efece6')
JADE_A = R5('#010403', '#06241a', '#1a6a4c', '#5cbc8e', '#e0fff0')
JADE_B = R5('#020403', '#0e1e18', '#2a5444', '#7aa898', '#e8f6f0')
AURORA_A = R5('#010305', '#04222a', '#0a6e6a', '#3ee0b0', '#e0fff4')
AURORA_B = R5('#030108', '#160a30', '#4a1e8a', '#a070f0', '#f2e8ff')

# ---------- geometries (the slow part) ----------
# rows: terrain rows at draft scale (None: just enough to fill the screen).
# tilt: screen px per terrain row (1 = seen straight from above, < 1 = slanted).
# y0: screen y of the first row (negative pushes the picture up).
GEOMS = {
    'marble': dict(subject=(0.5, 0.5, 0.42), vortices='random:6', turb=40, strata=6, gamma=1.4,
                   height=150, terrace=0.3, steps_t=18, rows=2718, tilt=1.0, y0=0),
    'steel': dict(subject=(0.48, 0.42, 0.40),
                  vortices=[(0.40, 0.36, 0.10, 1.7), (0.60, 0.44, 0.09, -1.5), (0.50, 0.42, 0.26, 0.35)],
                  turb=28, strata=9, gamma=1.7, height=250, terrace=0.45, steps_t=14, rows=None, tilt=1.0, y0=0),
    'tower': dict(subject=(0.5, 0.45, 0.36), vortices=[(0.5, 0.42, 0.16, 2.2), (0.42, 0.55, 0.07, -1.0)],
                  turb=40, strata=11, gamma=2.1, height=420, terrace=0.5, steps_t=10, rows=None, tilt=1.0, y0=0),
}

# Knobs for new shapes (the playground's "New shape" panel): key: (default, min, max, label).
# The defaults are exactly the 'marble' geometry, so default knobs reproduce its shapes.
KNOBS = {
    'eddies': (6, 2, 12, 'Eddies'),
    'swirl': (1.0, 0.2, 3.0, 'Swirl'),
    'eddy_size': (1.0, 0.4, 2.5, 'Eddy size'),
    'turbulence': (40, 0, 150, 'Turbulence'),
    'bands': (6, 3, 20, 'Band spacing'),
    'mass': (0.42, 0.2, 0.65, 'Mass size'),
    'height': (150, 50, 320, 'Height'),
    'terraces': (0.3, 0.0, 0.8, 'Terraces'),
}


def clean_knobs(knobs):
    out = {}
    for k, (d, lo, hi, _) in KNOBS.items():
        try:
            v = float((knobs or {}).get(k, d))
        except (TypeError, ValueError):
            v = d
        v = min(hi, max(lo, v))
        out[k] = int(round(v)) if k == 'eddies' else round(v, 4)
    return out


def geom_with_knobs(k):
    G = dict(GEOMS['marble'])
    G.update(vortices=f"random:{k['eddies']}", turns_scale=k['swirl'], size_scale=k['eddy_size'],
             turb=k['turbulence'], strata=k['bands'], subject=(0.5, 0.5, k['mass']), height=k['height'],
             terrace=k['terraces'])
    return G


def shape_name(seed, k):
    if k == clean_knobs({}):
        return f'marble-s{seed}'
    return f'marble-s{seed}-' + hashlib.sha1(json.dumps(k, sort_keys=True).encode()).hexdigest()[:6]


# ---------- looks (fast: relight and recolour) ----------
# light: (azimuth, elevation) in degrees. Azimuth 0 = from the right, 90 = from the
# bottom, 180 = from the left, 270 = from the top. Elevation 90 = straight overhead.
# levels: (black point, white point, gamma): the contrast curve applied at the end.
BASE_LOOK = dict(palette=[STEEL, BONE], hue_bias=0.1, light=(225, 50), ambient=0.08, diffuse=1.15,
                 wrap=0.45, spec=1.0, shine=26, levels=(0.02, 0.95, 1.0), ground=0.55, lift=0.25,
                 cliff=0.3, bottom_dark=0.25, hue_sharp=1.4, highlight='#ffffff', ground_tint='#ffffff')
# wrap: light that wraps round the forms (0 = hard, 1 = very soft); lift: extra
# brightness of the mass's colour; ground: the low ground's brightness relative to
# the mass; cliff: how much darker the streaked cliff faces are
LOOKS = {
    'reference': {},                                                        # steel and bone, light from upper left
    'raking': dict(light=(185, 16), ambient=0.05, diffuse=1.7, spec=1.9, shine=22, levels=(0.02, 0.85, 1.15)),
    'overhead': dict(light=(250, 72), ambient=0.12, diffuse=1.0, spec=1.1, shine=45, levels=(0.03, 0.95, 1.0)),
    'backlit': dict(light=(270, 22), ambient=0.06, diffuse=0.9, spec=2.4, shine=18, levels=(0.02, 0.85, 1.1)),
    'ink': dict(palette=[INK], levels=(0.02, 0.88, 1.1)),
    'oxide': dict(palette=[RUST, VERDIGRIS], hue_bias=0.0),
    'pearl': dict(palette=[LILAC, SEAFOAM], hue_bias=0.0, levels=(0.03, 0.95, 1.0)),
    'cmy': dict(palette=[CYAN, MAGENTA, YELLOW], hue_bias=0.0, spec=1.3),
    'eclipse': dict(light=(270, 8), ambient=0.02, diffuse=0.6, spec=3.0, shine=14, highlight='#ffd9a0',
                    levels=(0.01, 0.85, 1.2)),
    'noon': dict(light=(240, 85), wrap=0.0, ambient=0.06, diffuse=1.1, spec=0.8, shine=50, levels=(0.03, 0.95, 1.05)),
    'obsidian': dict(palette=[OBSIDIAN], light=(215, 35), ambient=0.03, diffuse=0.8, spec=2.2, shine=60,
                     levels=(0.01, 0.9, 1.15), ground=0.4, highlight='#eef4ff'),
    'chrome': dict(palette=[CHROME], light=(230, 40), ambient=0.04, diffuse=0.7, wrap=0.2, spec=2.6, shine=40,
                   levels=(0.02, 0.85, 1.2)),
    'gilt': dict(palette=[GOLD, BRONZE], hue_bias=0.0, spec=1.8, shine=28, highlight='#fff1c8'),
    'ember': dict(palette=[EMBER_A, EMBER_B], hue_bias=0.0, light=(200, 30), spec=1.4, highlight='#ffd9a0', ground=0.45),
    'moonlight': dict(palette=[MOON_A, MOON_B], hue_bias=0.0, light=(315, 25), ambient=0.04, diffuse=1.3, spec=1.6,
                      shine=34, highlight='#dfe8ff', levels=(0.02, 0.9, 1.1)),
    'ivory': dict(palette=[IVORY_A, IVORY_B], hue_bias=0.0, light=(240, 60), ambient=0.12, diffuse=1.0, spec=0.8,
                  shine=40, levels=(0.03, 1.0, 0.95), ground=0.7, lift=0.3),
    'abyss': dict(palette=[ABYSS_A, ABYSS_B], hue_bias=0.0, light=(250, 40), spec=1.5, shine=30, highlight='#d8fff8'),
    'rose': dict(palette=[ROSE_A, ROSE_B], hue_bias=0.0, light=(220, 45), spec=1.1, highlight='#fff0f4',
                 levels=(0.03, 0.95, 1.0)),
    'sepia': dict(palette=[SEPIA_A, SEPIA_B], hue_bias=0.0, spec=0.9),
    'jade': dict(palette=[JADE_A, JADE_B], hue_bias=0.0, spec=1.4, shine=30, highlight='#effff6'),
    'aurora': dict(palette=[AURORA_A, AURORA_B], hue_bias=0.0, light=(250, 35), spec=1.6, shine=28, hue_sharp=2.0),
}


def look(name):
    return {**BASE_LOOK, **LOOKS[name]}


# ---------- noise ----------

def smooth_noise(shape, cell, rng):
    """Smooth random field, roughly unit variance, features about `cell` px across.
    `cell` may be (rows, cols) for stretched texture."""
    cy, cx = cell if isinstance(cell, tuple) else (cell, cell)
    cy, cx = max(1, int(cy)), max(1, int(cx))
    g = rng.standard_normal((shape[0] // cy + 4, shape[1] // cx + 4)).astype(np.float32)
    z = ndi.zoom(g, (cy, cx), order=3, prefilter=False)
    oy, ox = rng.integers(cy), rng.integers(cx)
    z = z[oy:oy + shape[0], ox:ox + shape[1]]
    return z / (z.std() + 1e-6)


def fbm(shape, cells, weights, rng):
    f = sum(w * smooth_noise(shape, c, rng) for c, w in zip(cells, weights))
    return f / (f.std() + 1e-6)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def ramp(t, stops):
    pos = [p for p, _ in stops]
    cols = np.array([hexc(c) for _, c in stops], np.float32)
    return np.stack([np.interp(t, pos, cols[:, k]).astype(np.float32) for k in range(3)], -1)


def palette_colour(bright, hue, ramps):
    """Blend between ramps by `hue` (0..1), each ramp indexed by `bright`."""
    n = len(ramps)
    u = np.clip(hue, 0, 1) * (n - 1)
    out = np.zeros(bright.shape + (3,), np.float32)
    for i, r in enumerate(ramps):
        w = np.clip(1 - np.abs(u - i), 0, 1) if n > 1 else np.ones_like(u)
        if w.any():
            out += ramp(bright, r) * w[..., None]
    return out


# ---------- geometry: source, swirl, height ----------

def make_source(shape, G, rng, s):
    R, C = shape
    yy = np.arange(R, dtype=np.float32)[:, None]
    xx = np.arange(C, dtype=np.float32)[None, :]
    detail = fbm(shape, [c * s for c in (420, 210, 105, 52, 26, 13, 6)],
                 [1, .75, .55, .4, .25, .14, .07], rng)
    # A brighter central mass with a wobbly edge: the "subject"
    sx, sy, sr = G['subject']
    rad = sr * C * (1 + 0.3 * fbm(shape, [320 * s, 160 * s], [1, .5], rng))
    d = np.hypot(xx - sx * C, (yy - sy * R) * 0.85)
    mass = 1 / (1 + np.exp(-(rad - d) / (70 * s)))
    # Fine wavy bands: swirled, these become the layered contours
    wobble = 2.5 * fbm(shape, [500 * s, 200 * s], [1, .4], rng)
    strata = np.sin(2 * np.pi * (yy / (G['strata'] * s) + wobble))
    # Lumps inside the mass, so it rises into peaks rather than a plateau
    lumps = np.clip(fbm(shape, [90 * s, 45 * s, 22 * s], [1, .6, .35], rng), -1, 2.5)
    # A woven texture for the dark ground around the mass
    weave = 0.5 * smooth_noise(shape, (3 * s, 70 * s), rng) + 0.5 * smooth_noise(shape, (70 * s, 3 * s), rng)
    bright = (0.06 + 0.50 * mass + detail * (0.07 + 0.08 * mass) + 0.16 * lumps * mass
              + strata * (0.025 + 0.09 * mass) + 0.035 * weave * (1 - mass))
    hue_raw = fbm(shape, [380 * s, 130 * s], [1, .45], rng)
    return np.clip(bright, 0, 1).astype(np.float32), hue_raw.astype(np.float32), mass.astype(np.float32)


def vortex_list(G, rng):
    v = G['vortices']
    if isinstance(v, str):
        n = int(v.split(':')[1])
        sz, tn = G.get('size_scale', 1.0), G.get('turns_scale', 1.0)
        return [(rng.uniform(0.15, 0.85), rng.uniform(0.2, 0.75), sz * rng.uniform(0.05, 0.16),
                 tn * rng.choice([-1, 1]) * rng.uniform(0.7, 2.0)) for _ in range(n)]
    return v


def flow_field(shape, G, rng, s, steps=150):
    """The steady flow that makes the swirl: (VX, VY) in px per step."""
    R, C = shape
    yy = np.arange(R, dtype=np.float32)[:, None]
    xx = np.arange(C, dtype=np.float32)[None, :]
    psi = np.zeros((R, C), np.float32)
    for vx, vy, vr, turns in vortex_list(G, rng):
        sig = vr * C
        strength = 2 * np.pi * turns * sig ** 2 / steps     # `turns` full turns at the centre
        psi += strength * np.exp(-((xx - vx * C) ** 2 + (yy - vy * R) ** 2) / (2 * sig ** 2))
    cell = 260 * s
    psi += (G['turb'] * s * cell / steps) * fbm((R, C), [cell, cell // 2], [1, .5], rng)
    dpy, dpx = np.gradient(psi)
    return dpy.astype(np.float32), (-dpx).astype(np.float32)


def swirl(fields, G, rng, s, steps=150, stride=2):
    """Trace each pixel back along a steady flow; sample the fields where it came from."""
    R, C = fields[0].shape
    yy = np.arange(R, dtype=np.float32)[:, None]
    xx = np.arange(C, dtype=np.float32)[None, :]
    VX, VY = flow_field((R, C), G, rng, s, steps)

    st = stride * s
    gy, gx = np.mgrid[0:R:st, 0:C:st].astype(np.float32)
    shape_c = gy.shape
    Pc = np.stack([gy.ravel(), gx.ravel()])

    def vel(p):
        return np.stack([ndi.map_coordinates(VY, p, order=1, mode='nearest'),
                         ndi.map_coordinates(VX, p, order=1, mode='nearest')])

    for _ in range(steps):                 # midpoint method: steadier spirals than plain Euler
        Pc -= vel(Pc - 0.5 * vel(Pc))
    Pc = Pc.reshape((2,) + shape_c)
    del VX, VY
    full = np.stack(np.broadcast_arrays(yy / st, xx / st))
    Pf = np.stack([ndi.map_coordinates(Pc[k], full, order=1, mode='nearest') for k in range(2)])
    return [ndi.map_coordinates(f, Pf, order=1, mode='mirror') for f in fields]


def make_height(bright, mass, G, s):
    """The central mass stands tall; the ground around it stays low and smoother."""
    fine = ndi.gaussian_filter(bright, 1.0 * s)
    soft = ndi.gaussian_filter(bright, 3.0 * s)
    h = (mass * fine + (1 - mass) * soft) ** G['gamma'] * (0.3 + 0.7 * mass)
    t = h * G['steps_t']
    terr = (np.floor(t) + smoothstep(0.3, 0.7, t - np.floor(t))) / G['steps_t']
    a = G['terrace'] * mass                                  # terraces on the mass only
    h = (1 - a) * h + a * terr
    return (h * G['height'] * s).astype(np.float32)          # in render px


def visibility(hpx, G, s, Hs):
    """Voxel-space drawing: row r of the terrain sits at y0 + r*tilt on screen and
    rises by its height. Going front to back, each row fills the span between its
    top and whatever nearer rows already covered, so tall parts throw streaks down.
    Returns, per screen pixel, which terrain row it shows, plus a cliff shade."""
    R, C = hpx.shape
    top = G['y0'] * s + np.arange(R, dtype=np.float32)[:, None] * G['tilt'] - hpx
    m = np.minimum.accumulate(top[::-1], axis=0)[::-1]       # highest point covered from row r forward
    mT = np.ascontiguousarray(m.T)
    ys = np.arange(Hs, dtype=np.float32) + 0.5
    idx = np.empty((Hs, C), np.int32)
    for x in range(C):
        idx[:, x] = np.searchsorted(mT[x], ys, side='right') - 1
    sky = idx < 0
    idx = np.maximum(idx, 0)
    cols = np.broadcast_to(np.arange(C), idx.shape)
    # Cliff faces: the further down a streak runs from its row's top, the darker
    below = ys[:, None] - top[idx, cols]
    cliff = np.clip((below - 2 * G['tilt']) / (90 * s), 0, 1)
    return idx, sky, np.sqrt(cliff).astype(np.float32)


GEOM_VERSION = 2   # bump when the geometry code changes, so old caches are ignored


def make_geometry(geom, seed, s):
    """Steps 1-3 are slow, so their four maps are cached in renders/.cache (safe to
    delete; rebuilt when missing). Normals, shading helpers and visibility are quick
    and recomputed each time."""
    G = GEOMS[geom]
    bright, hue_raw, mass, hpx = cached_maps(f'{geom}-s{seed}', G, seed, s)
    gy, gx = np.gradient(hpx)
    n = np.stack([-gx, -gy, np.ones_like(gx)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    # Crevices darker than ridges (a cheap ambient occlusion)
    ao = np.clip(1 - 1.6 * (ndi.gaussian_filter(hpx, 10 * s) - hpx) / (G['height'] * s), 0.45, 1)
    idx, sky, cliff = visibility(hpx, G, s, H * s)
    return dict(bright=bright, hue_raw=hue_raw, mass=mass, n=n.astype(np.float32),
                ao=ao.astype(np.float32), idx=idx, sky=sky, cliff=cliff, s=s)


def cached_maps(name, G, seed, s):
    cache = OUT / '.cache' / f'{name}-x{s}-v{GEOM_VERSION}.npz'
    if cache.exists():
        with np.load(cache) as z:
            return tuple(z[k].astype(np.float32) for k in ('bright', 'hue_raw', 'mass', 'hpx'))
    bright, hue_raw, mass, hpx = _swirled_maps(G, seed, s)
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.savez(cache, bright=bright.astype(np.float16), hue_raw=hue_raw.astype(np.float16),
             mass=mass.astype(np.float16), hpx=hpx)
    return bright, hue_raw, mass, hpx


def map_rows(G, s):
    return (G['rows'] or int(np.ceil((H - G['y0']) / G['tilt'] + 1.2 * G['height'] / G['tilt'])) + 2) * s


def _swirled_maps(G, seed, s):
    rng = np.random.default_rng(seed)
    C = W * s
    R = map_rows(G, s)
    bright, hue_raw, mass = make_source((R, C), G, rng, s)
    bright, hue_raw, mass = swirl([bright, hue_raw, mass], G, rng, s)
    lo, hi = np.percentile(bright[::4, ::4], [2, 99.7])          # use the whole tonal range
    bright = np.clip((bright - lo) / (hi - lo), 0, 1)
    return bright, hue_raw, mass, make_height(bright, mass, G, s)


# ---------- looks: light, colour, contrast ----------

def apply_look(B, Lk):
    s = B['s']
    hue = 0.5 + 0.5 * np.tanh(Lk['hue_sharp'] * B['hue_raw'] + Lk['hue_bias'])
    albedo = palette_colour(np.clip(B['bright'] + Lk['lift'] * B['mass'], 0, 1), hue, Lk['palette'])
    albedo *= (Lk['ground'] + (1 - Lk['ground']) * B['mass'])[..., None]
    tint = np.array(hexc(Lk['ground_tint']), np.float32)
    albedo *= tint + (1 - tint) * B['mass'][..., None]
    az, el = np.deg2rad(Lk['light'])
    L = np.array([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)], np.float32)
    V = np.array([0.0, 0.3, 0.95], np.float32); V /= np.linalg.norm(V)   # camera nearly overhead
    Hh = (L + V) / np.linalg.norm(L + V)
    n, ao, mass = B['n'], B['ao'], B['mass']
    diff = np.clip((n @ L + Lk['wrap']) / (1 + Lk['wrap']), 0, 1)
    spec = np.clip(n @ Hh, 0, 1) ** Lk['shine']
    lit = albedo * (Lk['ambient'] + Lk['diffuse'] * diff)[..., None] * ao[..., None]
    lit += (Lk['spec'] * spec * ao * (0.2 + 0.8 * mass))[..., None] * (0.75 + 0.25 * albedo) \
        * np.array(hexc(Lk['highlight']), np.float32)
    idx = B['idx']
    img = lit[idx, np.broadcast_to(np.arange(idx.shape[1]), idx.shape)] * (1 - Lk['cliff'] * B['cliff'])[..., None]
    img[B['sky']] = 0
    bp, wp, g = Lk['levels']
    img = np.clip((img - bp) / (wp - bp), 0, 1) ** g
    Hs = idx.shape[0]
    img *= (1 - Lk['bottom_dark'] * smoothstep(0.85, 1.0, (np.arange(Hs, dtype=np.float32) + 0.5) / Hs))[:, None, None]
    small = img.reshape(H, s, W, s, 3).mean(axis=(1, 3))
    return Image.fromarray((np.clip(small, 0, 1) * 255 + 0.5).astype(np.uint8), 'RGB')


def sheet(paths, cols=4):
    tw, th, pad, lab = 393, 852, 20, 30
    rows = (len(paths) + cols - 1) // cols
    n = min(cols, len(paths))
    im = Image.new('RGB', (pad + n * (tw + pad), rows * (th + pad + lab) + pad), (40, 40, 40))
    d = ImageDraw.Draw(im)
    f = ImageFont.load_default(size=20)
    for i, p in enumerate(paths):
        x, y = pad + (i % cols) * (tw + pad), pad + (i // cols) * (th + pad + lab)
        d.text((x, y), p.stem, fill=(230, 230, 230), font=f)
        im.paste(Image.open(p).resize((tw, th), Image.LANCZOS), (x, y + lab))
    im.save(OUT / 'sheet.png')


# ---------- maps for the browser playground ----------
PLAY = Path(__file__).resolve().parent / 'playground'
FAVOURITES = [('marble', 3, 'reference'), ('marble', 4, 'reference'), ('marble', 2, 'reference'), ('marble', 1, 'raking')]


def export_maps(name, G, seed, s):
    """Two RGB PNGs per shape. a: brightness, hue (raw/8 + 0.5), mass.
    b: height as 16 bits (high byte, low byte), ambient occlusion (0.45..1 -> 0..1)."""
    bright, hue_raw, mass, hpx = cached_maps(name, G, seed, s)
    ao = np.clip(1 - 1.6 * (ndi.gaussian_filter(hpx, 10 * s) - hpx) / (G['height'] * s), 0.45, 1)
    hmax = float(hpx.max())
    q = np.round(np.clip(hpx, 0, None) / hmax * 65535).astype(np.uint32)
    a = np.stack([bright, np.clip(0.5 + hue_raw / 8, 0, 1), mass], -1)
    b = np.stack([q >> 8, q & 255, np.round(np.clip((ao - 0.45) / 0.55, 0, 1) * 255)], -1)
    stem = f'maps/{name}-x{s}'
    (PLAY / 'maps').mkdir(parents=True, exist_ok=True)
    Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8), 'RGB').save(PLAY / f'{stem}-a.png')
    Image.fromarray(b.astype(np.uint8), 'RGB').save(PLAY / f'{stem}-b.png')
    return dict(name=name, a=f'{stem}-a.png', b=f'{stem}-b.png', rows=hpx.shape[0], cols=hpx.shape[1],
                s=s, hmax=hmax, tilt=G['tilt'], y0=G['y0'] * s)


FLOW_STRIDE = 2


def export_flow(name, G, seed):
    """The swirl's flow for the playground's animation: float32 (VX, VY) pairs on a 2-px
    grid at draft scale, in draft px per step (times s for the full-size maps). The x1 and
    x2 shapes draw the same random numbers, so one flow serves both."""
    rng = np.random.default_rng(seed)
    R, C = map_rows(G, 1), W
    make_source((R, C), G, rng, 1)          # only to move the random numbers on to where swirl() starts
    VX, VY = flow_field((R, C), G, rng, 1)
    st = FLOW_STRIDE
    v = np.ascontiguousarray(np.stack([VX[::st, ::st], VY[::st, ::st]], -1).astype('<f4'))
    (PLAY / 'maps').mkdir(parents=True, exist_ok=True)
    path = PLAY / 'maps' / f'{name}-flow.bin'
    tmp = path.with_suffix('.tmp')
    v.tofile(tmp)
    os.replace(tmp, path)
    return dict(url=f'maps/{name}-flow.bin', w=v.shape[1], h=v.shape[0], stride=st, steps=150)


def add_flows():
    """Give every playground shape its flow file (for shapes made before animation existed)."""
    done = {}
    for fname in ('manifest.json', 'manifest-draft.json'):
        path = PLAY / fname
        if not path.exists():
            continue
        M = json.loads(path.read_text())
        for e in M['shapes']:
            if e['name'] not in done:
                t0 = time.time()
                done[e['name']] = export_flow(e['name'], geom_with_knobs(clean_knobs(e.get('knobs'))), e['seed'])
                print(f"flow {e['name']}: {time.time() - t0:.0f} s", flush=True)
            e['flow'] = done[e['name']]
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(M, indent=1))
        os.replace(tmp, path)


def look_json(name):
    """A LOOK as the playground's settings: two ramps of five colours each."""
    L = look(name)
    t = [0, 0.25, 0.5, 0.75, 1]

    def hexes(r, ts=t):
        return ['#%02x%02x%02x' % tuple(int(round(c * 255)) for c in ramp(np.float32(x), r)) for x in ts]

    pal = L['palette']
    a = hexes(pal[0])
    if len(pal) == 1:
        b = a
    elif len(pal) == 2:
        b = hexes(pal[1])
    else:                                   # three ramps: the second ramp's darks, the third's lights
        b = hexes(pal[1])[:3] + hexes(pal[2])[3:]
    bp, wp, g = L['levels']
    return dict(az=L['light'][0], el=L['light'][1], ambient=L['ambient'], diffuse=L['diffuse'], wrap=L['wrap'],
                spec=L['spec'], shine=L['shine'], black=bp, white=wp, gamma=g, exposure=1.0, ground=L['ground'],
                lift=L['lift'], cliff=L['cliff'], bottomDark=L['bottom_dark'], hueBias=L['hue_bias'], hueSharp=L['hue_sharp'],
                relief=1.0, ao=1.0, highlight=L['highlight'], groundTint=L['ground_tint'], rampA=a, rampB=b)


def update_manifest(entry, s):
    """Add or replace one shape in the playground's manifests and refresh the looks.
    A draft shape also goes into manifest.json as a stand-in until its full version exists."""
    files = ['manifest-draft.json', 'manifest.json'] if s == 1 else ['manifest.json']
    for fname in files:
        path = PLAY / fname
        M = json.loads(path.read_text()) if path.exists() else dict(screen=dict(w=W, h=H), shapes=[])
        if entry:
            old = [i for i, x in enumerate(M['shapes']) if x['name'] == entry['name']]
            if old and fname == 'manifest.json' and s == 1 and M['shapes'][old[0]]['s'] >= 2:
                pass                                        # keep the better version
            elif old:
                M['shapes'][old[0]] = entry
            else:
                M['shapes'].append(entry)
        names = {x['name'] for x in M['shapes']}
        M['favourites'] = [dict(shape=f'{g}-s{sd}', look=lk) for g, sd, lk in FAVOURITES if f'{g}-s{sd}' in names]
        M['looks'] = {n: look_json(n) for n in LOOKS}
        M['knobs'] = {k: dict(default=d, min=lo, max=hi, label=lab) for k, (d, lo, hi, lab) in KNOBS.items()}
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(M, indent=1))
        os.replace(tmp, path)                               # never a half-written file


def export_playground(s):
    for geom, seed, _ in FAVOURITES:
        t0 = time.time()
        entry = export_maps(f'{geom}-s{seed}', GEOMS[geom], seed, s)
        entry.update(seed=seed, knobs=clean_knobs({}), flow=export_flow(f'{geom}-s{seed}', GEOMS[geom], seed))
        update_manifest(entry, s)
        print(f'maps {geom} s{seed}: {time.time() - t0:.0f} s')


def new_shape(seed, knobs):
    """Make a new shape for the playground: draft quality first, then full. The
    PHASE / READY lines are read by serve.py to show progress."""
    k = clean_knobs(knobs)
    name = shape_name(seed, k)
    G = geom_with_knobs(k)
    print('NAME', name, flush=True)
    flow = None
    for s, q in ((1, 'draft'), (2, 'full')):
        print('PHASE', q, flush=True)
        entry = export_maps(name, G, seed, s)
        flow = flow or export_flow(name, G, seed)
        entry.update(seed=seed, knobs=k, flow=flow)
        update_manifest(entry, s)
        print('READY', name, q, flush=True)


def build_full(names=None):
    """Full-quality (x2) maps for the shapes in manifest-draft.json (all of them, or the ones
    named) that manifest.json doesn't have at full quality yet. A few minutes per shape; the
    slow part is cached in renders/.cache."""
    draft = json.loads((PLAY / 'manifest-draft.json').read_text())
    unknown = set(names or []) - {e['name'] for e in draft['shapes']}
    if unknown:
        raise SystemExit('not in playground/manifest-draft.json: ' + ', '.join(sorted(unknown)))
    full_path = PLAY / 'manifest.json'
    if not full_path.exists():                  # start from the drafts, so the page lists every shape meanwhile
        full_path.write_text(json.dumps(draft, indent=1))
    have = {e['name'] for e in json.loads(full_path.read_text())['shapes'] if e['s'] >= 2}
    todo = [e for e in draft['shapes'] if (not names or e['name'] in names) and e['name'] not in have]
    for e in todo:
        t0 = time.time()
        k = clean_knobs(e.get('knobs'))
        G = geom_with_knobs(k)
        entry = export_maps(e['name'], G, e['seed'], 2)
        entry.update(seed=e['seed'], knobs=k, flow=e.get('flow') or export_flow(e['name'], G, e['seed']))
        update_manifest(entry, 2)
        print(f"full {e['name']}: {time.time() - t0:.0f} s", flush=True)
    if not todo:
        print('every shape asked for already has full-quality maps')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--geom', default='marble', choices=list(GEOMS))
    ap.add_argument('--seeds', type=int, nargs='+', default=[1])
    ap.add_argument('--looks', nargs='+', default=list(LOOKS), choices=list(LOOKS))
    ap.add_argument('--draft', action='store_true', help='no supersampling (about 4x faster)')
    ap.add_argument('--playground', action='store_true', help='export the favourite shapes for playground/index.html')
    ap.add_argument('--new-shape', action='store_true', help='make one new playground shape (uses --seed, --knobs)')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--knobs', default='{}', help='JSON, see KNOBS')
    ap.add_argument('--refresh-looks', action='store_true', help='rewrite the looks in the playground manifests')
    ap.add_argument('--flows', action='store_true', help='export the swirl flow of every playground shape (for animation)')
    ap.add_argument('--full', nargs='*', metavar='NAME',
                    help="full-quality maps for the playground's draft shapes (all, or the ones named)")
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    s = 1 if a.draft else 2
    if a.full is not None:
        return build_full(a.full)
    if a.playground:
        return export_playground(s)
    if a.new_shape:
        return new_shape(a.seed, json.loads(a.knobs))
    if a.flows:
        return add_flows()
    if a.refresh_looks:
        update_manifest(None, 1)
        return print('looks refreshed')
    paths = []
    for seed in a.seeds:
        t0 = time.time()
        B = make_geometry(a.geom, seed, s)
        print(f'geometry {a.geom} s{seed}: {time.time() - t0:.0f} s')
        for name in a.looks:
            t0 = time.time()
            p = OUT / f'{a.geom}-s{seed}-{name}.png'
            apply_look(B, look(name)).save(p)
            paths.append(p)
            print(f'  wrote {p.name} ({time.time() - t0:.0f} s)')
    sheet(paths)


if __name__ == '__main__':
    main()
