"""Render STL print files into widget images: one transparent PNG per side.

Usage:
  python3 tools/render_stl.py OUT_DIR PART [PART ...] [--sides 4] [--height 1200] [--elev 12] [--tilt 0] [--cavity]

PART is  path/to/file.stl[@dx,dy,dz][#RRGGBB]
  @dx,dy,dz  moves that part (mm) so the parts stand where they sit when assembled
  #RRGGBB    the part's filament color (default: a light warm gray)

--sides N   number of views around the model, turning clockwise seen from above (4 gives front, right, back, left)
--height H  image height in pixels (width follows the model, at most 900)
--elev D    how far the camera looks down, in degrees
--tilt D    turns the picture in its own plane (for long models such as a staff, e.g. 35)
--cavity    darkens pits below the local surface (good for organic textures such as a morel cap)

Writes OUT_DIR/<side>.png and prints a JSON line with the size and aspect for index.json.
Needs numpy and Pillow. A shaded point render of the mesh: no slicer, no textures.
"""
import sys, json, argparse
import numpy as np
from PIL import Image, ImageFilter

ap = argparse.ArgumentParser()
ap.add_argument("out"); ap.add_argument("parts", nargs="+")
ap.add_argument("--sides", type=int, default=4); ap.add_argument("--height", type=int, default=1200)
ap.add_argument("--elev", type=float, default=12); ap.add_argument("--tilt", type=float, default=0)
ap.add_argument("--cavity", action="store_true"); ap.add_argument("--points", type=float, default=14e6)
a = ap.parse_args()
NAMES = {4: ["front", "right", "back", "left"]}.get(a.sides, [f"side{k}" for k in range(a.sides)])


def load(path):
    with open(path, "rb") as f:
        head = f.read(84)
        n = int(np.frombuffer(head[80:84], np.uint32)[0]); body = f.read()
    if len(body) == n * 50:   # binary STL
        d = np.frombuffer(body, dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
        return d["v"].astype(np.float64)
    text = (head + body).decode("ascii", "ignore").split()   # ASCII STL
    vs = [list(map(float, text[i + 1:i + 4])) for i, w in enumerate(text) if w == "vertex"]
    return np.array(vs, np.float64).reshape(-1, 3, 3)


parts = []
for spec in a.parts:
    color = (0.86, 0.84, 0.80); off = np.zeros(3)
    if "#" in spec:
        spec, hexc = spec.split("#"); color = tuple(int(hexc[i:i + 2], 16) / 255 for i in (0, 2, 4))
    if "@" in spec:
        spec, o = spec.split("@"); off = np.array([float(x) for x in o.split(",")])
    parts.append((load(spec) + off, np.array(color)))

allv = np.concatenate([p[0].reshape(-1, 3) for p in parts])
center = (allv.min(0) + allv.max(0)) / 2
rng = np.random.default_rng(3)
areas = [np.linalg.norm(np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]), axis=1) / 2 for v, _ in parts]
total = sum(ar.sum() for ar in areas)
P, N, C, AO = [], [], [], []
for (v, color), ar in zip(parts, areas):
    n = max(int(a.points * ar.sum() / total), 1000)
    nrm = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]); nrm /= np.maximum(np.linalg.norm(nrm, axis=1)[:, None], 1e-12)
    f = rng.choice(len(v), n, p=ar / ar.sum())
    u, w = rng.random(n), rng.random(n); flip = u + w > 1; u[flip], w[flip] = 1 - u[flip], 1 - w[flip]
    p = v[f, 0] + u[:, None] * (v[f, 1] - v[f, 0]) + w[:, None] * (v[f, 2] - v[f, 0])
    ao = np.ones(n)
    if a.cavity:   # depth below the outer envelope, measured around the vertical axis of this part
        ax = (v.reshape(-1, 3).min(0) + v.reshape(-1, 3).max(0)) / 2
        rel = p[:, :2] - ax[:2]; r = np.hypot(rel[:, 0], rel[:, 1]); phi = np.arctan2(rel[:, 1], rel[:, 0])
        zlo, zhi = p[:, 2].min(), p[:, 2].max(); nz = max(int((zhi - zlo) / 2), 1)
        bp = ((phi + np.pi) / (2 * np.pi) * 240).astype(int) % 240; bz = np.clip(((p[:, 2] - zlo) / 2).astype(int), 0, nz)
        env = np.zeros((240, nz + 1)); np.maximum.at(env, (bp, bz), r); e2 = env.copy()
        for dp in (-2, -1, 0, 1, 2):
            for dz in (-2, -1, 0, 1, 2):
                e2 = np.maximum(e2, np.roll(np.roll(env, dp, 0), dz, 1))
        ao = 1 - 0.45 * np.clip((e2[bp, bz] - r) / 8.0, 0, 1)
    P.append(p - center); N.append(nrm[f]); C.append(np.tile(color, (n, 1))); AO.append(ao)
