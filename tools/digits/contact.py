"""contact.py OUT_DIR PNG: every style's glyphs on a dark and a light background (and a checker-free look)."""
import os, sys
from PIL import Image
d, out = sys.argv[1], sys.argv[2]
styles = sorted(os.listdir(d))
keys = ["ch"] + list("0123456789") + ["u"]
W = 220 + 11 * 112
rows = []
sheet = Image.new("RGB", (W * 1, 150 * len(styles) * 2), (0, 0, 0))
y = 0
for bgc in ((24, 28, 44), (232, 232, 224)):
    for s in styles:
        x = 0
        sheet.paste(Image.new("RGB", (W, 150), bgc), (0, y))
        for k in keys:
            im = Image.open(os.path.join(d, s, k + ".png")).convert("RGBA")
            sheet.paste(im, (x, y + 5), im)
            x += im.size[0] + 2
        y += 150
sheet.save(out)
