"""Draws the letters of the on-screen volume bar (V O L U M E, T for MUTE, I for the level
ticks) in each of the six channel-number styles.

    python tools/digits/make_letters.py resources/skins/Default/media/digits

The art sheets have digits only, so these are drawn here to match: same stroke (16 px, 20 px for
Phosphor green), same outline (3 px black) or black box, same fill colour and the same 110 x 140
cell, bottom-aligned.  Each style gets l_v l_o l_l l_u l_m l_e l_t l_i .png next to its digits.
Not shipped (tools/ is left out of the zip)."""
import os
import sys
from collections import Counter

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

CW, CH = 110, 140
STYLES = {            # folder: (kind, stroke, step, outline/box)
    "amber": ("outline", 16, 1), "ice": ("outline", 16, 1), "lime": ("outline", 16, 1),
    "mono": ("box", 16, 1), "neon": ("box", 16, 1), "phosphor": ("plain", 20, 10),
}


def q(v, step):
    return int(round(v / float(step))) * step


def letter_mask(ch, W, H, t, step):
    """Fill mask (H x W bool) of one capital drawn from stems and stepped diagonals."""
    m = np.zeros((H, W), bool)
    n = max(8, H // (step if step > 1 else 15))     # bands of the stepped diagonals
    band = H / float(n)
    if ch == "i":
        m[:, :t] = True
    elif ch == "l":
        m[:, :t] = True
        m[H - t:, :] = True
    elif ch == "t":
        m[:t, :] = True
        x = (W - t) // 2
        m[:, q(x, step):q(x, step) + t] = True
    elif ch == "e":
        m[:, :t] = True
        m[:t, :] = True
        m[H - t:, :] = True
        y = (H - t) // 2
        m[q(y, step):q(y, step) + t, :W - t // 2 - 4] = True
    elif ch == "u":
        m[:, :t] = True
        m[:, W - t:] = True
        m[H - t:, :] = True
        for k in range(2):                           # the two bottom corners cut like the digits'
            c = max(step, 6 if step == 1 else step)
            m[H - c:, (k * (W - c)):(k * (W - c)) + c] = False
            m[H - t:H - c, :] = True if False else m[H - t:H - c, :]
    elif ch == "v":
        w = t + 4                                   # a diagonal needs more width to read as thick
        for i in range(n):
            y0, y1 = int(round(i * band)), int(round((i + 1) * band))
            xl = q(i * (W - w) / 2.0 / (n - 1), step)
            xr = W - w - xl
            m[y0:y1, xl:xl + w] = True
            m[y0:y1, xr:xr + w] = True
    elif ch == "m":
        m[:, :t] = True
        m[:, W - t:] = True
        w = t - 4
        k = max(2, int(H * 0.55 / band))
        if step > 1:                                 # a grid style: one-cell arms, two rows a step
            w, k, band = step, (W // 2 - t) // step - 1, 2 * step
        for i in range(k + 1):
            y0, y1 = int(round(i * band)), int(round((i + 1) * band))
            xl = q(t + i * ((W - 2 * w) / 2.0 - t) / k, step)
            xr = W - w - xl
            m[y0:y1, xl:xl + w] = True
            m[y0:y1, xr:xr + w] = True
    return m


def fill_colour(folder, d):
    im = np.asarray(Image.open(os.path.join(d, folder, "0.png")).convert("RGBA"))
    px = [tuple(p[:3]) for p in im.reshape(-1, 4) if p[3] == 255 and sum(p[:3]) >= 60]
    return Counter(px).most_common(1)[0][0]


def render(ch, folder, d):
    kind, t, step = STYLES[folder]
    col = fill_colour(folder, d)
    wide = ch not in "i"
    if kind == "plain":
        W, H = (100 if wide else t), 140
        fillm = letter_mask(ch, W, H, t, step)
        full = np.zeros((H, W, 4), np.uint8)
        full[fillm] = (*col, 255)
    elif kind == "outline":
        W, H = (76 if wide else t), 134
        fillm = letter_mask(ch, W, H, t, step)
        o = ndi.binary_dilation(np.pad(fillm, 3), structure=np.ones((3, 3), bool), iterations=3)
        full = np.zeros(o.shape + (4,), np.uint8)
        full[o] = (0, 0, 0, 255)
        full[np.pad(fillm, 3)] = (*col, 255)
    else:                                            # box: black rectangle behind
        W, H = (80 if wide else t), 134
        fillm = letter_mask(ch, W, H, t, step)
        bw = 91 if wide else 40
        full = np.zeros((140, bw, 4), np.uint8)
        full[..., 3] = 255
        x0 = (bw - W) // 2 if not wide else 5
        full[3:3 + H, x0:x0 + W][fillm] = (*col, 255)
    cell = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
    img = Image.fromarray(full)
    cell.paste(img, ((CW - img.width) // 2, CH - img.height))
    return cell


def main():
    d = sys.argv[1]
    for folder in STYLES:
        for ch in "vlumeti":
            render(ch, folder, d).save(os.path.join(d, folder, "l_%s.png" % ch))
        Image.open(os.path.join(d, folder, "0.png")).save(os.path.join(d, folder, "l_o.png"))


if __name__ == "__main__":
    main()
