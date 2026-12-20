"""Render STL or 3MF print files into widget images: one transparent PNG per side.

Usage:
  python3 tools/render_stl.py OUT_DIR PART [PART ...] [--sides 4] [--height 1200] [--elev 12] [--tilt 0] [--cavity]

PART is  path/to/file.stl[@dx,dy,dz][#RRGGBB[/RRGGBB]]   or   path/to/plate.3mf[:object name][@...][#...]
  .3mf       every object of the plate, placed by its build transform; :name takes one object
  @dx,dy,dz  moves that part (mm) so the parts stand where they sit when assembled
  #RRGGBB    the part's filament color (default: a light warm gray)
  /RRGGBB    an inlay color: grooves on this part deeper than --inlay-depth take it (resin, paint)

--sides N   number of views around the model, turning clockwise seen from above (4 gives front, right, back, left)
--height H  image height in pixels (width follows the model, at most 900)
--elev D    how far the camera looks down, in degrees
--tilt D    turns the picture in its own plane (for long models such as a staff, e.g. 35)
--cavity    darkens pits below the local surface (good for organic textures such as a morel cap)
--inlay-depth MM   how deep a groove must be to take the inlay color (default 0.6)

Writes OUT_DIR/<side>.png and prints a JSON line with the size and aspect for index.json.
Needs numpy, scipy and Pillow. A shaded point render of the mesh: no slicer, no textures.
"""
import sys, re, json, zipfile, argparse
import numpy as np
from PIL import Image, ImageFilter
from scipy.ndimage import gaussian_filter, binary_erosion

ap = argparse.ArgumentParser()
ap.add_argument("out"); ap.add_argument("parts", nargs="+")
ap.add_argument("--sides", type=int, default=4); ap.add_argument("--height", type=int, default=1200)
ap.add_argument("--elev", type=float, default=12); ap.add_argument("--tilt", type=float, default=0)
ap.add_argument("--cavity", action="store_true"); ap.add_argument("--points", type=float, default=14e6)
ap.add_argument("--inlay-depth", type=float, default=0.6)
a = ap.parse_args()
NAMES = {4: ["front", "right", "back", "left"]}.get(a.sides, [f"side{k}" for k in range(a.sides)])


def load_3mf(path, want=None):
    """Streams 3D/3dmodel.model (it can be gigabytes): triangles of every object, moved by its build item."""
    obj_re = re.compile(rb'<object\b[^>]*?\bid="(\d+)"[^>]*>'); name_re = re.compile(rb'\bname="([^"]*)"')
    v_re = re.compile(rb'<vertex x="([-\d.eE+]+)" y="([-\d.eE+]+)" z="([-\d.eE+]+)"')
    t_re = re.compile(rb'<triangle v1="(\d+)" v2="(\d+)" v3="(\d+)"')
    item_re = re.compile(rb'<item\b[^>]*>')
    objs, cur, verts, tris, buf, items = {}, None, [], [], b"", []
    def close():
        if cur is not None and tris:
            V = np.array(verts, np.float64).reshape(-1, 3); objs[cur[0]] = (cur[1], V[np.array(tris, np.int64).reshape(-1, 3)])
    with zipfile.ZipFile(path) as z, z.open("3D/3dmodel.model") as fh:
        while True:
            chunk = fh.read(1 << 24); buf += chunk
            cut = buf.rfind(b">") + 1 if chunk else len(buf)
            part, buf = buf[:cut], buf[cut:]
            pos = 0
            for m in obj_re.finditer(part):
                seg = part[pos:m.start()]
                verts += [float(x) for g in v_re.findall(seg) for x in g]; tris += [int(x) for g in t_re.findall(seg) for x in g]
                close(); nm = name_re.search(m.group(0)); cur = (m.group(1), nm.group(1).decode() if nm else m.group(1).decode())
                verts, tris, pos = [], [], m.end()
            seg = part[pos:]
            verts += [float(x) for g in v_re.findall(seg) for x in g]; tris += [int(x) for g in t_re.findall(seg) for x in g]
            items += item_re.findall(seg)
            if not chunk: break
    close()
    out = []
    for it in items:
        oid = re.search(rb'objectid="(\d+)"', it).group(1)
        if oid not in objs or (want and objs[oid][0] != want): continue
        tri = objs[oid][1]; tm = re.search(rb'transform="([^"]+)"', it)
        if tm:
            M = np.array([float(x) for x in tm.group(1).split()]).reshape(4, 3); tri = tri @ M[:3] + M[3]
        out.append(tri)
    if not out: sys.exit(f"{path}: no object {want!r}" if want else f"{path}: no objects")
    return np.concatenate(out)


def load(path):
    if path.lower().split(":")[0].endswith(".3mf"):
        f, _, want = path.partition(":"); return load_3mf(f, want or None)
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
    color = (0.86, 0.84, 0.80); off = np.zeros(3); inlay = None
    if "#" in spec:
        spec, hexc = spec.split("#"); hexc, _, inl = hexc.partition("/")
        color = tuple(int(hexc[i:i + 2], 16) / 255 for i in (0, 2, 4))
        if inl: inlay = tuple(int(inl[i:i + 2], 16) / 255 for i in (0, 2, 4))
    if "@" in spec:
        spec, o = spec.split("@"); off = np.array([float(x) for x in o.split(",")])
    parts.append((load(spec) + off, np.array(color), inlay))