P, N, C, AO = map(np.concatenate, (P, N, C, AO))

el, tl = np.radians(a.elev), np.radians(a.tilt)
right0 = np.array([1, 0, 0]); up0 = np.array([0, np.sin(el), np.cos(el)]); fwd = np.array([0, np.cos(el), -np.sin(el)])
right = np.cos(tl) * right0 + np.sin(tl) * up0; up = -np.sin(tl) * right0 + np.cos(tl) * up0
L = [(np.array([-0.45, 0.55, 0.70]), 0.80), (np.array([0.65, 0.15, 0.45]), 0.30), (np.array([0.2, 0.5, -0.8]), 0.18)]
L = [(l / np.linalg.norm(l), k) for l, k in L]
H = L[0][0] + np.array([0, 0, 1.0]); H /= np.linalg.norm(H)
views = []
for k in range(a.sides):
    t = np.radians(360 / a.sides * k); c, s = np.cos(t), np.sin(t)
    R = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]).T   # turns the model clockwise seen from above: the next view shows its right side
    p, n = P @ R.T, N @ R.T
    ncam = np.stack([n @ right, n @ up, -(n @ fwd)], 1); vis = ncam[:, 2] > -0.05
    views.append((p[vis] @ right, p[vis] @ up, p[vis] @ fwd, ncam[vis], AO[vis], C[vis]))
xmax = max(np.abs(v[0]).max() for v in views); ymin = min(v[1].min() for v in views); ymax = max(v[1].max() for v in views)
OH = a.height; S = 1.5; Hh = int(OH * S)
cell = (ymax - ymin) / (Hh * 0.985)
W = min(int(np.ceil(2 * xmax / cell * 1.02 / 3)) * 3, int(900 * S))
if 2 * xmax / cell * 1.02 > W:   # too wide: fit the width instead
    cell = 2 * xmax * 1.02 / W
for name, (sx, sy, dep, n, ao, col) in zip(NAMES, views):
    px = (sx / cell + W / 2).astype(int); py = ((ymax - sy) / cell + Hh * 0.0075).astype(int)
    ok = (px >= 0) & (px < W) & (py >= 0) & (py < Hh)
    idx = py[ok] * W + px[ok]; order = np.lexsort((dep[ok], idx)); first = order[np.r_[True, idx[order][1:] != idx[order][:-1]]]
    shade = 0.32 + sum(kk * np.clip(n @ l, 0, None) for l, kk in L)
    rgb = np.clip(col * (ao * shade)[:, None] + (0.10 * np.clip(n @ H, 0, None) ** 24)[:, None], 0, 1)[ok]
    img = np.zeros((Hh * W, 3)); cov = np.zeros(Hh * W)
    img[idx[first]] = rgb[first]; cov[idx[first]] = 1
    img = img.reshape(Hh, W, 3); cov = cov.reshape(Hh, W)
    for _ in range(3):   # fill pin holes from the neighbours
        acc = np.zeros_like(img); cnt = np.zeros_like(cov)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                acc += np.roll(np.roll(img * cov[..., None], dy, 0), dx, 1); cnt += np.roll(np.roll(cov, dy, 0), dx, 1)
        fill = (cov == 0) & (cnt >= 5); img[fill] = acc[fill] / cnt[fill][:, None]; cov[fill] = 1
    size = (int(W / S), OH)
    pm = Image.fromarray((img * cov[..., None] * 255).astype(np.uint8)).filter(ImageFilter.MedianFilter(3)).resize(size, Image.LANCZOS)
    am = Image.fromarray((cov * 255).astype(np.uint8)).resize(size, Image.LANCZOS)
    alpha = np.asarray(am).astype(float) / 255
    rgb2 = np.clip(np.asarray(pm).astype(float) / np.maximum(alpha, 1e-3)[..., None], 0, 255)
    Image.fromarray(np.dstack([rgb2, alpha * 255]).astype(np.uint8), "RGBA").save(f"{a.out}/{name}.png")
print(json.dumps({"sides": NAMES, "width": int(W / S), "height": OH, "ratio": round(int(W / S) / OH, 4),
                  "size_mm": [round(float(x), 1) for x in allv.max(0) - allv.min(0)], "triangles": int(sum(len(p[0]) for p in parts))}))
