"""Draw docs/images/adreno-driver-before-after.png from the measured figures.

    python docs/images/make-adreno-chart.py

Figures are from docs/data/adreno-driver-32.0.181.0.md: the stack-compare runs of 2026-10-29 (32.0.172.2 and 32.0.181.0)
and of 2026-12-22 (32.0.187.1). Drawn with Pillow; the three series colours pass the palette validator on a light
surface (worst CVD delta E 11.6, normal-vision 28.4); aqua is below 3:1 contrast, so every bar is labelled.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).with_name("adreno-driver-before-after.png")
FONT = "C:/Windows/Fonts/arial.ttf"
BOLD = "C:/Windows/Fonts/arialbd.ttf"

SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK2 = "#52514e"
MUTED = "#8c8b86"
GRID = "#e6e5e1"
BEFORE = "#2a78d6"   # categorical slot 1
BROKEN = "#eb6834"   # categorical slot 2
FIXED = "#00b894"    # categorical slot 3; below 3:1 on this surface, so every bar carries its value
MINUS = "\u2212"

W, H = 1600, 930
img = Image.new("RGB", (W, H), SURFACE)
d = ImageDraw.Draw(img)


def f(size, bold=False):
    return ImageFont.truetype(BOLD if bold else FONT, size)


def text(xy, s, size, fill=INK, bold=False, anchor="la"):
    d.text(xy, s, font=f(size, bold), fill=fill, anchor=anchor)


# --------------------------------------------------------------- header
text((60, 40), "Adreno 32.0.187.1 fixes the GPU (OpenCL) slowdown", 42, INK, True)
text((60, 100), "Snapdragon X2 Elite  \u00b7  llama.cpp on the GPU (OpenCL)  \u00b7  one laptop, on AC power  \u00b7  three driver versions", 24, INK2)
text((60, 134), "Tokens per second. Higher is better.", 24, INK2)

# legend
for lx, col, label in ((60, BEFORE, "32.0.172.2 (before)"), (380, BROKEN, "32.0.181.0 (slow)"), (680, FIXED, "32.0.187.1 (fixed)")):
    d.rounded_rectangle((lx, 184, lx + 24, 208), 4, fill=col)
    text((lx + 36, 184), label, 24, INK)

base = 740                     # baseline y, shared by both panels


def bars(cx, values, bw, gap, per):
    """Three bars centred on cx, in driver order, each with its value on top."""
    for j, (val, col) in enumerate(zip(values, (BEFORE, BROKEN, FIXED))):
        left = cx - 1.5 * bw - gap + j * (bw + gap)
        top = base - val * per
        d.rounded_rectangle((left, top, left + bw, base), 4, fill=col)
        d.rectangle((left, base - 4, left + bw, base), fill=col)   # square the baseline end
        text((left + bw / 2, top - 8), f"{val:.1f}" if val < 100 else f"{val:.0f}", 24, INK, True, anchor="ms")


def grid(x0, x1, ticks, per):
    for v in ticks:
        y = base - v * per
        d.line((x0, y, x1, y), fill=GRID if v else MUTED, width=2 if v == 0 else 1)
        text((x0 - 8, y), str(v), 20, MUTED, anchor="rm")


# --------------------------------------------------------------- left panel: text generation
text((60, 246), "Text generation (while the model writes)", 26, INK, True)
groups = [
    ("Qwen3 0.6B", "stock llama.cpp", (98.1, 12.8, 95.2)),
    ("Qwen3 4B", "GenieX's llama.cpp", (29.5, 9.0, 27.9)),
    ("Qwen3-Coder 30B", "stock llama.cpp", (26.8, 5.9, 26.6)),
]
x0, x1 = 120, 1030
gw = (x1 - x0) / len(groups)
grid(x0 - 10, x1, (0, 25, 50, 75, 100), 4.0)
for i, (name, build, values) in enumerate(groups):
    cx = x0 + gw * (i + 0.5)
    bars(cx, values, 80, 8, 4.0)
    text((cx, base + 14), name, 26, INK, True, anchor="ma")
    text((cx, base + 46), build, 20, MUTED, anchor="ma")

# --------------------------------------------------------------- right panel: prompt processing, its own scale
rx0, rx1 = 1150, 1540
text((1090, 246), "Prompt processing (while it reads)", 26, INK, True)
grid(rx0 - 10, rx1, (0, 100, 200, 300), 400 / 300)
bars((rx0 + rx1) / 2, (248.4, 68.2, 232.4), 90, 8, 400 / 300)
text(((rx0 + rx1) / 2, base + 14), "Qwen3-Coder 30B", 26, INK, True, anchor="ma")
text(((rx0 + rx1) / 2, base + 46), "stock llama.cpp", 20, MUTED, anchor="ma")

# --------------------------------------------------------------- footnote
foot = [
    "Surface Laptop, Snapdragon X2 Elite (Adreno X2-85), Windows 11 ARM64, AC power. 0.6B and 30B: stock llama.cpp b10566, the same build on all three drivers.",
    "4B: GenieX's llama.cpp, v0.9.3 on the first two drivers and v0.13.0 on the third. 32.0.172.2 and 32.0.181.0 measured 2026-10-29 (new, old, new);",
    "32.0.187.1 measured 2026-12-22, without a rollback; the NPU driver also differed that day. The two panels have different scales.",
]
for i, line in enumerate(foot):
    text((60, 835 + i * 26), line, 19, INK2)

img.save(OUT, optimize=True)
print("wrote", OUT, img.size)
