"""Draw docs/images/adreno-driver-before-after.png from the measured figures.

    python docs/images/make-adreno-chart.py

The top section compares drivers; the bottom one compares GenieX 0.13.0 and 0.14.0.

Figures are from docs/data/adreno-driver-32.0.181.0.md: the stack-compare runs of 2026-10-29 (32.0.172.2 and 32.0.181.0)
and of 2026-12-22 (32.0.187.1, then again after the GenieX 0.14.0 update). Drawn with Pillow; the four series colours
pass the palette validator on a light surface; aqua and yellow are below 3:1 contrast, so every bar is labelled.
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
UPDATED = "#f2a600"  # categorical slot 4; also below 3:1
SERIES = (BEFORE, BROKEN, FIXED, UPDATED)
MINUS = "\u2212"

W, H = 1600, 1590
img = Image.new("RGB", (W, H), SURFACE)
d = ImageDraw.Draw(img)


def f(size, bold=False):
    return ImageFont.truetype(BOLD if bold else FONT, size)


def text(xy, s, size, fill=INK, bold=False, anchor="la"):
    d.text(xy, s, font=f(size, bold), fill=fill, anchor=anchor)


# --------------------------------------------------------------- header
text((60, 40), "Adreno 32.0.187.1 fixes the GPU (OpenCL) slowdown", 42, INK, True)
text((60, 100), "Snapdragon X2 Elite  \u00b7  llama.cpp on the GPU (OpenCL)  \u00b7  one laptop, on AC power  \u00b7  three driver versions, then a GenieX update", 24, INK2)
text((60, 134), "Tokens per second. Higher is better.", 24, INK2)

# legend
for lx, col, label in ((60, BEFORE, "32.0.172.2 (before)"), (380, BROKEN, "32.0.181.0 (slow)"), (680, FIXED, "32.0.187.1 (fixed)"),
                       (990, UPDATED, "32.0.187.1 + GenieX 0.14.0")):
    d.rounded_rectangle((lx, 184, lx + 24, 208), 4, fill=col)
    text((lx + 36, 184), label, 24, INK)

base = 740                     # baseline y, shared by both panels


def bars(cx, values, bw, gap, per, colours=SERIES, floor=base):
    """One bar per series centred on cx, in legend order, each with its value on top."""
    for j, (val, col) in enumerate(zip(values, colours)):
        left = cx - (len(values) * bw + (len(values) - 1) * gap) / 2 + j * (bw + gap)
        top = floor - val * per
        d.rounded_rectangle((left, top, left + bw, floor), 4, fill=col)
        d.rectangle((left, floor - 4, left + bw, floor), fill=col)   # square the baseline end
        text((left + bw / 2, top - 8), f"{val:.1f}" if val < 100 else f"{val:.0f}", 24, INK, True, anchor="ms")


def grid(x0, x1, ticks, per, floor=base):
    for v in ticks:
        y = floor - v * per
        d.line((x0, y, x1, y), fill=GRID if v else MUTED, width=2 if v == 0 else 1)
        text((x0 - 8, y), str(v), 20, MUTED, anchor="rm")


# --------------------------------------------------------------- left panel: text generation
text((60, 246), "Text generation (while the model writes)", 26, INK, True)
groups = [
    ("Qwen3 0.6B", "stock llama.cpp", (98.1, 12.8, 95.2, 95.4)),
    ("Qwen3 4B", "GenieX's llama.cpp", (29.5, 9.0, 27.9, 28.3)),
    ("Qwen3-Coder 30B", "stock llama.cpp", (26.8, 5.9, 26.6, 26.8)),
]
x0, x1 = 120, 1030
gw = (x1 - x0) / len(groups)
grid(x0 - 10, x1, (0, 25, 50, 75, 100), 4.0)
for i, (name, build, values) in enumerate(groups):
    cx = x0 + gw * (i + 0.5)
    bars(cx, values, 64, 6, 4.0)
    text((cx, base + 14), name, 26, INK, True, anchor="ma")
    text((cx, base + 46), build, 20, MUTED, anchor="ma")

# --------------------------------------------------------------- right panel: prompt processing, its own scale
rx0, rx1 = 1150, 1540
text((1090, 246), "Prompt processing (while it reads)", 26, INK, True)
grid(rx0 - 10, rx1, (0, 100, 200, 300), 400 / 300)
bars((rx0 + rx1) / 2, (248.4, 68.2, 232.4, 233.7), 80, 8, 400 / 300)
text(((rx0 + rx1) / 2, base + 14), "Qwen3-Coder 30B", 26, INK, True, anchor="ma")
text(((rx0 + rx1) / 2, base + 46), "stock llama.cpp", 20, MUTED, anchor="ma")

# --------------------------------------------------------------- second section: the GenieX update
# Same colours as above for the same things: aqua is GenieX 0.13.0 on 32.0.187.1, yellow is after the update.
d.line((60, 836, 1540, 836), fill=GRID, width=2)
text((60, 866), "What GenieX 0.14.0 changed: the larger differences, on the same driver (32.0.187.1)", 30, INK, True)
for lx, col, label in ((60, FIXED, "GenieX 0.13.0"), (380, UPDATED, "GenieX 0.14.0")):
    d.rounded_rectangle((lx, 920, lx + 24, 944), 4, fill=col)
    text((lx + 36, 920), label, 24, INK)

low = 1340                    # baseline y of the second section
UPDATE = (FIXED, UPDATED)


def pairs(x0, x1, groups, bw, per):
    """Before and after for each group, with the change under the name."""
    gw = (x1 - x0) / len(groups)
    for i, (name, detail, values) in enumerate(groups):
        cx = x0 + gw * (i + 0.5)
        bars(cx, values, bw, 6, per, UPDATE, low)
        text((cx, low + 14), name, 26, INK, True, anchor="ma")
        change = (values[1] / values[0] - 1) * 100
        sign = "+" if change >= 0 else MINUS
        text((cx, low + 46), f"{detail}  \u00b7  {sign}{abs(change):.0f}%", 20, MUTED, anchor="ma")


text((60, 982), "Text generation on the NPU", 26, INK, True)
grid(110, 1030, (0, 10, 20, 30, 40, 50), 5.6, low)
pairs(120, 1030, [("Qwen3 4B", "NPU", (34.1, 43.9)), ("Qwen3-Coder 30B", "NPU", (34.0, 40.6))], 90, 5.6)

text((1090, 982), "30B prompt processing", 26, INK, True)
grid(1140, 1540, (0, 250, 500, 750, 1000), 0.28, low)
pairs(1150, 1540, [("NPU", "30B", (917, 811)), ("GPU", "30B", (284, 379))], 72, 0.28)

# --------------------------------------------------------------- footnote
foot = [
    "Surface Laptop, Snapdragon X2 Elite (Adreno X2-85), Windows 11 ARM64, AC power. Top: 0.6B and 30B use stock llama.cpp b10566, the same build throughout;",
    "4B is GenieX's llama.cpp, v0.9.3 on the first two drivers, v0.13.0 on the third, v0.14.0 in the fourth series. 32.0.172.2 and 32.0.181.0 measured 2026-10-29;",
    "32.0.187.1 measured 2026-12-22, without a rollback; the NPU driver also differed from October. The fourth series' stock bars are means of six rounds",
    "(30B prompt processing ranged from 200 to 259). Bottom: geniex-bench, 512-token prompt, 128 generated, 3 repeats, 2026-12-22, with a restart between the",
    "versions. The 30B's 0.13.0 figures are from one session, its 0.14.0 figures from two. Each panel has its own scale.",
]
for i, line in enumerate(foot):
    text((60, 1436 + i * 26), line, 19, INK2)

img.save(OUT, optimize=True)
print("wrote", OUT, img.size)
