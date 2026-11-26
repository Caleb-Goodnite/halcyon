#!/usr/bin/env python3
"""Generate Halcyon OS artwork: wallpapers, logo, window decorations, boot and installer art.

Everything is drawn procedurally so the look is original and reproducible.
Usage: generate.py OUTDIR VERSION   (env R = path to the target rootfs, used for fonts)
"""
import math
import os
import random
import struct
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = sys.argv[1]
VERSION = sys.argv[2] if len(sys.argv) > 2 else "1.0"
ROOTFS = os.environ.get("R", "/srv/halcyon/work/rootfs")
ROOT = os.path.join(OUT, "rootfs")
S = 4  # supersampling factor for anti-aliased shapes

ACCENT = "#3d8ef7"
LIGHTS = {"close": (242, 102, 92), "hide": (245, 184, 61), "maximize": (76, 196, 99)}


def path(*parts):
    p = os.path.join(*parts)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


def hexrgb(h, a=255):
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)


def lerp(c1, c2, t):
    return tuple(round(a + (b - a) * t) for a, b in zip(c1, c2))


def find_font(*names):
    for base in ("/usr/share/fonts", os.path.join(ROOTFS, "usr/share/fonts")):
        for dirpath, _, files in os.walk(base):
            for n in names:
                if n in files:
                    return os.path.join(dirpath, n)
    return None


FONT = find_font("Inter-Regular.otf", "Inter-Regular.ttf", "InterVariable.ttf", "Inter.ttf")
FONT_BOLD = find_font("Inter-SemiBold.otf", "Inter-SemiBold.ttf", "Inter-Bold.otf") or FONT


def font(size, bold=False):
    f = FONT_BOLD if bold else FONT
    return ImageFont.truetype(f, size) if f else ImageFont.load_default()


# ---------------------------------------------------------------- logo (SVG)

LOGO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">
  <defs>
    <linearGradient id="g" x1="0.1" y1="0" x2="0.9" y2="1">
      <stop offset="0" stop-color="{c1}"/><stop offset="0.55" stop-color="{c2}"/><stop offset="1" stop-color="{c3}"/>
    </linearGradient>
    <mask id="m">
      <rect width="128" height="128" fill="#fff"/>
      <path d="M4 76 C 26 58, 44 92, 66 76 S 106 58, 126 74" fill="none" stroke="#000" stroke-width="10" stroke-linecap="round"/>
    </mask>
  </defs>
  <circle cx="64" cy="64" r="56" fill="url(#g)" mask="url(#m)"/>
</svg>
"""


def logo_svg(mono=None):
    if mono:
        return LOGO_SVG.format(c1=mono, c2=mono, c3=mono)
    return LOGO_SVG.format(c1="#7cc4ff", c2="#5b6cff", c3="#a75cff")


CONTROL_CENTER_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">
  <rect x="1" y="2.5" width="14" height="4.5" rx="2.25" fill="none" stroke="#2e3436" stroke-width="1.3"/>
  <circle cx="12.6" cy="4.75" r="1.5" fill="#2e3436"/>
  <rect x="1" y="9" width="14" height="4.5" rx="2.25" fill="#2e3436"/>
  <circle cx="3.4" cy="11.25" r="1.5" fill="#fff"/>
</svg>
"""


SEARCH_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">
  <circle cx="6.5" cy="6.5" r="4.6" fill="none" stroke="INK" stroke-width="1.6"/>
  <path d="M10 10 L14.5 14.5" stroke="INK" stroke-width="1.9" stroke-linecap="round"/>
</svg>
"""


def render_svg(svg_text, size, out):
    tmp = out + ".svg"
    with open(tmp, "w") as f:
        f.write(svg_text)
    subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size), "-o", out, tmp], check=True)
    os.remove(tmp)
    return Image.open(out).convert("RGBA")


def write_icons():
    icons = os.path.join(ROOT, "usr/share/icons/hicolor")
    with open(path(icons, "scalable/apps/halcyon-logo.svg"), "w") as f:
        f.write(logo_svg())
    for d in ("symbolic/apps", "scalable/apps"):
        with open(path(icons, f"{d}/halcyon-logo-symbolic.svg"), "w") as f:
            f.write(logo_svg("#2e3436"))
    for d in ("symbolic/apps", "scalable/apps"):
        with open(path(icons, f"{d}/halcyon-control-center-symbolic.svg"), "w") as f:
            f.write(CONTROL_CENTER_SVG)
    for size in (48, 128, 256):
        render_svg(logo_svg(), size, path(icons, f"{size}x{size}/apps/halcyon-logo.png"))
    # Small icon themes layered on elementary: they hold the menu-bar glyphs, dark for the
    # light appearance and white for dark, so switching appearance swaps them automatically.
    for theme, ink, base in (("Halcyon", "#1a1a1a", "elementary-xfce"), ("Halcyon-Dark", "#f2f2f2", "elementary-xfce-dark")):
        root = os.path.join(ROOT, "usr/share/icons", theme)
        with open(path(root, "index.theme"), "w") as f:
            f.write(f"""[Icon Theme]
