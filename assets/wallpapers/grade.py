"""Colour-grade the black-and-white Half Dome photo (see CREDITS).
Usage: python3 grade.py day|night < cropped-3840x2400.jpg > out.jpg"""
import sys, io
from PIL import Image, ImageOps, ImageChops, ImageFilter
mode = sys.argv[1]
im = Image.open(io.BytesIO(sys.stdin.buffer.read())).convert("L")
W, H = im.size
if mode == "day":
    # gradient map: tree shadows deep teal-green, mids slate blue-grey, highlights soft cool white
    stops = [(0, (30, 44, 46)), (70, (78, 96, 106)), (140, (140, 158, 178)), (200, (200, 212, 228)), (255, (246, 248, 252))]
    lift = 1.0
else:
    stops = [(0, (10, 14, 24)), (70, (28, 36, 58)), (140, (60, 72, 106)), (200, (102, 114, 152)), (255, (162, 174, 208))]
    lift = 1.0
def lut(ch):
    out = []
    for v in range(256):
        v2 = int(255 * (v / 255) ** (0.72 if mode == "day" else 0.9))
        for (a, ca), (b, cb) in zip(stops, stops[1:]):
            if a <= v2 <= b:
                t = (v2 - a) / (b - a)
                out.append(int(ca[ch] + (cb[ch] - ca[ch]) * t)); break
    return out
rgb = Image.merge("RGB", [im.point(lut(c)) for c in range(3)])
# a touch of warmth in the lit granite (bright areas, lower 3/4), cooler sky above
warm = Image.new("RGB", (W, H), (255, 236, 214) if mode == "day" else (210, 200, 230))
grad = Image.linear_gradient("L").resize((W, H))            # 0 top -> 255 bottom
mask = ImageChops.multiply(im.point(lambda v: max(0, v - 120) * 2), grad).filter(ImageFilter.GaussianBlur(6))
rgb = Image.composite(ImageChops.multiply(rgb, warm), rgb, ImageOps.invert(mask).point(lambda v: 255 - (255 - v) // 3))
if mode == "day":   # bluer sky toward the top, like a clearing storm
    sky = Image.new("RGB", (W, H), (150, 180, 220))
    fade = Image.linear_gradient("L").resize((W, H)).point(lambda v: min(255, 255 - int((255 - v) * 0.35)))
    rgb = Image.composite(rgb, ImageChops.multiply(rgb, sky).point(lambda v: min(255, int(v * 1.25))), fade)
buf = io.BytesIO()
rgb.save(buf, "JPEG", quality=88, optimize=True, progressive=True)
sys.stdout.buffer.write(buf.getvalue())
