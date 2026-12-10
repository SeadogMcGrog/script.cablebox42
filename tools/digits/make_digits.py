"""Cuts the channel-number digit styles out of the maintainer's art sheets.

    python tools/digits/make_digits.py ART_DIR OUT_DIR [--check]

ART_DIR is G:/CableBox42/art (its digits-* folders), OUT_DIR is
resources/skins/Default/media/digits.  Not shipped (tools/ is left out of the zip).

Each style gets a folder with 0-9, u (the "no digit yet" underscore) and ch (the label
"CH", two letters side by side), all PNG with transparency, 110 x 140 per glyph (ch
220 x 140), glyphs bottom-aligned and centred.  The five JPG sheets have a grey
checkerboard baked in: pixels are sorted into outline / fill / background, which also
removes the JPEG noise and leaves no halo.  Where a sheet lacks a glyph the code needs
it is made from the style's own pieces:
  u   the base stroke of the style's 2 (same stroke, outline, colour and pixel grid),
      or the maintainer's own underscore (Phosphor green);
  CH  C and H of the sheet; the Ice pixel sheet has P and R instead, so it takes the
      Lime tube C and H (the same letter shapes: the three outline sheets share one
      font) in its own colour.
Look names are invented; no brand names."""
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

CELL_W, CELL_H = 110, 140

