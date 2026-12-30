#!/usr/bin/env python3
"""Draws every sprite of the game and packs them into assets/game.pak (+ ids.blood)."""
import math, random, struct, os
import numpy as np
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

# (roughness, metalness, clearcoat) of whatever is shaded next
MAT = [.7, 0.0, 0.0]
def material(rough, metal=0.0, coat=0.0): MAT[:] = [rough, metal, coat]

LIGHT = np.array([-.52, -.62, .59]); LIGHT /= np.linalg.norm(LIGHT)
HALF = LIGHT + np.array([0, 0, 1.0]); HALF /= np.linalg.norm(HALF)

def blur(a, r): return np.asarray(Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(r)), np.float32) / 255

def normals(height, strength):
    gy, gx = np.gradient(height)
    n = np.dstack([-gx * strength, -gy * strength, np.ones_like(height)])
    return n / np.linalg.norm(n, axis=2, keepdims=True)

def brdf(alb, n, rough, metal, coat):
    """Lambert plus GGX highlight; a flat surface keeps its albedo brightness."""
    ndl = np.clip(n @ LIGHT, 0, 1); ndh = np.clip(n @ HALF, 0, 1)
    flat = LIGHT[2]
    diffuse = (.46 + .54 * ndl / flat)[..., None] * alb * (1 - .55 * metal)[..., None]
    a2 = np.clip(rough, .08, 1) ** 4
    dist = a2 / (np.pi * (ndh ** 2 * (a2 - 1) + 1) ** 2 + 1e-6)
    f0 = .04 + (alb - .04) * metal[..., None]
    spec = np.clip(dist * .25, 0, 2.2)[..., None] * f0 * ndl[..., None] * 1.6
    env = metal[..., None] * alb * (.35 + .5 * np.clip(-n[..., 1] * 1.6 + .35, 0, 1))[..., None]
    out = diffuse + spec + env
    if coat > 0: out = out + (coat * np.clip(ndh, 0, 1) ** 90 * .75)[..., None]
    return out

def shade(im, amt=70):
    """Bevelled edges, a bumpy surface and physically based lighting inside the silhouette."""
    rough, metal, coat = MAT
    arr = np.asarray(im, np.float32) / 255
    alb, a = arr[..., :3], arr[..., 3]
    lum = alb @ np.array([.3, .59, .11], np.float32)
    solid = (a > .5).astype(np.float32)
    # dark outlines and seams sit lower, so they read as gaps between parts
    part = solid * (lum > .09)
    grain = np.random.default_rng(int(a.sum()) % 100000).random(a.shape).astype(np.float32)
    grain = blur(grain, S * .45) - .5
    height = blur(part, S * 2.4) * 2.0 + blur(part, S * .7) * .8 + lum * .25 + grain * rough * .35
    n = normals(height, S * 1.5 * amt / 70)
    r = np.clip(rough + grain * .5, .08, 1)
    out = brdf(alb, n, r, np.full(a.shape, metal, np.float32), coat)
    # ambient occlusion along the seams
    out *= (.72 + .28 * np.clip(blur(part, S * 1.6) * 1.35, 0, 1))[..., None]
    res = np.dstack([np.clip(out, 0, 1), a])
    return Image.fromarray((res * 255 + .5).astype(np.uint8), "RGBA")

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
WET = []