allv = np.concatenate([p[0].reshape(-1, 3) for p in parts])
center = (allv.min(0) + allv.max(0)) / 2
rng = np.random.default_rng(3)
areas = [np.linalg.norm(np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]), axis=1) / 2 for v, _, _ in parts]
total = sum(ar.sum() for ar in areas)
P, N, C, AO, IN = [], [], [], [], []
for (v, color, inlay), ar in zip(parts, areas):
    n = max(int(a.points * ar.sum() / total), 1000)
    nrm = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]); nrm /= np.maximum(np.linalg.norm(nrm, axis=1)[:, None], 1e-12)
    f = rng.choice(len(v), n, p=ar / ar.sum())
    u, w = rng.random(n), rng.random(n); flip = u + w > 1; u[flip], w[flip] = 1 - u[flip], 1 - w[flip]
    p = v[f, 0] + u[:, None] * (v[f, 1] - v[f, 0]) + w[:, None] * (v[f, 2] - v[f, 0])
    ao = np.ones(n)
    if a.cavity:   # depth below the outer envelope, measured around the centre of each 2 mm slice of this part
        zlo, zhi = p[:, 2].min(), p[:, 2].max(); nz = max(int((zhi - zlo) / 2), 1)
        bz = np.clip(((p[:, 2] - zlo) / 2).astype(int), 0, nz)
        lo = np.full((nz + 1, 2), np.inf); hi = np.full((nz + 1, 2), -np.inf)
        np.minimum.at(lo, bz, p[:, :2]); np.maximum.at(hi, bz, p[:, :2])
        rel = p[:, :2] - ((lo + hi) / 2)[bz]; r = np.hypot(rel[:, 0], rel[:, 1]); phi = np.arctan2(rel[:, 1], rel[:, 0])
        bp = ((phi + np.pi) / (2 * np.pi) * 240).astype(int) % 240
        env = np.zeros((240, nz + 1)); np.maximum.at(env, (bp, bz), r); e2 = env.copy()
        for dp in (-2, -1, 0, 1, 2):
            for dz in (-2, -1, 0, 1, 2):
                e2 = np.maximum(e2, np.roll(np.roll(env, dp, 0), dz, 1))
        ao = 1 - 0.45 * np.clip((e2[bp, bz] - r) / 8.0, 0, 1)
    P.append(p - center); N.append(nrm[f]); C.append(np.tile(color, (n, 1))); AO.append(ao)
    IN.append(np.tile(inlay if inlay else (-1.0, 0, 0), (n, 1)))
P, N, C, AO, IN = map(np.concatenate, (P, N, C, AO, IN))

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
    views.append((p[vis] @ right, p[vis] @ up, p[vis] @ fwd, ncam[vis], AO[vis], C[vis], IN[vis]))
xmax = max(np.abs(v[0]).max() for v in views); ymin = min(v[1].min() for v in views); ymax = max(v[1].max() for v in views)
OH = a.height; S = 1.5; Hh = int(OH * S)
cell = (ymax - ymin) / (Hh * 0.985)
W = min(int(np.ceil(2 * xmax / cell * 1.02 / 3)) * 3, int(900 * S))
if 2 * xmax / cell * 1.02 > W:   # too wide: fit the width instead
    cell = 2 * xmax * 1.02 / W
for name, (sx, sy, dep, n, ao, col, inl) in zip(NAMES, views):
    px = (sx / cell + W / 2).astype(int); py = ((ymax - sy) / cell + Hh * 0.0075).astype(int)
    ok = (px >= 0) & (px < W) & (py >= 0) & (py < Hh)
    idx = py[ok] * W + px[ok]; order = np.lexsort((dep[ok], idx)); first = order[np.r_[True, idx[order][1:] != idx[order][:-1]]]
    shade = 0.32 + sum(kk * np.clip(n @ l, 0, None) for l, kk in L)
    rgb = np.clip(col * (ao * shade)[:, None] + (0.10 * np.clip(n @ H, 0, None) ** 24)[:, None], 0, 1)[ok]
    img = np.zeros((Hh * W, 3)); cov = np.zeros(Hh * W)
    img[idx[first]] = rgb[first]; cov[idx[first]] = 1
    img = img.reshape(Hh, W, 3); cov = cov.reshape(Hh, W)
    if (inl[:, 0] >= 0).any():   # inlay: pixels further from the camera than the surface around them (3 mm blur)
        dz = np.zeros(Hh * W); dz[idx[first]] = dep[ok][first]; dz = dz.reshape(Hh, W)
        g = 3.0 / cell; ref = gaussian_filter(dz * cov, g) / np.maximum(gaussian_filter(cov, g), 1e-6)
        ic = np.full((Hh * W, 3), -1.0); ic[idx[first]] = inl[ok][first]; ic = ic.reshape(Hh, W, 3)
        sh = np.zeros(Hh * W); sh[idx[first]] = shade[ok][first]; sh = sh.reshape(Hh, W)
        fz = np.zeros(Hh * W); fz[idx[first]] = n[ok][first][:, 2]; fz = fz.reshape(Hh, W)
        inner = binary_erosion(cov > 0, iterations=max(int(round(2.5 / cell)), 1))   # not at the outline, where the surface turns away
        m = inner & (fz > 0.3) & (ic[..., 0] >= 0) & (dz - ref > a.inlay_depth)
        img[m] = np.clip(ic[m] * (0.62 + 0.38 * np.clip(sh[m], 0, 1.2))[:, None], 0, 1)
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