# folder in art/, folder in the skin, outline sheet or boxed sheet, fill colour
SHEETS = [
    ("digits-panasonic", "amber", "outline"),
    ("digits-philips", "ice", "outline"),
    ("digits-SamsungLG", "mono", "box"),
    ("digits-sony", "lime", "outline"),
    ("digits-ToshibaMitsubishi", "neon", "box"),
]
ORDER = ["-", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9"]
BG, BLACK, FILL = 0, 1, 2


def load_classes(path, mode):
    """Sheet -> (class map: BG / BLACK / FILL, fill rgb, mask of every glyph)."""
    a = np.asarray(Image.open(path).convert("RGB")).astype(int)
    lum = a.mean(2)
    sat = a.max(2) - a.min(2)
    coloured = sat >= 90
    cls = np.full(lum.shape, BG, np.uint8)
    if mode == "outline":
        cls[lum < 100] = BLACK
        cls[coloured] = FILL
        fill = np.median(a[sat > 150], axis=0)
        solid = cls != BG
    else:
        dark = (lum < 70) & ~coloured
        glyph = ndi.binary_fill_holes(dark | coloured)
        glyph = ndi.binary_opening(glyph, iterations=1)
        cls[glyph & (lum < 128) & ~coloured] = BLACK
        if coloured.any():                                   # a colour on black (magenta)
            cls[glyph & coloured] = FILL
            fill = np.median(a[sat > 150], axis=0)
        else:                                                # white on black (mono)
            cls[glyph & (lum >= 128)] = FILL
            fill = np.array([255, 255, 255])
        solid = glyph
    # one pixel of JPEG noise either way: a 3 x 3 median on the class map
    cls = ndi.median_filter(cls, size=3)
    return cls, np.round(fill).astype(int), solid


def find_glyphs(solid, names):
    """Bounding boxes of the sheet's glyphs in reading order -> {name: (y0, y1, x0, x1)}."""
    lab, n = ndi.label(solid, structure=np.ones((3, 3)))
    boxes = []
    for i, sl in enumerate(ndi.find_objects(lab)):
        h, w = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
        if (lab[sl] == i + 1).sum() < 400 or h < 20:
            continue
        boxes.append((sl[0].start, sl[0].stop, sl[1].start, sl[1].stop))
    boxes.sort(key=lambda b: (b[0] + b[1]) // 2)
    rows, cur = [], []
    for b in boxes:
        if cur and (b[0] + b[1]) / 2 - (cur[-1][0] + cur[-1][1]) / 2 > 80:
            rows.append(cur)
            cur = []
        cur.append(b)
    rows.append(cur)
    flat = [b for r in rows for b in sorted(r, key=lambda b: b[2])]
    if len(flat) != len(names):
        raise SystemExit("found %d glyphs, expected %d" % (len(flat), len(names)))
    return dict(zip(names, flat))


def to_image(cls, box, fill, recolour=None):
    """Class map crop -> RGBA at the sheet's size (BG transparent)."""
    y0, y1, x0, x1 = box
    c = cls[y0:y1, x0:x1]
    f = np.array(recolour if recolour is not None else fill)
    rgb = np.zeros(c.shape + (3,), np.uint8)
    rgb[c == FILL] = f
    alpha = np.where(c == BG, 0, 255).astype(np.uint8)
    return np.dstack([rgb, alpha])


def underscore(img, boxed):
    """The base stroke of a 2: same stroke, outline, colour and grid.  img is the RGBA
    crop of the 2; boxed keeps the box (black) and blanks everything above the stroke."""
    a = img[..., 3] > 0
    fillrows = (img[..., :3].sum(2) > 60) & a
    cnt = fillrows.sum(1)
    h = len(cnt)
    r = h - 1
    while r > 0 and cnt[r] < 0.5 * cnt.max():
        r -= 1                                    # below the stroke: outline rows
    bottom_fill = r
    while r > 0 and cnt[r] >= 0.8 * cnt.max():
        r -= 1
    first_fill = r + 1
    outline = max(1, h - 1 - bottom_fill)
    start = max(0, first_fill - outline)
    out = img.copy()
    if boxed:
        out[:start, ..., :3] = 0
        out[:start, ..., 3] = 255                 # the box stays: black above the bar
        # keep the box's own side/top frame: it is black too
    else:
        out[:start] = 0
    return out


def fit(img, scale, nearest=False, full_height=False):
    """RGBA crop -> a 110 x 140 cell: scaled, centred, bottom-aligned.  full_height: stretch
    the height to exactly the cell (the sheets draw 3-9 about 7% shorter than 0-2; width kept)."""
    h, w = img.shape[:2]
    nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
    if full_height:
        nh = CELL_H
    rgb = Image.fromarray(img[..., :3]).resize((nw, nh), Image.NEAREST if nearest else Image.BICUBIC)
    al = Image.fromarray(img[..., 3]).resize((nw, nh), Image.NEAREST if nearest else Image.BICUBIC)
    # black under transparent pixels (the outline colour), so edges never get a pale halo
    res = Image.merge("RGBA", (*rgb.split(), al))
    cell = Image.new("RGBA", (CELL_W, CELL_H), (0, 0, 0, 0))
    cell.paste(res, ((CELL_W - nw) // 2, CELL_H - nh))
    return cell


def two_letters(c, h):
    out = Image.new("RGBA", (CELL_W * 2, CELL_H), (0, 0, 0, 0))
    out.paste(c, (0, 0))
    out.paste(h, (CELL_W, 0))
    return out


def save_style(folder, cells, ch_c, ch_h, out_dir):
    d = os.path.join(out_dir, folder)
    os.makedirs(d, exist_ok=True)
    for k, im in cells.items():
        im.save(os.path.join(d, "%s.png" % k))
    two_letters(ch_c, ch_h).save(os.path.join(d, "ch.png"))


def main():
    art, out_dir = sys.argv[1], sys.argv[2]
    glyphs = {}
    for src, folder, mode in SHEETS:
        jpg = [f for f in os.listdir(os.path.join(art, src)) if f.lower().endswith(".jpg")][0]
        cls, fill, solid = load_classes(os.path.join(art, src, jpg), mode)
        names = list(ORDER)
        if folder == "lime":
            names += ["9b"]                      # a second, hooked 9 (the Phosphor green one)
        names += ["P", "R"] if folder == "ice" else ["C", "H"]
        boxes = find_glyphs(solid, names)
        glyphs[folder] = (cls, fill, boxes, mode)
    scale_of = {}
    cells = {}
    for folder, (cls, fill, boxes, mode) in glyphs.items():
        y0, y1, _, _ = boxes["0"]
        scale_of[folder] = CELL_H / float(y1 - y0)
    # Ice pixel: C and H from the Lime tube sheet, in Ice pixel's colour
    lcls, lfill, lboxes, _ = glyphs["lime"]
    for folder, (cls, fill, boxes, mode) in glyphs.items():
        s = scale_of[folder]
        cell = {}
        for d in "0123456789":
            cell[d] = fit(to_image(cls, boxes[d], fill), s, full_height=True)
        two = to_image(cls, boxes["2"], fill)
        cell["u"] = fit(underscore(two, mode == "box"), s)
        if folder == "ice":
            c_img, h_img = to_image(lcls, lboxes["C"], lfill, fill), to_image(lcls, lboxes["H"], lfill, fill)
            s_ch = CELL_H / float(lboxes["0"][1] - lboxes["0"][0])
        else:
            c_img, h_img = to_image(cls, boxes["C"], fill), to_image(cls, boxes["H"], fill)
            s_ch = s
        save_style(folder, cell, fit(c_img, s_ch), fit(h_img, s_ch), out_dir)
    # Phosphor green: the maintainer's own cut-out PNGs, in file-name order: 0-9, CH, underscore
    trin = os.path.join(art, "digits-SonyTrinitron")
    pngs = [Image.open(os.path.join(trin, f)).convert("RGBA") for f in sorted(os.listdir(trin)) if f.endswith(".png")]
    if len(pngs) != 12:
        raise SystemExit("Phosphor green: expected 12 PNGs, found %d" % len(pngs))

    PX = 10                              # screen pixels per art pixel (the glyphs are 10 x 14 art pixels)
    U = 170 / 14.0                       # one art pixel in the maintainer's PNGs (12 px)

    def tight(p):
        """Re-draw a glyph from the maintainer's PNG on its own art-pixel grid (10 x 14 of ~12 px,
        with a hairline outline): one flat block per art pixel, PX px each, no outline, so the
        edges are exactly sharp at 1080p."""
        arr = np.asarray(p)
        b = p.split()[3].getbbox()
        g = arr[b[1]:b[3], b[0]:b[2]]
        cols, rows = int(round(g.shape[1] / U)), int(round(g.shape[0] / U))
        solid = g[..., 3] > 128
        px = g[solid][:, :3]
        colour = np.array(sorted(map(tuple, px), key=lambda c: -sum(c))[len(px) // 2])
        out = np.zeros((rows * PX, cols * PX, 4), np.uint8)
        for r in range(rows):
            for c in range(cols):
                y, x = int((r + 0.5) * g.shape[0] / rows), int((c + 0.5) * g.shape[1] / cols)
                if solid[y, x]:
                    out[r * PX:(r + 1) * PX, c * PX:(c + 1) * PX, :3] = colour
                    out[r * PX:(r + 1) * PX, c * PX:(c + 1) * PX, 3] = 255
        return out
    s = 1.0
    cell = dict((str(i), fit(tight(pngs[i]), s, nearest=True)) for i in range(10))
    cell["u"] = fit(tight(pngs[11]), s, nearest=True)
    ch = np.asarray(pngs[10])
    col = ch[..., 3].max(0) > 0
    gap = [x for x in range(len(col)) if not col[x] and 0 < x < len(col) - 1 and col[:x].any() and col[x:].any()]
    cut = gap[len(gap) // 2]
    c_img = tight(Image.fromarray(ch[:, :cut]))
    h_img = tight(Image.fromarray(ch[:, cut:]))
    save_style("phosphor", cell, fit(c_img, s, nearest=True), fit(h_img, s, nearest=True), out_dir)


if __name__ == "__main__":
    main()