def surface(base, seed, wet_count, wear=1.0):
    """Litter, then a normal/roughness pass over the ground; puddles go into a mask for live reflections."""
    rng = random.Random(seed * 77)
    W, H = base.size
    ov = Image.new("RGBA", (W * 2, H * 2), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    def T(*v): return [x * 2 for x in v]
    for _ in range(int(110 * wear)):
        x, y, a = rng.randrange(W), rng.randrange(H), rng.uniform(0, 6.28); k = rng.randrange(5)
        c, sn = math.cos(a), math.sin(a)
        if k == 0:  # spent casings
            for i in range(rng.randint(1, 5)):
                ox, oy = x + rng.randint(-9, 9), y + rng.randint(-9, 9)
                d.line(T(ox, oy, ox + c * 3, oy + sn * 3), fill=(196, 160, 70, 255), width=3)
        elif k == 1:  # paper scraps
            d.polygon(T(x, y, x + 8 * c, y + 8 * sn, x + 8 * c - 6 * sn, y + 8 * sn + 6 * c, x - 6 * sn, y + 6 * c), fill=(150, 146, 132, 210), outline=(40, 38, 34, 255))
        elif k == 2:  # glass shards
            for _i in range(7):
                ox, oy = x + rng.gauss(0, 5), y + rng.gauss(0, 5)
                d.polygon(T(ox, oy, ox + 2.5, oy + 1, ox + .5, oy + 3), fill=(190, 214, 230, 170))
        elif k == 3:  # crushed can
            d.line(T(x, y, x + 7 * c, y + 7 * sn), fill=(20, 20, 22, 255), width=10)
            d.line(T(x, y, x + 7 * c, y + 7 * sn), fill=rng.choice([(150, 44, 40, 255), (60, 100, 140, 255), (150, 150, 156, 255)]), width=7)
        else:  # small rubble
            for _i in range(5):
                ox, oy, r = x + rng.gauss(0, 6), y + rng.gauss(0, 6), rng.uniform(1, 2.6)
                g = rng.randint(58, 104); d.ellipse(T(ox - r, oy - r, ox + r, oy + r), fill=(g, g - 4, g - 8, 255), outline=(10, 10, 10, 255))
    base = Image.alpha_composite(base, ov.resize((W, H), Image.LANCZOS))
    # puddles: irregular blobs
    mask = Image.new("L", (W, H), 0); md = ImageDraw.Draw(mask)
    for _ in range(wet_count):
        x, y = rng.randrange(60, W - 60), rng.randrange(40, H - 40)
        for _i in range(16):
            rx, ry = rng.randint(7, 22), rng.randint(4, 12)
            ox, oy = x + rng.gauss(0, 15), y + rng.gauss(0, 9)
            md.ellipse([ox - rx, oy - ry, ox + rx, oy + ry], fill=255)
    wet = np.asarray(mask.filter(ImageFilter.GaussianBlur(2.5)), np.float32) / 255
    arr = np.asarray(base, np.float32) / 255
    alb = arr[..., :3].copy()
    lum = alb @ np.array([.3, .59, .11], np.float32)
    gen = np.random.default_rng(seed)
    grain = blur(gen.random((H, W)).astype(np.float32), .8) - .5
    height = lum * 3.0 + grain * 2.6
    height = height * (1 - wet) + .5 * wet
    n = normals(height, 1.25)
    rough = .82 - wet * .75 + grain * .25
    alb *= (1 - .58 * wet)[..., None]
    out = brdf(alb, n, rough, np.zeros((H, W), np.float32), 0)
    # the night sky mirrored in the water
    yy, xx = np.mgrid[0:H, 0:W]
    ripple = blur(gen.random((H, W)).astype(np.float32), 5) * 2 - 1
    out += wet[..., None] * (np.array([.022, .038, .075]) + np.clip(ripple * 4 + .2, 0, 1)[..., None] * np.array([.014, .024, .042]))
    edge = np.clip(wet * (1 - wet) * 4, 0, 1)
    out += edge[..., None] * np.array([.045, .06, .09])
    out *= .88
    WET.append(Image.fromarray((wet * 255).astype(np.uint8), "L").resize((W // 2, H // 2), Image.BILINEAR))
    res = np.dstack([np.clip(out, 0, 1), np.ones((H, W))])
    return Image.fromarray((res * 255 + .5).astype(np.uint8), "RGBA")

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
        gap = (8, 8, 10, 230)
        for y in (26, 76): d.line(P(11, y, 47, y), fill=gap, width=S)
        for x in (9, 49): d.line(P(x, 34, x, 70), fill=gap, width=S)
        d.line(P(29, 9, 29, 24), fill=gap, width=S)
        for x in (10, 40): d.rounded_rectangle(P(x, 8, x + 8, 13), radius=S * 2, fill=(214, 214, 190, 255), outline=gap, width=S)
        for x in (11, 39): d.rectangle(P(x, 92, x + 8, 95), fill=(170, 30, 26, 255), outline=gap, width=S)
        for x in (1, 51): d.rounded_rectangle(P(x, 32, x + 6, 36), radius=S, fill=col, outline=gap, width=S)
        for x in (15, 40): d.line(P(x, 50, x + 3, 50), fill=(200, 204, 210, 255), width=S)
        for _ in range(5):
            x, y = rng.randint(14, 40), rng.randint(30, 60)
            d.line(P(x, y, x + rng.randint(-12, 12), y + rng.randint(-12, 12)), fill=(150, 170, 190, 150), width=S)
        material(.34, .25, .9)
        im = shade(im, 90)
        material(.7)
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

def soft_shadow(base, im, x, y):
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0)); sh.putalpha(im.getchannel("A").point(lambda v: v * 150 // 255))
    full = Image.new("RGBA", base.size, (0, 0, 0, 0))
    full.paste(sh, (x + 6, y + 7), sh); base = Image.alpha_composite(base, full.filter(ImageFilter.GaussianBlur(3)))
    full = Image.new("RGBA", base.size, (0, 0, 0, 0)); full.paste(im, (x, y), im)
    return Image.alpha_composite(base, full)

def ground(tone, seed, grain=.22):
    rng = random.Random(seed); W, H = 400, 920
    noise = Image.effect_noise((W, H), 34).convert("L"); big = Image.effect_noise((W // 16, H // 16), 70).resize((W, H), Image.BICUBIC)
    return Image.merge("RGB", [ImageChops.add(noise.point(lambda v, k=k: int(v * grain) + k), big.point(lambda v: int(v * .14)), 1, -14) for k in tone]).convert("RGBA"), rng

def cracks(d, rng, n, col=(6, 6, 8)):
    for _ in range(n):
        x, y = rng.randrange(400), rng.randrange(920); ang = rng.uniform(0, 6.28)
        for _ in range(rng.randint(6, 20)):
            ang += rng.uniform(-.7, .7); nx, ny = x + math.cos(ang) * 6, y + math.sin(ang) * 6
            d.line([x, y, nx, ny], fill=col + (rng.randint(110, 200),), width=1); x, y = nx, ny

def blotches(d, rng, col, n, alpha=60):
    for _ in range(n):
        x, y = rng.randrange(400), rng.randrange(920)
        for _ in range(20):
            r = rng.randint(2, 11); ox, oy = rng.gauss(0, 12), rng.gauss(0, 12)
            d.ellipse([x + ox - r, y + oy - r, x + ox + r, y + oy + r], fill=col + (alpha,))

def gas_station():
    base, rng = ground((44, 40, 38), 21)
    ov = Image.new("RGBA", base.size, (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    for y in range(0, 920, 80): d.line([0, y, 400, y], fill=(18, 16, 16, 180), width=2)
    for x in (100, 200, 300): d.line([x, 0, x, 920], fill=(18, 16, 16, 150), width=2)
    for y in (150, 480): d.rectangle([60, y, 340, y + 150], outline=(196, 150, 40, 150), width=4)
    cracks(d, rng, 30); blotches(d, rng, (4, 4, 6), 24); blotches(d, rng, (70, 6, 8), 9)
    base = Image.alpha_composite(base, ov)
    def pump():
        material(.3, .3, .7)
        im, d = canvas(40, 62)
        d.rounded_rectangle(P(3, 3, 37, 59), radius=6 * S, fill=(150, 36, 30, 255), outline=(8, 8, 8, 255), width=2 * S)
        d.rectangle(P(9, 10, 31, 26), fill=(40, 70, 66, 255), outline=(8, 8, 8, 255), width=S)
        d.rectangle(P(9, 32, 31, 40), fill=(220, 214, 196, 255))
        line(d, [(37, 22), (39, 40), (30, 52)], (10, 10, 10, 255), 3)
        return down(shade(speckle(im, rng, 60, [(60, 24, 10, 170)]), 80))
    for x, y in ((6, 170), (354, 170), (6, 500), (354, 500), (6, 250), (354, 580)): base = soft_shadow(base, pump(), x, y)
    for x in (0, 372):
        for y in (90, 350, 700):
            im, d = canvas(28, 90)
            d.rounded_rectangle(P(2, 2, 26, 88), radius=4 * S, fill=(196, 190, 176, 255), outline=(20, 18, 14, 255), width=2 * S)
            for k in range(6): d.rectangle(P(6, 8 + k * 13, 22, 14 + k * 13), fill=(150, 40, 36, 255))
            base = soft_shadow(base, down(shade(im)), x, y)
    return base

def cemetery():
    base, rng = ground((30, 36, 26), 33, .26)
    ov = Image.new("RGBA", base.size, (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    for y in range(-20, 940, 26):  # cobbled path
        for k in range(7):
            x = 118 + k * 24 + (12 if (y // 26) % 2 else 0) + rng.randint(-2, 2)
            g = rng.randint(52, 78); d.rounded_rectangle([x, y + rng.randint(-2, 2), x + 21, y + 22], radius=7, fill=(g, g - 3, g - 8, 215), outline=(12, 12, 10, 220))
    for _ in range(1400):
        x, y = rng.randrange(400), rng.randrange(920)
        if 112 < x < 292 and rng.random() < .85: continue
        d.line([x, y, x + rng.randint(-3, 3), y - rng.randint(3, 7)], fill=(70, 96, 48, 190), width=1)
    blotches(d, rng, (40, 26, 14), 22, 50); blotches(d, rng, (70, 6, 8), 7)
    base = Image.alpha_composite(base, ov)
    def stone(kind):
        material(.85)
        im, d = canvas(36, 52)
        d.ellipse(P(2, 30, 34, 50), fill=(46, 34, 22, 255))
        col = (118, 122, 126, 255)
        if kind == 0:
            d.rounded_rectangle(P(7, 5, 29, 36), radius=11 * S, fill=col, outline=(12, 12, 14, 255), width=2 * S)
            for y in (16, 21, 26): d.line(P(12, y, 24, y), fill=(62, 64, 70, 255), width=S)
        else:
            d.rectangle(P(14, 3, 22, 40), fill=col, outline=(12, 12, 14, 255), width=S); d.rectangle(P(6, 11, 30, 19), fill=col, outline=(12, 12, 14, 255), width=S)
        return down(shade(speckle(im, rng, 34, [(52, 70, 40, 200), (60, 60, 64, 200)]), 90))
    for x in (4, 50, 314, 360):
        for y in range(40, 900, 118):
            if rng.random() < .8: base = soft_shadow(base, stone(rng.randrange(2)).rotate(rng.randint(-12, 12), resample=Image.BICUBIC, expand=True), x + rng.randint(-5, 5), y + rng.randint(-14, 14))
    return base

def bridge():
    base, rng = ground((34, 34, 40), 45)
    ov = Image.new("RGBA", base.size, (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    for y in range(0, 920, 140): d.rectangle([44, y, 356, y + 7], fill=(12, 12, 14, 230)); d.line([44, y + 9, 356, y + 9], fill=(110, 112, 120, 160), width=2)
    for y in range(20, 920, 84):
        for x in (132, 264): d.rectangle([x, y, x + 5, y + 40], fill=(178, 178, 168, 130))
    cracks(d, rng, 34); blotches(d, rng, (70, 6, 8), 12); blotches(d, rng, (4, 4, 6), 8)
    for x0 in (0, 362):
        d.rectangle([x0, 0, x0 + 38, 920], fill=(8, 20, 34, 255))
        for _ in range(240):
            x, y = x0 + rng.randint(2, 30), rng.randrange(920)
            d.line([x, y, x + rng.randint(3, 9), y], fill=(52, 92, 128, rng.randint(90, 180)), width=1)
    for x in (40, 354):
        d.rectangle([x, 0, x + 6, 920], fill=(92, 96, 108, 255), outline=(10, 10, 14, 255))
        for y in range(0, 920, 46): d.rectangle([x - 3, y, x + 9, y + 9], fill=(130, 56, 34, 255), outline=(10, 8, 8, 255))
    return Image.alpha_composite(base, ov)

add("SPR_BG", surface(background(), 1, 13), 0, 0)
for i, (make, wet, wear) in enumerate(((gas_station, 10, 1.0), (cemetery, 7, .45), (bridge, 15, .8))):
    add(None, surface(make(), i + 2, wet, wear), 0, 0)
ids.append(("SPR_WET", len(sprites)))
for m in WET:
    im = Image.new("RGBA", m.size, (0, 0, 0, 0)); im.putalpha(m); add(None, im, 0, 0)

# ---------------------------------------------------------------- barricade
def barricade(damage):
    material(0.6, 0.3, 0)
    rg = random.Random(400 + damage)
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
    for x in range(int(12 * S), im.width - 12 * S, int(17 * S)):
        for y in range(2 * S, im.height, int(9 * S)):
            if im.getpixel((x, y))[3] > 220 and rg.random() < .55:
                d.ellipse([x - 1.5 * S, y - 1.5 * S, x + 1.5 * S, y + 1.5 * S], fill=(176, 180, 190, 255), outline=(14, 12, 12, 255), width=S // 2)
    for _ in range(90):
        x, y = rg.randrange(im.width), rg.randrange(im.height)
        if im.getpixel((x, y))[3] > 220:
            x2, y2 = x + rg.randint(-9, 9) * S, y + rg.randint(-3, 3) * S
            if 0 <= x2 < im.width and 0 <= y2 < im.height and im.getpixel((x2, y2))[3] > 220: d.line([x, y, x2, y2], fill=(188, 180, 160, 130), width=S // 2)
    im = shade(im, 80)
    im = speckle(im, rng, 90 + damage * 170, [(10, 8, 6, 150), (96, 10, 12, 160)], .6, 2.0)
    return down(im)

for k in range(3): add("SPR_WALL" if k == 0 else None, barricade(k), 0, 31)

# ---------------------------------------------------------------- zombies (facing down)
def zombie(kind, frame, seed):
    material(0.6, 0, 0.12)
    rng = random.Random(seed)
    size = {0: 70, 1: 64, 2: 96, 3: 74, 4: 78, 5: 178, 6: 76, 7: 72, 8: 90, 9: 44, 10: 180, 11: 190}[kind]
    skin = {0: (146, 178, 118), 1: (192, 170, 132), 2: (136, 152, 130), 3: (150, 196, 88), 4: (210, 150, 110), 5: (164, 116, 120), 6: (138, 164, 124), 7: (206, 196, 210), 8: (180, 126, 168), 9: (190, 140, 176), 10: (132, 168, 80), 11: (120, 128, 140)}[kind] + (255,)
    shirt = {0: (82, 100, 136), 1: (164, 62, 52), 2: (96, 88, 82), 3: (92, 114, 66), 4: (134, 94, 54), 5: (76, 58, 74), 6: (48, 62, 92), 7: (112, 60, 130), 8: (110, 70, 100), 9: (126, 84, 114), 10: (60, 78, 36), 11: (70, 74, 86)}[kind] + (255,)
    im, d = canvas(size, size)
    c = size / 2; k = size / 56
    sw = [0, 1, 0, -1][frame]
    def q(x, y): return (c + x * k, c + y * k)
    wide = {0: 1.0, 1: .82, 2: 1.35, 3: .95, 4: 1.1, 5: 1.25, 6: 1.15, 7: .85, 8: 1.3, 9: .9, 10: 1.4, 11: 1.45}[kind]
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
    hr = {1: 7.6, 2: 7.4, 5: 9, 9: 10, 10: 8, 11: 7}.get(kind, 8.6) * k
    ell(d, hx, hy, hr, hr * 1.05, skin, w=1.4)
    for _ in range(int(5 + 3 * k)):
        a = rng.uniform(math.pi * 1.05, math.pi * 1.95)
        line(d, [(hx + math.cos(a) * hr * .4, hy + math.sin(a) * hr * .5), (hx + math.cos(a) * hr * 1.15, hy + math.sin(a) * hr * 1.15)], (26, 22, 20, 255), 1.3 * k)
    eye = {3: (190, 255, 60, 255), 4: (255, 150, 40, 255), 5: (255, 40, 30, 255), 7: (220, 90, 255, 255), 10: (130, 255, 60, 255), 11: (90, 200, 255, 255)}.get(kind, (255, 222, 90, 255))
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
    if kind == 6:  # riot shield held in front
        d.rounded_rectangle([v * S for p in (q(-15, 8), q(15, 24)) for v in p], radius=int(4 * k * S), fill=(96, 112, 134, 255), outline=(10, 12, 18, 255), width=int(1.6 * S))
        d.rectangle([v * S for p in (q(-9, 11), q(9, 15)) for v in p], fill=(20, 30, 44, 255))
        line(d, [q(-13, 20), q(13, 20)], (232, 190, 40, 255), 2.2 * k)
    if kind == 7:  # gaping scream
        ell(d, hx, hy + hr * .75, hr * .55, hr * .62, (40, 0, 8, 255), w=1.2)
        for s in (-1, 1):
            for i in range(5): line(d, [(hx + s * hr * .8, hy - hr * .3), (hx + s * hr * (1.5 + i * .12), hy + (i - 2) * hr * .45)], (222, 214, 226, 255), 1.1 * k)
    if kind == 8:
        for bx, by, br in ((-9, -6, 7), (8, -8, 8), (0, 1, 5)): ell(d, *q(bx, by), br * k, br * k, (198, 134, 180, 255), w=1.4)
        line(d, [q(0, -13), q(-2, -4), q(2, 3), q(0, 8)], (70, 4, 20, 255), 2 * k)
    if kind == 10:
        for _ in range(16):
            ex, ey = rng.uniform(-15, 15), rng.uniform(-18, -1)
            ell(d, *q(ex, ey), 4 * k, 4.6 * k, (188, 232, 120, 255), w=1); ell(d, *q(ex, ey), 1.6 * k, 1.8 * k, (60, 90, 20, 255), outline=None)
    if kind == 11:
        for s in (-1, 1):
            d.rounded_rectangle([v * S for p in (q(s * 17 - 7, -12), q(s * 17 + 7, 4)) for v in p], radius=int(4 * S), fill=(118, 124, 138, 255), outline=(8, 8, 12, 255), width=int(2 * S))
            for i in (-8, -2): ell(d, *q(s * 17, i), 1.4 * k, 1.4 * k, (200, 205, 215, 255), outline=None)
        d.rounded_rectangle([v * S for p in (q(-10, -10), q(10, 1)) for v in p], radius=int(3 * S), fill=(90, 96, 108, 255), outline=(8, 8, 12, 255), width=int(2 * S))
        line(d, [q(-8, -4), q(8, -4)], (90, 200, 255, 255), 2 * k)
    im = shade(im, 85)
    im = speckle(im, rng, int(26 * k * k), [(92, 6, 10, 210), (60, 4, 6, 180), (20, 30, 14, 140)], .5 * k, 1.5 * k)
    return down(im)

def corpse(kind):
    material(0.45, 0, 0.3)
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
for kind in range(12):
    for f in range(4): add(None, zombie(kind, f, 40 + kind))
    add(None, corpse(kind))

# ---------------------------------------------------------------- people with guns (facing up)
def gunner(weapon, jacket, cap, skin=(208, 160, 120, 255)):
    material(0.55, 0.2, 0)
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
        elif weapon == 5:
            box(-3, -34, 4, 0, metal); box(-5, -38, 6, -32, (206, 120, 30, 255)); box(-12, 2, -3, 20, (190, 60, 40, 255)); box(4, 2, 13, 20, (190, 60, 40, 255))
            d.line(P(c - 7, c + 4, c, c - 6), fill=(12, 12, 12, 255), width=2 * S)
        elif weapon == 6:
            box(-4, -30, 5, 2, (58, 70, 98, 255))
            for y in (-36, -30, -24): box(-8, y, 9, y + 3, (110, 214, 255, 255))
            ell(d, c + .5, c - 42, 4.5, 4.5, (190, 240, 255, 255), w=1)
        elif weapon == 7:
            box(-2, -34, 3, 6, wood)
            line(d, [(c - 20, c - 22), (c - 10, c - 32), (c, c - 34), (c + 10, c - 32), (c + 20, c - 22)], gun, 3)
            d.line(P(c - 20, c - 22, c, c - 14, c + 20, c - 22), fill=(210, 210, 200, 255), width=S); box(0, -44, 1.6, -14, metal)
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
for w in range(8):
    for a in angles(gunner(w, (58, 88, 120, 255), (178, 44, 36, 255))): add(None, a)
ids.append(("SPR_MERC", len(sprites)))
for a in angles(gunner(2, (72, 84, 52, 255), (58, 66, 40, 255))): add(None, a)

def turret_base():
    material(0.4, 0.75, 0)
    im, d = canvas(64, 64)
    for a in (30, 150, 270): limb(d, [(32, 32), (32 + 27 * math.cos(math.radians(a)), 32 - 27 * math.sin(math.radians(a)))], (78, 82, 90, 255), 6)
    ell(d, 32, 32, 17, 17, (96, 92, 60, 255), w=2)
    for i in range(8): ell(d, 32 + 13 * math.cos(i * math.pi / 4), 32 + 13 * math.sin(i * math.pi / 4), 1.6, 1.6, (160, 160, 150, 255), w=.5)
    return down(shade(im))
def turret_head():
    material(0.32, 0.85, 0)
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
    material(0.45, 0.7, 0)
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
    material(0.25, 0.9, 0)
    im, d = canvas(16, 16); ell(d, 8, 8, 7, 7, (232, 178, 40, 255), outline=(90, 56, 0, 255)); ell(d, 8, 8, 4, 4, (255, 216, 92, 255), outline=(160, 110, 10, 255), w=.8); return down(im)
add("SPR_COIN", coin())

def heart():
    im, d = canvas(18, 18); col = (228, 52, 60, 255)
    ell(d, 6, 7, 4.6, 4.6, col, outline=None); ell(d, 12, 7, 4.6, 4.6, col, outline=None); d.polygon(P(1.7, 8.6, 16.3, 8.6, 9, 16.5), fill=col)
    return down(im)
add("SPR_HEART", heart())

material(.3, .85)
ids.append(("SPR_ICON", len(sprites)))
icons = []
for w in range(8):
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
    elif w == 5:
        box(30, 11, 66, 17, gun); box(64, 9, 74, 19, (206, 120, 30, 255)); box(8, 8, 30, 28, (190, 60, 40, 255)); d.polygon(P(73, 9, 83, 4, 80, 14, 83, 22, 73, 19), fill=(255, 150, 30, 255))
    elif w == 6:
        box(8, 10, 48, 24, (58, 70, 98, 255)); d.polygon(P(20, 23, 30, 23, 26, 32, 18, 32), fill=dark, outline=(10, 10, 14, 255))
        for x in (50, 58, 66): box(x, 6, x + 4, 26, (110, 214, 255, 255))
        ell(d, 77, 16, 5, 5, (200, 245, 255, 255), w=1)
    elif w == 7:
        box(6, 14, 70, 20, wood); line(d, [(60, 3), (70, 9), (73, 17), (70, 25), (60, 31)], gun, 3); d.line(P(60, 3, 44, 17, 60, 31), fill=(220, 220, 210, 255), width=S); box(40, 15, 82, 18, gun)
    else:
        box(8, 9, 68, 21, (108, 126, 70, 255)); box(4, 7, 12, 23, dark); d.polygon(P(68, 7, 82, 15, 68, 23), fill=(214, 70, 46, 255), outline=(10, 10, 14, 255)); box(30, 20, 36, 30, dark); box(46, 20, 51, 28, dark)
    icons.append(down(shade(im, 60))); add(None, icons[-1])
ids.append(("SPR_MINI_ICON", len(sprites)))
for im in icons: add(None, im.resize((44, 18), Image.LANCZOS))

# ---------------------------------------------------------------- red barrel, supply crate, abilities, perks
def red_barrel():
    material(0.32, 0.5, 0.6)
    im, d = canvas(40, 40)
    ell(d, 20, 20, 17, 17, (190, 38, 30, 255), w=2); ell(d, 20, 20, 12, 12, (210, 58, 44, 255), w=1.2)
    d.polygon(P(20, 10, 29, 27, 11, 27), fill=(245, 200, 40, 255), outline=(30, 20, 0, 255)); d.line(P(20, 15, 20, 21), fill=(20, 10, 0, 255), width=2 * S); ell(d, 20, 24.5, 1.3, 1.3, (20, 10, 0, 255), outline=None)
    return down(shade(im))
add("SPR_REDBARREL", red_barrel())
def crate():
    material(0.75, 0, 0)
    im, d = canvas(44, 44)
    d.rounded_rectangle(P(4, 4, 40, 40), radius=4 * S, fill=(156, 110, 52, 255), outline=(30, 18, 6, 255), width=2 * S)
    d.line(P(7, 7, 37, 37), fill=(96, 64, 28, 255), width=4 * S); d.line(P(37, 7, 7, 37), fill=(96, 64, 28, 255), width=4 * S)
    d.rectangle(P(15, 15, 29, 29), fill=(40, 120, 60, 255), outline=(8, 30, 14, 255), width=S)
    d.rectangle(P(20, 17, 24, 27), fill=(240, 240, 230, 255)); d.rectangle(P(17, 20, 27, 24), fill=(240, 240, 230, 255))
    return down(shade(im))
add("SPR_CRATE", crate())
def chute():
    material(0.8, 0, 0)
    im, d = canvas(72, 56)
    d.pieslice(P(4, 2, 68, 60), 180, 360, fill=(214, 208, 190, 255), outline=(40, 36, 30, 255), width=2 * S)
    d.pieslice(P(24, 2, 48, 60), 180, 360, fill=(200, 70, 50, 255))
    for x in (6, 24, 48, 66): d.line(P(x, 31, 36, 55), fill=(190, 186, 170, 255), width=S)
    return down(im)
add("SPR_CHUTE", chute(), 36, 56)

material(.35, .4, .3)
ids.append(("SPR_ABILITY", len(sprites)))
for a in range(3):
    im, d = canvas(36, 36)
    if a == 0:
        ell(d, 18, 21, 10, 11, (92, 126, 60, 255), w=2); d.rectangle(P(14, 6, 22, 11), fill=(150, 156, 165, 255)); line(d, [(21, 7), (28, 9), (27, 18)], (190, 195, 205, 255), 2)
        d.line(P(9, 21, 27, 21), fill=(40, 56, 26, 255), width=S)
    elif a == 1:
        d.polygon(P(18, 3, 22, 15, 33, 22, 33, 26, 21, 22, 20, 29, 25, 33, 11, 33, 16, 29, 15, 22, 3, 26, 3, 22, 14, 15), fill=(220, 226, 240, 255), outline=(30, 34, 50, 255))
    else:
        ell(d, 18, 18, 14, 14, (70, 150, 220, 255), w=2); ell(d, 18, 18, 10, 10, (214, 240, 255, 255), outline=None)
        line(d, [(18, 18), (18, 11)], (20, 50, 90, 255), 2); line(d, [(18, 18), (23, 21)], (20, 50, 90, 255), 2)
    add(None, down(shade(im, 50)))

ids.append(("SPR_PERK", len(sprites)))
def perk(i):
    material(0.35, 0.3, 0.4)
    im, d = canvas(64, 64)
    W3 = (240, 240, 245, 255)
    if i == 0:
        d.polygon(P(32, 4, 48, 28, 52, 44, 42, 58, 22, 58, 12, 44, 18, 30, 24, 36), fill=(255, 110, 20, 255), outline=(60, 10, 0, 255)); d.polygon(P(32, 28, 42, 46, 36, 56, 26, 56, 22, 46), fill=(255, 220, 80, 255))
    elif i == 1:
        line(d, [(8, 54), (34, 20), (56, 44)], (255, 206, 80, 255), 5); ell(d, 56, 44, 6, 6, W3); line(d, [(20, 14), (50, 14)], (130, 140, 160, 255), 6)
    elif i == 2:
        col = (230, 50, 60, 255); ell(d, 22, 24, 14, 14, col, outline=None); ell(d, 42, 24, 14, 14, col, outline=None); d.polygon(P(9, 29, 55, 29, 32, 56), fill=col)
        d.rectangle(P(28, 20, 36, 44), fill=W3); d.rectangle(P(20, 28, 44, 36), fill=W3)
    elif i == 3:
        for x, y in ((22, 42), (42, 42), (32, 22)): ell(d, x, y, 14, 14, (232, 178, 40, 255), outline=(90, 56, 0, 255), w=2); ell(d, x, y, 7, 7, (255, 220, 100, 255), outline=None)
    elif i == 4:
        d.arc(P(10, 10, 54, 54), 40, 330, fill=(120, 220, 130, 255), width=7 * S); d.polygon(P(46, 6, 58, 26, 36, 24), fill=(120, 220, 130, 255))
    elif i == 5:
        d.rectangle(P(28, 6, 36, 58), fill=(90, 100, 120, 255), outline=(10, 10, 14, 255), width=S); line(d, [(6, 32), (48, 32)], (255, 206, 80, 255), 8); d.polygon(P(44, 20, 62, 32, 44, 44), fill=W3, outline=(10, 10, 14, 255))
    elif i == 6:
        for r, col in ((27, (230, 60, 50, 255)), (19, W3), (11, (230, 60, 50, 255))): ell(d, 32, 32, r, r, col, w=1)
        line(d, [(32, 32), (56, 8)], (255, 206, 80, 255), 5)
    elif i == 7:
        for y in (22, 42):
            line(d, [(4, y), (60, y)], (160, 166, 178, 255), 3)
            for x in (16, 32, 48): line(d, [(x - 6, y - 7), (x + 6, y + 7)], W3, 3); line(d, [(x + 6, y - 7), (x - 6, y + 7)], W3, 3)
    else:
        ell(d, 30, 38, 19, 19, (58, 60, 70, 255), w=3); d.rectangle(P(38, 14, 48, 26), fill=(130, 136, 150, 255)); line(d, [(45, 16), (52, 6)], (200, 160, 90, 255), 3); ell(d, 53, 6, 5, 5, (255, 190, 40, 255), outline=None)
    return down(shade(im, 60))
for i in range(9): add(None, perk(i))

# ---------------------------------------------------------------- gore
def gib(kind, rng):
    im, d = canvas(30, 30)
    skin, flesh, bone = (128, 150, 104, 255), (150, 18, 24, 255), (222, 214, 190, 255)
    if kind == 0:  # head
        ell(d, 15, 16, 8, 8.5, skin); ell(d, 12, 14, 2, 2, (20, 0, 0, 255), outline=None); ell(d, 18, 14, 2, 2, (20, 0, 0, 255), outline=None)
        ell(d, 15, 24, 6, 3, flesh); line(d, [(15, 24), (17, 28)], flesh, 2)
    elif kind == 1:  # arm
        limb(d, [(7, 20), (14, 13), (23, 14)], skin, 4.5); ell(d, 7, 20, 3, 3, flesh); ell(d, 7, 20, 1.2, 1.2, bone, outline=None)
        for dx, dy in ((3, -3), (4, 0), (3, 3)): line(d, [(23, 14), (23 + dx, 14 + dy)], skin, 1.6)
    elif kind == 2:  # leg
        limb(d, [(8, 8), (16, 16), (20, 24)], (54, 60, 82, 255), 5.5); ell(d, 8, 8, 3.6, 3.6, flesh); line(d, [(8, 8), (5, 5)], bone, 2.4); ell(d, 21, 25, 3.6, 2.6, (30, 24, 20, 255))
    elif kind == 3:  # rib cage
        ell(d, 15, 15, 9, 10, flesh)
        for y in (9, 13, 17, 21): d.arc(P(7, y - 3, 23, y + 4), 10, 170, fill=bone, width=int(1.6 * S))
        line(d, [(15, 6), (15, 23)], bone, 2)
    elif kind == 4:  # guts
        pts = [(15 + math.cos(i * 1.9) * (3 + i * .7), 15 + math.sin(i * 1.9) * (3 + i * .55)) for i in range(11)]
        line(d, pts, (60, 4, 8, 255), 5.4); line(d, pts, (184, 78, 84, 255), 3.4)
    else:  # lump of meat
        d.polygon(P(*[v for i in range(8) for v in (15 + math.cos(i * .785) * rng.uniform(4, 9), 15 + math.sin(i * .785) * rng.uniform(4, 9))]), fill=flesh, outline=(30, 0, 0, 255))
        ell(d, 14, 14, 2.4, 1.8, bone, outline=None)
    im = speckle(im, rng, 14, [(110, 4, 8, 255), (70, 0, 4, 230)], .5, 1.8)
    material(.28, 0, .5); im = shade(im, 80); material(.7)
    return down(im)
ids.append(("SPR_GIB", len(sprites)))
for k in range(6):
    g = gib(k, random.Random(60 + k))
    for r in range(4): add(None, g.rotate(r * 90 + k * 13, resample=Image.BICUBIC))

def pool(seed, spread):
    """Glossy blood: a lumpy blob with thrown drops, lit as a wet liquid."""
    rng = random.Random(seed)
    W = 92
    m = Image.new("L", (W * S, W * S), 0); d = ImageDraw.Draw(m)
    c = W / 2
    for _ in range(14):
        r = rng.uniform(5, 13); x, y = c + rng.gauss(0, 8), c + rng.gauss(0, 6)
        d.ellipse(P(x - r, y - r, x + r, y + r), fill=255)
    for _ in range(int(46 * spread)):
        a = rng.uniform(0, 6.28); dist = rng.uniform(14, 44 * spread); r = max(.5, 3.6 - dist * .075 + rng.uniform(-.6, 1.2))
        x, y = c + math.cos(a) * dist, c + math.sin(a) * dist
        d.ellipse(P(x - r, y - r, x + r, y + r), fill=235)
        if rng.random() < .4: d.line(P(x, y, c + math.cos(a) * dist * .6, c + math.sin(a) * dist * .6), fill=190, width=S)
    a = np.asarray(m, np.float32) / 255
    n = normals(blur(a, S * 2.0) * 5, S * 1.3)
    alb = np.zeros((W * S, W * S, 3), np.float32) + np.array([.34, .012, .02])
    alb *= (1 - .35 * blur(a, S * 5))[..., None]
    out = brdf(alb, n, np.full(a.shape, .14), np.zeros(a.shape, np.float32), .55)
    res = np.dstack([np.clip(out, 0, 1), a * .93])
    return down(Image.fromarray((res * 255).astype(np.uint8), "RGBA"))
ids.append(("SPR_POOL", len(sprites)))
for i in range(4): add(None, pool(90 + i, .65 + i * .12))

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