Name={theme}
Comment=Halcyon menu bar icons on top of {base}
Inherits={base},hicolor
Directories=scalable/apps

[scalable/apps]
Size=16
MinSize=8
MaxSize=512
Type=Scalable
Context=Applications
""")
        with open(path(root, "scalable/apps/halcyon-logo-symbolic.svg"), "w") as f:
            f.write(logo_svg(ink))
        with open(path(root, "scalable/apps/halcyon-control-center-symbolic.svg"), "w") as f:
            f.write(CONTROL_CENTER_SVG.replace("#2e3436", ink).replace('fill="#fff"', 'fill="' + ("#ffffff" if ink != "#f2f2f2" else "#2b2b2b") + '"'))
        with open(path(root, "scalable/apps/halcyon-search-symbolic.svg"), "w") as f:
            f.write(SEARCH_SVG.replace("INK", ink))


# ---------------------------------------------------------------- wallpapers

PALETTES = {
    # Clear mountain morning: deep sky fading to a warm haze over layered granite ridges.
    "day": {
        "sky": ["#5d63a6", "#e48c98", "#f9c98f"],
        "ridges": ["#c3a3ad", "#9a8695", "#77707f", "#56566a", "#363847"],
        "mist": (255, 214, 196), "stars": False, "sun": (255, 214, 150),
    },
    # The same valley at dusk.
    "night": {
        "sky": ["#0a0e24", "#2a2452", "#b8657c"],
        "ridges": ["#57507e", "#423e6a", "#2f2d55", "#1f1f40", "#12122a"],
        "mist": (190, 160, 210), "stars": True, "sun": None,
    },
}


def ridge_line(n, rough, rnd):
    """1-D midpoint displacement: a natural-looking mountain skyline."""
    size = 1
    while size < n:
        size *= 2
    h = [0.0] * (size + 1)
    h[0], h[size] = rnd.uniform(-1, 1), rnd.uniform(-1, 1)
    step, scale = size, 1.0
    while step > 1:
        half = step // 2
        for i in range(half, size, step):
            h[i] = (h[i - half] + h[i + half]) / 2 + rnd.uniform(-scale, scale)
        step, scale = half, scale * rough
    return h[:n]


def wallpaper(kind, w=2560, h=1600, seed=11):
    rnd = random.Random(seed)
    pal = PALETTES[kind]
    sky = [hexrgb(c)[:3] for c in pal["sky"]]
    small = Image.new("RGB", (1, 128))
    for y in range(128):
        t = y / 127
        c = lerp(sky[0], sky[1], t / 0.6) if t < 0.6 else lerp(sky[1], sky[2], (t - 0.6) / 0.4)
        small.putpixel((0, y), c)
    img = small.resize((w, h), Image.BICUBIC).convert("RGBA")

    f = 2
    sw, sh = w // f, h // f
    if pal["sun"]:  # low sun glowing from the left
        glow = Image.new("RGBA", (sw // 4, sh // 4), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([-sw * 0.06, sh * 0.02, sw * 0.16, sh * 0.30], fill=pal["sun"] + (190,))
        glow = glow.filter(ImageFilter.GaussianBlur(sw // 28)).resize((w, h), Image.BICUBIC)
        img = Image.alpha_composite(img, glow)
    if pal["stars"]:
        stars = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(stars)
        for _ in range(700):
            x, y = rnd.uniform(0, w), rnd.uniform(0, h * 0.55) ** 1.0
            r = rnd.choice((0.8, 1.0, 1.2, 1.6))
            d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, rnd.randint(60, 200)))
        img = Image.alpha_composite(img, stars)

    n = len(pal["ridges"])
    for i, color in enumerate(pal["ridges"]):
        base = (0.46 if i == 1 else 0.50 + 0.085 * i)
        amp = (0.30 if i == 1 else 0.10 + 0.035 * i)
        line = ridge_line(sw + 1, 0.56 - 0.02 * i, rnd)
        lo, hi = min(line), max(line)
        pts = [(x, (base - amp * ((v - lo) / (hi - lo) - 0.5)) * sh) for x, v in enumerate(line)]
        pts += [(sw, sh), (0, sh)]
        layer = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        ImageDraw.Draw(layer).polygon(pts, fill=hexrgb(color))
        layer = layer.filter(ImageFilter.GaussianBlur(max(0.6, 2.2 - 0.5 * i)))
        img = Image.alpha_composite(img, layer.resize((w, h), Image.BICUBIC))
        if i < n - 1:  # valley haze between ridges
            mist = Image.new("RGBA", (1, 64), (0, 0, 0, 0))
            top = int(64 * (base + 0.02))
            for y in range(64):
                a = max(0, 1 - abs(y - top) / 10) * (70 - 10 * i)
                mist.putpixel((0, y), pal["mist"] + (int(a),))
            img = Image.alpha_composite(img, mist.resize((w, h), Image.BICUBIC))

    noise = Image.effect_noise((w, h), 18).convert("RGBA")
    return Image.blend(img, noise, 0.02).convert("RGB")


def write_wallpapers():
    for kind, name in (("day", "ridge-day"), ("night", "ridge-night")):
        wp = wallpaper(kind)
        wp.save(path(ROOT, f"usr/share/backgrounds/halcyon/{name}.jpg"), quality=90)
    return wp  # night version, reused for boot art


# ---------------------------------------------------------------- window decorations (xfwm4)

TITLE_H = 22
RADIUS = 5
BTN_W = 20
DOT = 12

XFWM_STYLES = {
    "Halcyon": {
        "active": ((237, 237, 237), (214, 214, 214)), "inactive": ((246, 246, 246), (246, 246, 246)),
        "outline": (0, 0, 0, 64), "outline_inactive": (0, 0, 0, 40), "sep": (0, 0, 0, 40),
        "highlight": (255, 255, 255, 190), "dot_inactive": (220, 220, 220),
        "text": "#4d4d4d", "text_inactive": "#b2b2b2",
    },
    "Halcyon-Dark": {
        "active": ((66, 66, 68), (52, 52, 54)), "inactive": ((46, 46, 48), (46, 46, 48)),
        "outline": (0, 0, 0, 170), "outline_inactive": (0, 0, 0, 140), "sep": (0, 0, 0, 120),
        "highlight": (255, 255, 255, 22), "dot_inactive": (86, 86, 92),
        "text": "#e6e6ea", "text_inactive": "#7c7c84",
    },
}


def title_template(style, state, width=64):
    top, bottom = style[state]
    outline = style["outline" if state == "active" else "outline_inactive"]
    W, H = width * S, TITLE_H * S
    grad = Image.new("RGBA", (1, H))
    for y in range(H):
        grad.putpixel((0, y), lerp(top, bottom, y / (H - 1)) + (255,))
    grad = grad.resize((W, H))
    mask = Image.new("L", (W, H), 0)
    box = [0, 0, W - 1, H + RADIUS * S * 2]
    ImageDraw.Draw(mask).rounded_rectangle(box, radius=RADIUS * S, fill=255)
    img = Image.composite(grad, Image.new("RGBA", (W, H), (0, 0, 0, 0)), mask)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([S, S, W - 1 - S, H + RADIUS * S * 2], radius=RADIUS * S - S, outline=style["highlight"], width=S)
    d.rounded_rectangle(box, radius=RADIUS * S, outline=outline, width=S)
    d.rectangle([0, H - S, W, H], fill=style["sep"])
    return img.resize((width, TITLE_H), Image.LANCZOS)


def draw_button(bg_column, color, glyph, kind):
    """Draw the light on its own layer, then place it on the exact 1x title background,
    so the title bar's edge lines stay pixel-crisp behind the buttons."""
    W, H = BTN_W * S, TITLE_H * S
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    cx, cy, r = W / 2, H / 2, DOT * S / 2
    ring = tuple(max(0, int(c * 0.82)) for c in color)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color + (255,), outline=ring + (255,), width=max(1, S // 2))
    sheen = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sheen).ellipse([cx - r * 0.8, cy - r * 0.95, cx + r * 0.8, cy + r * 0.1], fill=(255, 255, 255, 34))
    layer.alpha_composite(sheen)
    if glyph:
        g = (60, 20, 10, 165) if kind != "maximize" else (10, 60, 20, 165)
        lw, a = round(1.3 * S), 2.6 * S
        if kind == "close":
            d.line([cx - a, cy - a, cx + a, cy + a], fill=g, width=lw)
            d.line([cx - a, cy + a, cx + a, cy - a], fill=g, width=lw)
        elif kind == "hide":
            d.line([cx - a - S * 0.4, cy, cx + a + S * 0.4, cy], fill=g, width=lw)
        else:
            d.line([cx - a, cy, cx + a, cy], fill=g, width=lw)
            d.line([cx, cy - a, cx, cy + a], fill=g, width=lw)
    img = bg_column.convert("RGBA").resize((BTN_W, TITLE_H), Image.NEAREST)
    img.alpha_composite(layer.resize((BTN_W, TITLE_H), Image.LANCZOS))
    return img


