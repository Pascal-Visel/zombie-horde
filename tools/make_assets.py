#!/usr/bin/env python3
"""Draws every sprite of the game and packs them into assets/game.pak (+ ids.blood)."""
import math, random, struct, os
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = 4  # supersampling
sprites, ids = [], []

def add(name, img, px=None, py=None):
    img = img.convert("RGBA")
    if px is None: px, py = img.width // 2, img.height // 2
    if name: ids.append((name, len(sprites)))
    sprites.append((img, px, py))

def canvas(w, h): 
    im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0)); return im, ImageDraw.Draw(im)

def down(im): return im.resize((im.width // S, im.height // S), Image.LANCZOS)
def P(*v): return [x * S for x in v]

def ell(d, cx, cy, rx, ry, fill, outline=(8, 8, 10, 255), w=1.2):
    d.ellipse(P(cx - rx, cy - ry, cx + rx, cy + ry), fill=fill, outline=outline, width=int(w * S) if outline else 0)

def line(d, pts, fill, w):
    pts = [(x * S, y * S) for x, y in pts]
    d.line(pts, fill=fill, width=int(w * S), joint="curve")
    r = w * S / 2
    for x, y in (pts[0], pts[-1]): d.ellipse([x - r, y - r, x + r, y + r], fill=fill)

def limb(d, pts, col, w):
    line(d, pts, (8, 8, 10, 255), w + 2); line(d, pts, col, w)

def shade(im, amt=70):
    """Soft top-left light and bottom-right shadow inside the silhouette."""
    a = im.getchannel("A")
    off = 3 * S
    hi = ImageChops.subtract(a, ImageChops.offset(a, off, off)).filter(ImageFilter.GaussianBlur(S))
    lo = ImageChops.subtract(a, ImageChops.offset(a, -off, -off)).filter(ImageFilter.GaussianBlur(S))
    for mask, col, k in ((hi, (190, 205, 235), amt), (lo, (0, 0, 8), amt + 40)):
        layer = Image.new("RGBA", im.size, col + (0,))
        layer.putalpha(ImageChops.multiply(mask, a).point(lambda v: v * k // 255))
        im = Image.alpha_composite(im, layer)
    return im

def speckle(im, rng, n, colors, rmin=.5, rmax=1.6):
    layer = Image.new("RGBA", im.size, (0, 0, 0, 0)); d = ImageDraw.Draw(layer)
    a = im.getchannel("A")
    done = 0
    for _ in range(n * 8):
        x, y = rng.randrange(im.width), rng.randrange(im.height)
        if a.getpixel((x, y)) < 200: continue
        r = rng.uniform(rmin, rmax) * S
        d.ellipse([x - r, y - r, x + r, y + r], fill=rng.choice(colors))
        done += 1
        if done >= n: break
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), a))
    return Image.alpha_composite(im, layer)

# ---------------------------------------------------------------- ground
def background():
    rng = random.Random(7)
    W, H = 400, 920
    noise = Image.effect_noise((W, H), 34).convert("L")
    big = Image.effect_noise((W // 16, H // 16), 70).resize((W, H), Image.BICUBIC)
    base = Image.merge("RGB", [ImageChops.add(noise.point(lambda v, k=k: int(v * .22) + k), big.point(lambda v: int(v * .14)), 1, -14) for k in (30, 30, 35)]).convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    # sidewalks
    for x0, x1 in ((0, 42), (W - 42, W)):
        d.rectangle([x0, 0, x1, H], fill=(62, 60, 60, 210))
        for y in range(0, H, 38):
            d.line([x0, y, x1, y + rng.randint(-2, 2)], fill=(28, 27, 28, 230), width=2)
    for x in (43, W - 44): d.line([x, 0, x, H], fill=(96, 92, 86, 255), width=4); d.line([x + (3 if x < 100 else -3), 0, x + (3 if x < 100 else -3), H], fill=(8, 8, 10, 190), width=3)
    # worn lane markings
    for y in range(10, H, 92):
        d.rectangle([W // 2 - 4, y, W // 2 + 3, y + 48], fill=(176, 150, 72, 150))
    for _ in range(900):
        x, y = W // 2 + rng.randint(-5, 5), rng.randrange(H)
        d.ellipse([x - 2, y - 2, x + 2, y + 2], fill=(44, 44, 48, 190))
    # cracks
    for _ in range(46):
        x, y = rng.randrange(W), rng.randrange(H); ang = rng.uniform(0, 6.28)
        for _ in range(rng.randint(8, 26)):
            ang += rng.uniform(-.7, .7); nx, ny = x + math.cos(ang) * 6, y + math.sin(ang) * 6
            d.line([x, y, nx, ny], fill=(6, 6, 8, rng.randint(120, 210)), width=rng.choice([1, 1, 2])); x, y = nx, ny
    # old blood, oil, puddles
    for col, n in (((70, 6, 8), 14), ((4, 4, 6), 10)):
        for _ in range(n):
            x, y = rng.randrange(W), rng.randrange(H)
            for _ in range(22):
                r = rng.randint(2, 11); ox, oy = rng.gauss(0, 12), rng.gauss(0, 12)
                d.ellipse([x + ox - r, y + oy - r, x + ox + r, y + oy + r], fill=col + (60,))
    for _ in range(520):
        x, y = rng.randrange(W), rng.randrange(H); r = rng.choice([1, 1, 1, 2, 3])
        g = rng.randint(50, 110); d.ellipse([x - r, y - r + 1, x + r, y + r + 1], fill=(5, 5, 7, 200)); d.ellipse([x - r, y - r, x + r, y + r - 1], fill=(g, g - 4, g - 8, 255))
    base = Image.alpha_composite(base, ov)
    # wrecked cars on the sidewalks, a manhole and lamp posts
    def car(col):
        im, d = canvas(58, 104)
        d.rounded_rectangle(P(6, 6, 52, 98), radius=14 * S, fill=col, outline=(5, 5, 6, 255), width=2 * S)
        d.rounded_rectangle(P(12, 28, 46, 74), radius=8 * S, fill=(18, 22, 28, 255), outline=(5, 5, 6, 255), width=S)
        d.rounded_rectangle(P(14, 40, 44, 66), radius=5 * S, fill=tuple(int(c * .85) for c in col[:3]) + (255,))
        for x, y in ((3, 18), (49, 18), (3, 70), (49, 70)): d.rounded_rectangle(P(x, y, x + 6, y + 18), radius=2 * S, fill=(10, 10, 10, 255))
        for _ in range(5):
            x, y = rng.randint(14, 40), rng.randint(30, 60)
            d.line(P(x, y, x + rng.randint(-12, 12), y + rng.randint(-12, 12)), fill=(150, 170, 190, 150), width=S)
        im = shade(im, 90)
        im = speckle(im, rng, 110, [(90, 45, 20, 150), (20, 14, 10, 170), (60, 30, 14, 130)])
        return down(im)
    for x, y, a, col in ((-12, 120, 14, (104, 40, 34, 255)), (354, 290, -21, (44, 58, 74, 255)), (-8, 430, -8, (66, 70, 46, 255)), (356, 620, 9, (96, 92, 88, 255)), (-16, 720, 24, (40, 46, 56, 255))):
        c = car(col).rotate(a, expand=True, resample=Image.BICUBIC)
        sh = Image.new("RGBA", c.size, (0, 0, 0, 0)); sh.putalpha(c.getchannel("A").point(lambda v: v * 150 // 255))
        base.alpha_composite(sh.filter(ImageFilter.GaussianBlur(3)), (x + 7 if x > 0 else 0, y + 9))
        layer = Image.new("RGBA", base.size, (0, 0, 0, 0)); layer.paste(c, (x, y), c); base = Image.alpha_composite(base, layer)
    im, d = canvas(44, 44)
    ell(d, 22, 22, 19, 19, (46, 44, 42, 255), w=2); ell(d, 22, 22, 13, 13, (38, 36, 36, 255), w=1)
    for i in range(-9, 10, 6): d.line(P(22 + i, 12, 22 + i, 32), fill=(15, 15, 15, 255), width=2 * S)
    base.alpha_composite(down(im), (110, 330))
    return base

add("SPR_BG", background(), 0, 0)

# ---------------------------------------------------------------- barricade
def barricade(damage):
    rng = random.Random(11 + damage)
    im, d = canvas(400, 62)
    for i in range(12):
        x = i * 34 - 4
        if damage == 2 and i in (3, 8): continue
        y = 26 + rng.randint(-3, 3)
        d.rounded_rectangle(P(x, y, x + 36, y + 24), radius=9 * S, fill=(104, 92, 62, 255), outline=(14, 12, 8, 255), width=2 * S)
        d.line(P(x + 8, y + 8, x + 28, y + 9), fill=(70, 60, 40, 255), width=S)
    for i in range(7):
        x = 10 + i * 58 + rng.randint(-6, 6)
        if damage and i % 3 == damage - 1: 
            limb(d, [(x, 40), (x + 18, 12)], (92, 62, 36, 255), 7); continue
        tilt = rng.randint(-9, 9)
        d.polygon(P(x, 16 + tilt, x + 50, 16 - tilt, x + 50, 27 - tilt, x, 27 + tilt), fill=(112, 76, 44, 255), outline=(14, 9, 5, 255), width=2 * S)
        for nx in (x + 5, x + 44): ell(d, nx, 21.5 + (tilt if nx < x + 20 else -tilt) * .8, 2, 2, (150, 150, 155, 255), w=.6)
    for x in range(0, 400, 16):
        d.line(P(x, 16 + 4 * math.sin(x), x + 16, 16 + 4 * math.sin(x + 16)), fill=(135, 138, 146, 255), width=S)
        d.line(P(x + 6, 11, x + 10, 21), fill=(160, 163, 170, 255), width=S)
    im = shade(im, 80)
    im = speckle(im, rng, 90 + damage * 170, [(10, 8, 6, 150), (96, 10, 12, 160)], .6, 2.0)
    return down(im)

for k in range(3): add("SPR_WALL" if k == 0 else None, barricade(k), 0, 31)

# ---------------------------------------------------------------- zombies (facing down)
def zombie(kind, frame, seed):
    rng = random.Random(seed)
    size = {0: 70, 1: 64, 2: 96, 3: 74, 4: 78, 5: 178}[kind]
    skin = {0: (146, 178, 118), 1: (192, 170, 132), 2: (136, 152, 130), 3: (150, 196, 88), 4: (210, 150, 110), 5: (164, 116, 120)}[kind] + (255,)
    shirt = {0: (82, 100, 136), 1: (164, 62, 52), 2: (96, 88, 82), 3: (92, 114, 66), 4: (134, 94, 54), 5: (76, 58, 74)}[kind] + (255,)
    im, d = canvas(size, size)
    c = size / 2; k = size / 56
    sw = [0, 1, 0, -1][frame]
    def q(x, y): return (c + x * k, c + y * k)
    wide = {0: 1.0, 1: .82, 2: 1.35, 3: .95, 4: 1.1, 5: 1.25}[kind]
    # legs trail upward
    for s in (-1, 1):
        limb(d, [q(s * 6 * wide, -6), q(s * 7 * wide, -17 + s * sw * 5)], (40, 40, 46, 255), 6.5 * k)
        ell(d, *q(s * 7 * wide, -18 + s * sw * 5), 3.6 * k, 4.2 * k, (22, 20, 20, 255))
    # torso
    ell(d, *q(sw * 1.2, -3), 14 * wide * k, 10.5 * k, shirt, w=1.6)
    d.polygon([v * S for p in (q(-5, -6), q(3, -2), q(-2, 4), q(-7, 1)) for v in p], fill=skin)
    # reaching arms
    for s in (-1, 1):
        reach = 17 + s * sw * 3.5
        limb(d, [q(s * 12 * wide, -3), q(s * 15 * wide, 6), q(s * 8 * wide, reach)], skin, (5 if kind != 2 else 8.5) * k)
        line(d, [q(s * 12 * wide, -3), q(s * 14 * wide, 3)], shirt, 6.5 * k)
        for f in (-2.6, 0, 2.6): line(d, [q(s * 8 * wide, reach), q(s * 8 * wide + f, reach + 4.5)], (30, 40, 22, 255), 1.5 * k)
    # head
    hx, hy = q(sw * 1.6, 3)
    hr = {1: 7.6, 2: 7.4, 5: 9}.get(kind, 8.6) * k
    ell(d, hx, hy, hr, hr * 1.05, skin, w=1.4)
    for _ in range(int(5 + 3 * k)):
        a = rng.uniform(math.pi * 1.05, math.pi * 1.95)
        line(d, [(hx + math.cos(a) * hr * .4, hy + math.sin(a) * hr * .5), (hx + math.cos(a) * hr * 1.15, hy + math.sin(a) * hr * 1.15)], (26, 22, 20, 255), 1.3 * k)
    eye = {3: (190, 255, 60, 255), 4: (255, 150, 40, 255), 5: (255, 40, 30, 255)}.get(kind, (255, 222, 90, 255))
    for s in (-1, 1):
        ell(d, hx + s * hr * .4, hy + hr * .22, hr * .25, hr * .22, (20, 6, 6, 255), outline=None)
        ell(d, hx + s * hr * .4, hy + hr * .22, hr * .13, hr * .13, eye, outline=None)
    d.chord(P(hx - hr * .5, hy + hr * .42, hx + hr * .5, hy + hr * .95), 0, 180, fill=(48, 4, 6, 255))
    for t in (-.25, .1): d.polygon(P(hx + hr * t, hy + hr * .66, hx + hr * (t + .14), hy + hr * .66, hx + hr * (t + .07), hy + hr * .84), fill=(214, 204, 170, 255))
    if kind == 3:
        for _ in range(9): ell(d, *q(rng.uniform(-10, 10), rng.uniform(-10, 4)), 2.4 * k, 2.4 * k, (170, 230, 40, 255), w=.8)
    if kind == 4:
        ell(d, *q(sw * 1.2, -5), 12 * k, 9 * k, (190, 96, 56, 255), w=1.4)
        for _ in range(8): ell(d, *q(rng.uniform(-9, 9), rng.uniform(-11, 0)), 2.6 * k, 2.6 * k, (255, 170, 60, 255), w=.8)
    if kind == 2:
        for s in (-1, 1): ell(d, *q(s * 15, -4), 6.5 * k, 6.5 * k, (78, 80, 88, 255), w=1.4)
    if kind == 5:
        for s in (-1, 1):
            for i, (ax, ay) in enumerate(((15, -8), (19, -2), (20, 5))):
                d.polygon([v * S for p in (q(s * (ax - 4), ay - 2), q(s * (ax + 7 - i), ay - 8), q(s * ax, ay + 3)) for v in p], fill=(206, 196, 168, 255), outline=(20, 10, 10, 255))
        for i in range(4): line(d, [q(-9, -10 + i * 3.2), q(9, -10 + i * 3.2)], (190, 40, 36, 255), 1.0 * k)
    im = shade(im, 85)
    im = speckle(im, rng, int(26 * k * k), [(92, 6, 10, 210), (60, 4, 6, 180), (20, 30, 14, 140)], .5 * k, 1.5 * k)
    return down(im)

def corpse(kind):
    rng = random.Random(900 + kind)
    z = zombie(kind, 1, 40 + kind).rotate(rng.choice([-1, 1]) * 35, resample=Image.BICUBIC)
    w = z.width + 30
    out = Image.new("RGBA", (w, w), (0, 0, 0, 0)); d = ImageDraw.Draw(out)
    for _ in range(int(40 + z.width / 2)):
        r = rng.uniform(2, z.width / 9); x, y = w / 2 + rng.gauss(0, z.width / 6), w / 2 + rng.gauss(0, z.width / 7)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(84, 4, 8, 150))
    r, g, b, a = z.split()
    dead = Image.merge("RGBA", [r.point(lambda v: v * 55 // 100), g.point(lambda v: v * 46 // 100), b.point(lambda v: v * 46 // 100), a.point(lambda v: v * 235 // 255)])
    out.alpha_composite(dead, (15, 15))
    return out

ids.append(("SPR_ZOMBIE", len(sprites)))
for kind in range(6):
    for f in range(4): add(None, zombie(kind, f, 40 + kind))
    add(None, corpse(kind))

# ---------------------------------------------------------------- people with guns (facing up)
def gunner(weapon, jacket, cap, skin=(208, 160, 120, 255)):
    im, d = canvas(96, 96)
    c = 48
    gun = (34, 36, 42, 255); metal = (112, 118, 130, 255); wood = (118, 74, 40, 255)
    for s in (-1, 1): ell(d, c + s * 8, c + 13, 5, 7, (30, 28, 30, 255))
    ell(d, c, c + 4, 17, 12, jacket, w=1.8)
    d.rounded_rectangle(P(c - 9, c + 6, c + 9, c + 20), radius=5 * S, fill=(70, 66, 44, 255), outline=(10, 10, 8, 255), width=S)
    if weapon == 0:
        limb(d, [(c - 14, c + 2), (c - 6, c - 16)], jacket, 6); limb(d, [(c + 14, c + 2), (c + 4, c - 16)], jacket, 6)
        d.rounded_rectangle(P(c - 3, c - 32, c + 3, c - 15), radius=S, fill=gun, outline=(5, 5, 6, 255), width=S)
        d.line(P(c, c - 31, c, c - 20), fill=metal, width=S)
    else:
        limb(d, [(c - 14, c + 3), (c - 11, c - 8), (c - 2, c - 20)], jacket, 6.5)
        limb(d, [(c + 14, c + 3), (c + 12, c - 2), (c + 4, c - 6)], jacket, 6.5)
        def box(x0, y0, x1, y1, col): d.rounded_rectangle(P(c + x0, c + y0, c + x1, c + y1), radius=S, fill=col, outline=(5, 5, 6, 255), width=S)
        if weapon == 1:
            box(-2, -40, 3, -12, metal); box(-4, -28, 5, -18, wood); box(-3, -12, 4, 6, wood)
        elif weapon == 2:
            box(-1, -42, 2, -26, gun); box(-4, -28, 5, -2, gun); box(-9, -16, -4, -8, gun); box(-3, -2, 4, 9, gun); d.line(P(c + .5, c - 27, c + .5, c - 5), fill=metal, width=2 * S)
        elif weapon == 3:
            for x in (-4, 0, 4): box(x - 1.5, -44, x + 1.5, -18, metal)
            box(-7, -20, 8, 4, gun); box(8, -14, 17, 0, (84, 96, 52, 255)); box(-6, -36, 7, -32, gun)
        else:
            box(-6, -40, 7, 14, (78, 90, 52, 255)); box(-8, -44, 9, -37, gun); box(-8, 10, 9, 16, gun)
            d.polygon(P(c - 5, c - 44, c + .5, c - 47, c + 6, c - 44), fill=(200, 60, 40, 255))
    ell(d, c - 3 if weapon == 0 else c - 2, c - 17 if weapon == 0 else c - 20, 3.6, 3.6, skin)
    ell(d, c + 3 if weapon == 0 else c + 4, c - 15 if weapon == 0 else c - 6, 3.6, 3.6, skin)
    ell(d, c, c + 1, 9.5, 9.5, cap, w=1.8)
    d.pieslice(P(c - 8, c - 13, c + 8, c + 1), 200, 340, fill=tuple(int(v * .7) for v in cap[:3]) + (255,))
    ell(d, c - 3, c - 1, 2.6, 2.6, tuple(min(255, v + 60) for v in cap[:3]) + (255,), outline=None)
    return down(shade(im, 90))

def angles(img):
    """17 poses: index 8 points straight up, one step = 10 degrees, clockwise."""
    for i in range(17):
        yield img.rotate(-(i - 8) * 10, resample=Image.BICUBIC, center=(img.width / 2, img.height / 2))

ids.append(("SPR_HERO", len(sprites)))
for w in range(5):
    for a in angles(gunner(w, (58, 88, 120, 255), (178, 44, 36, 255))): add(None, a)
ids.append(("SPR_MERC", len(sprites)))
for a in angles(gunner(2, (72, 84, 52, 255), (58, 66, 40, 255))): add(None, a)

def turret_base():
    im, d = canvas(64, 64)
    for a in (30, 150, 270): limb(d, [(32, 32), (32 + 27 * math.cos(math.radians(a)), 32 - 27 * math.sin(math.radians(a)))], (78, 82, 90, 255), 6)
    ell(d, 32, 32, 17, 17, (96, 92, 60, 255), w=2)
    for i in range(8): ell(d, 32 + 13 * math.cos(i * math.pi / 4), 32 + 13 * math.sin(i * math.pi / 4), 1.6, 1.6, (160, 160, 150, 255), w=.5)
    return down(shade(im))
def turret_head():
    im, d = canvas(72, 72)
    for x in (-5, 5): d.rounded_rectangle(P(36 + x - 2.2, 6, 36 + x + 2.2, 34), radius=S, fill=(130, 136, 148, 255), outline=(8, 8, 10, 255), width=S); d.rectangle(P(36 + x - 3, 4, 36 + x + 3, 10), fill=(40, 42, 48, 255))
    d.rounded_rectangle(P(24, 28, 48, 50), radius=7 * S, fill=(150, 112, 34, 255), outline=(10, 8, 4, 255), width=2 * S)
    ell(d, 36, 40, 5, 5, (240, 60, 40, 255), w=1.2)
    return down(shade(im))
add("SPR_TURRET_BASE", turret_base())
ids.append(("SPR_TURRET", len(sprites)))
for a in angles(turret_head()): add(None, a)

# ---------------------------------------------------------------- props and effects
def barrel():
    im, d = canvas(36, 36)
    ell(d, 18, 18, 15, 15, (104, 46, 30, 255), w=2); ell(d, 18, 18, 11, 11, (28, 14, 8, 255), w=1.5)
    return down(shade(speckle(im, random.Random(3), 30, [(40, 20, 10, 200)])))
add("SPR_BARREL", barrel())

ids.append(("SPR_FIRE", len(sprites)))
for f in range(4):
    rng = random.Random(70 + f); im, d = canvas(40, 48)
    for col, sc in (((255, 80, 10, 190), 1.0), ((255, 160, 20, 230), .68), ((255, 236, 140, 255), .36)):
        for _ in range(5):
            x = 20 + rng.uniform(-7, 7) * sc; h = rng.uniform(16, 34) * sc
            d.polygon(P(x - 7 * sc, 34, x + rng.uniform(-5, 5), 34 - h, x + 7 * sc, 34), fill=col)
        d.ellipse(P(20 - 10 * sc, 34 - 7 * sc, 20 + 10 * sc, 34 + 7 * sc), fill=col)
    add(None, down(im.filter(ImageFilter.GaussianBlur(S * .8))), 20, 34)

ids.append(("SPR_SPLAT", len(sprites)))
for i in range(4):
    rng = random.Random(200 + i); im, d = canvas(64, 64)
    for _ in range(11):
        r = rng.uniform(3, 9); x, y = 32 + rng.gauss(0, 6), 32 + rng.gauss(0, 6); ell(d, x, y, r, r, (112, 6, 10, 190), outline=None)
    for _ in range(26):
        a = rng.uniform(0, 6.28); l = rng.uniform(9, 30); x, y = 32 + math.cos(a) * l, 32 + math.sin(a) * l; r = rng.uniform(.8, 2.6)
        ell(d, x, y, r, r, (124, 8, 12, 200), outline=None)
        if rng.random() < .4: d.line(P(32 + math.cos(a) * 6, 32 + math.sin(a) * 6, x, y), fill=(100, 4, 8, 150), width=S)
    add(None, down(im))

def coin():
    im, d = canvas(16, 16); ell(d, 8, 8, 7, 7, (232, 178, 40, 255), outline=(90, 56, 0, 255)); ell(d, 8, 8, 4, 4, (255, 216, 92, 255), outline=(160, 110, 10, 255), w=.8); return down(im)
add("SPR_COIN", coin())

def heart():
    im, d = canvas(18, 18); col = (228, 52, 60, 255)
    ell(d, 6, 7, 4.6, 4.6, col, outline=None); ell(d, 12, 7, 4.6, 4.6, col, outline=None); d.polygon(P(1.7, 8.6, 16.3, 8.6, 9, 16.5), fill=col)
    return down(im)
add("SPR_HEART", heart())

ids.append(("SPR_ICON", len(sprites)))
for w in range(5):
    fig = gunner(w, (0, 0, 0, 0), (0, 0, 0, 0))
    # side view icons drawn separately
    im, d = canvas(84, 34)
    gun = (176, 184, 198, 255); dark = (84, 90, 104, 255); wood = (150, 96, 52, 255)
    def box(x0, y0, x1, y1, col): d.rounded_rectangle(P(x0, y0, x1, y1), radius=2 * S, fill=col, outline=(10, 10, 14, 255), width=S)
    if w == 0:
        d.polygon(P(32, 16, 43, 16, 39, 31, 29, 31), fill=dark, outline=(10, 10, 14, 255)); box(28, 8, 60, 17, gun)
    elif w == 1:
        d.polygon(P(4, 18, 26, 12, 28, 20, 8, 29), fill=wood, outline=(10, 10, 14, 255)); box(24, 11, 50, 20, dark); box(48, 11, 80, 15, gun); box(48, 16, 78, 19, gun); box(52, 15, 66, 22, wood)
    elif w == 2:
        d.polygon(P(4, 14, 22, 12, 22, 20, 6, 26), fill=dark, outline=(10, 10, 14, 255)); box(20, 10, 56, 20, gun); box(56, 12, 78, 16, dark); d.polygon(P(38, 19, 47, 19, 52, 32, 43, 32), fill=dark, outline=(10, 10, 14, 255)); box(30, 5, 44, 10, dark)
    elif w == 3:
        for y in (9, 14, 19): box(44, y, 82, y + 3, gun)
        box(10, 8, 46, 24, dark); box(20, 22, 38, 32, (104, 122, 62, 255)); box(4, 12, 12, 20, gun); box(68, 8, 72, 23, dark)
    else:
        box(8, 9, 68, 21, (108, 126, 70, 255)); box(4, 7, 12, 23, dark); d.polygon(P(68, 7, 82, 15, 68, 23), fill=(214, 70, 46, 255), outline=(10, 10, 14, 255)); box(30, 20, 36, 30, dark); box(46, 20, 51, 28, dark)
    add(None, down(shade(im, 60)))

# ---------------------------------------------------------------- lettering
def font_file(*names):
    for n in names:
        if os.path.exists(n): return n
    raise SystemExit("no font found")
BOLD = font_file("/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")

CHARS = "".join(chr(i) for i in range(32, 127)) + "ÄÖÜäöüß"
for name, px in (("SPR_FONT_S", 13), ("SPR_FONT_M", 19), ("SPR_FONT_L", 34)):
    ids.append((name, len(sprites)))
    f = ImageFont.truetype(BOLD, px)
    asc, desc = f.getmetrics()
    for ch in CHARS:
        adv = max(1, round(f.getlength(ch)))
        im = Image.new("RGBA", (adv + 2, asc + desc), (255, 255, 255, 0))
        mask = Image.new("L", im.size, 0); ImageDraw.Draw(mask).text((1, 0), ch, font=f, fill=255)
        im.putalpha(mask)
        add(None, im, adv, asc // 2 + 1)

def title():
    W, H = 380, 190
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    f1, f2 = ImageFont.truetype(BOLD, 78), ImageFont.truetype(BOLD, 92)
    for text, f, y, top, bot in (("ZOMBIE", f1, 0, (196, 236, 110), (70, 120, 40)), ("HORDE", f2, 76, (255, 96, 70), (130, 6, 10))):
        mask = Image.new("L", (W, H), 0); d = ImageDraw.Draw(mask)
        x = (W - d.textlength(text, font=f)) / 2
        d.text((x, y), text, font=f, fill=255)
        rng = random.Random(len(text))
        for _ in range(14):  # drips
            dx = rng.randint(int(x) + 6, int(W - x) - 6)
            col = [yy for yy in range(y, min(H, y + 110)) if mask.getpixel((dx, yy)) > 200]
            if col:
                l = rng.randint(8, 24); d.line([dx, col[-1] - 2, dx, col[-1] + l], fill=255, width=4); d.ellipse([dx - 3, col[-1] + l - 3, dx + 3, col[-1] + l + 3], fill=255)
        grad = Image.new("RGBA", (W, H))
        gd = ImageDraw.Draw(grad)
        for yy in range(H):
            t = max(0, min(1, (yy - y - 20) / 75))
            gd.line([0, yy, W, yy], fill=tuple(int(a + (b - a) * t) for a, b in zip(top, bot)) + (255,))
        glow = Image.new("RGBA", (W, H), bot + (0,)); glow.putalpha(mask.filter(ImageFilter.GaussianBlur(9)))
        out = Image.alpha_composite(out, glow)
        edge = Image.new("RGBA", (W, H), (8, 4, 4, 0)); edge.putalpha(mask.filter(ImageFilter.MaxFilter(7)))
        out = Image.alpha_composite(out, edge)
        grad.putalpha(mask)
        out = Image.alpha_composite(out, grad)
    return out
add("SPR_TITLE", title())

# ---------------------------------------------------------------- pack
with open(os.path.join(ROOT, "assets", "game.pak"), "wb") as fh:
    fh.write(b"ZPAK" + struct.pack("<I", len(sprites)))
    for im, px, py in sprites: fh.write(struct.pack("<HHhh", im.width, im.height, px, py))
    for im, _, _ in sprites: fh.write(im.tobytes())
with open(os.path.join(ROOT, "ids.blood"), "w") as fh:
    fh.write("// Generated by tools/make_assets.py. Do not edit.\nnamespace zombie\n\n")
    for n, i in ids: fh.write(f"const {n}: u64 = {i}\n")
print(len(sprites), "sprites", os.path.getsize(os.path.join(ROOT, "assets", "game.pak")) // 1024, "KiB")