def write_xfwm4():
    for name, st in XFWM_STYLES.items():
        out = os.path.join(ROOT, "usr/share/themes", name, "xfwm4")
        os.makedirs(out, exist_ok=True)
        for state in ("active", "inactive"):
            t = title_template(st, state)
            w = t.width
            t.crop((0, 0, RADIUS, TITLE_H)).save(f"{out}/top-left-{state}.png")
            t.crop((w - RADIUS, 0, w, TITLE_H)).save(f"{out}/top-right-{state}.png")
            mid = t.crop((RADIUS, 0, RADIUS + 8, TITLE_H))
            for i in range(1, 6):
                mid.save(f"{out}/title-{i}-{state}.png")
            line = st["outline" if state == "active" else "outline_inactive"]
            for part, size in (("left", (1, 8)), ("right", (1, 8)), ("bottom", (8, 1)),
                               ("bottom-left", (1, 1)), ("bottom-right", (1, 1))):
                Image.new("RGBA", size, line).save(f"{out}/{part}-{state}.png")
            col = t.crop((w // 2, 0, w // 2 + 1, TITLE_H))
            for kind, color in LIGHTS.items():
                base = color if state == "active" else st["dot_inactive"]
                states = {
                    state: draw_button(col, base, False, kind),
                    "prelight": draw_button(col, color, True, kind),
                    "pressed": draw_button(col, tuple(int(c * 0.82) for c in color), True, kind),
                }
                for s, im in states.items():
                    if state == "inactive" and s != "inactive":
                        continue
                    im.save(f"{out}/{kind}-{s}.png")
                    if kind == "maximize":
                        im.save(f"{out}/maximize-toggled-{s}.png")
            blank = col.resize((1, TITLE_H))
            for extra in ("menu", "shade", "stick"):
                for s in ("active", "inactive", "prelight", "pressed"):
                    blank.save(f"{out}/{extra}-{s}.png")
        with open(f"{out}/themerc", "w") as f:
            f.write(f"""# Halcyon window decorations (generated)
button_offset=6
button_spacing=0
full_width_title=true
title_horizontal_offset=0
title_vertical_offset_active=0
title_vertical_offset_inactive=0
title_shadow_active=false
title_shadow_inactive=false
show_app_icon=false
active_text_color={st['text']}
inactive_text_color={st['text_inactive']}
""")


# ---------------------------------------------------------------- boot splash, GRUB, installer

def write_plymouth(logo_white):
    out = os.path.join(ROOT, "usr/share/plymouth/themes/halcyon")
    os.makedirs(out, exist_ok=True)
    logo_white.resize((112, 112), Image.LANCZOS).save(f"{out}/watermark.png")
    Image.new("RGBA", (1, 1), (0, 0, 0, 0)).save(f"{out}/throbber-0001.png")


def pf2_name(fn):
    data = open(fn, "rb").read()
    i = data.index(b"NAME")
    n = struct.unpack(">I", data[i + 4:i + 8])[0]
    return data[i + 8:i + 8 + n].rstrip(b"\0").decode()


def write_grub(night, logo_white):
    out = os.path.join(OUT, "grub")
    theme = os.path.join(out, "theme")
    os.makedirs(theme, exist_ok=True)
    bg = night.resize((1920, 1200), Image.LANCZOS).convert("RGBA")
    bg = Image.alpha_composite(bg, Image.new("RGBA", bg.size, (0, 0, 0, 110))).convert("RGB")
    bg.save(f"{theme}/background.png")
    logo_white.resize((88, 88), Image.LANCZOS).save(f"{theme}/logo.png")
    pill = (255, 255, 255, 34)
    h = 40
    end = Image.new("RGBA", (h * S, h * S), (0, 0, 0, 0))
    ImageDraw.Draw(end).ellipse([0, 0, h * S - 1, h * S - 1], fill=pill)
    end = end.resize((h, h), Image.LANCZOS)
    end.crop((0, 0, h // 2, h)).save(f"{theme}/select_w.png")
    end.crop((h // 2, 0, h, h)).save(f"{theme}/select_e.png")
    Image.new("RGBA", (1, h), pill).save(f"{theme}/select_c.png")

    names = {}
    src = FONT or find_font("DejaVuSans.ttf")
    for size in (14, 18):
        fn = os.path.join(out, f"halcyon-{size}.pf2")
        subprocess.run(["grub-mkfont", "-s", str(size), "-o", fn, src], check=True)
        names[size] = pf2_name(fn)
    with open(f"{theme}/theme.txt", "w") as f:
        f.write(f"""# Halcyon GRUB theme (generated)
title-text: ""
desktop-image: "background.png"
desktop-color: "#0b0f24"
terminal-font: "{names[14]}"

+ image {{ left = 50%-44 top = 24% width = 88 height = 88 file = "logo.png" }}

+ boot_menu {{
  left = 32%
  width = 36%
  top = 42%
  height = 40%
  item_font = "{names[18]}"
  item_color = "#b9bfd3"
  selected_item_color = "#ffffff"
  item_height = 40
  item_padding = 18
  item_spacing = 6
  icon_width = 0
  icon_height = 0
  selected_item_pixmap_style = "select_*.png"
  scrollbar = false
}}

+ label {{
  top = 88%
  left = 0
  width = 100%
  align = "center"
  id = "__timeout__"
  text = "Starting in %d seconds"
  color = "#8a90a8"
  font = "{names[14]}"
}}
""")


def write_calamares(day, logo):
    out = os.path.join(ROOT, "etc/calamares/branding/halcyon")
    os.makedirs(out, exist_ok=True)
    logo.resize((128, 128), Image.LANCZOS).save(f"{out}/logo.png")
    slides = [
        ("Welcome to Halcyon OS", "A calm, familiar desktop that stays out of your way."),
        ("Nothing is collected", "No accounts, no tracking. Privacy & Security shows what talks to the internet."),
        ("Yours to change", "Open source all the way down. Tweak, script and customize anything."),
    ]
    W, H = 800, 440
    for i, (title, body) in enumerate(slides, 1):
        im = day.resize((W, int(W * day.height / day.width)), Image.LANCZOS).crop((0, 30, W, 30 + H)).convert("RGBA")
        im = Image.alpha_composite(im, Image.new("RGBA", (W, H), (255, 255, 255, 120)))
        d = ImageDraw.Draw(im)
        im.alpha_composite(logo.resize((84, 84), Image.LANCZOS), (W // 2 - 42, 92))
        tf, bf = font(34, True), font(18)
        tw = d.textlength(title, font=tf)
        d.text(((W - tw) / 2, 210), title, font=tf, fill=(28, 28, 34))
        bw = d.textlength(body, font=bf)
        d.text(((W - bw) / 2, 264), body, font=bf, fill=(60, 60, 70))
        im.convert("RGB").save(f"{out}/slide{i}.png")
    welcome = day.resize((600, int(600 * day.height / day.width)), Image.LANCZOS).crop((0, 60, 600, 260)).convert("RGBA")
    welcome.alpha_composite(logo.resize((120, 120), Image.LANCZOS), (240, 40))
    welcome.convert("RGB").save(f"{out}/welcome.png")


def main():
    os.makedirs(ROOT, exist_ok=True)
    write_icons()
    tmp = os.path.join(OUT, "tmp")
    os.makedirs(tmp, exist_ok=True)
    logo = render_svg(logo_svg(), 512, f"{tmp}/logo.png")
    logo_white = render_svg(logo_svg("#ffffff"), 512, f"{tmp}/logo-white.png")
    night = write_wallpapers()
    day = Image.open(os.path.join(ROOT, "usr/share/backgrounds/halcyon/ridge-day.jpg"))
    write_xfwm4()
    write_plymouth(logo_white)
    write_grub(night, logo_white)
    write_calamares(day, logo)
    print("artwork generated in", OUT)


if __name__ == "__main__":
    main()
