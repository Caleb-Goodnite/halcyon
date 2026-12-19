#!/usr/bin/env python3
"""Generate Halcyon OS artwork: wallpapers, logo, window decorations, boot and installer art.

Everything is drawn procedurally so the look is original and reproducible.
Usage: generate.py OUTDIR VERSION   (env R = path to the target rootfs, used for fonts)
"""
import math
import os
import shutil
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


# Notification Center in the menu bar: a short list, three dots and three lines.
NOTIFICATION_CENTER_SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">
<g fill="INK"><circle cx="2.6" cy="3.5" r="1.35"/><circle cx="2.6" cy="8" r="1.35"/><circle cx="2.6" cy="12.5" r="1.35"/>
<rect x="5.6" y="2.8" width="9" height="1.4" rx="0.7"/><rect x="5.6" y="7.3" width="9" height="1.4" rx="0.7"/>
<rect x="5.6" y="11.8" width="9" height="1.4" rx="0.7"/></g></svg>
"""

SEARCH_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">
  <circle cx="6.5" cy="6.5" r="4.6" fill="none" stroke="INK" stroke-width="1.6"/>
  <path d="M10 10 L14.5 14.5" stroke="INK" stroke-width="1.9" stroke-linecap="round"/>
</svg>
"""


def wifi_svg(level, ink):
    """Wi-Fi fan: a dot and three arcs in a 90-degree wedge. level None = outline only (off);
    otherwise the dot and the first `level` arcs are solid and the rest faint (-1 = all faint)."""
    import math
    cx, cy = 8.0, 14.2
    bands = [(0.0, 2.3), (3.4, 5.4), (6.5, 8.5), (9.6, 11.2)]
    a0, a1 = math.radians(-135), math.radians(-45)

    def sector(r0, r1):
        p = lambda r, a: f"{cx + r * math.cos(a):.2f} {cy + r * math.sin(a):.2f}"
        if r0 == 0:
            return f"M{cx} {cy} L{p(r1, a0)} A{r1} {r1} 0 0 1 {p(r1, a1)} Z"
        return (f"M{p(r0, a0)} L{p(r1, a0)} A{r1} {r1} 0 0 1 {p(r1, a1)} "
                f"L{p(r0, a1)} A{r0} {r0} 0 0 0 {p(r0, a0)} Z")
    parts = []
    for i, (r0, r1) in enumerate(bands):
        d = sector(r0, r1)
        if level is None:
            parts.append(f'<path d="{d}" fill="none" stroke="{ink}" stroke-width="0.8" stroke-linejoin="round" opacity="0.75"/>')
        else:
            parts.append(f'<path d="{d}" fill="{ink}" opacity="{1 if i <= level else 0.25}"/>')
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">' + "".join(parts) + "</svg>\n"


LOCK_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">
  <path d="M5 7 V5.2 a3 3 0 0 1 6 0 V7" fill="none" stroke="INK" stroke-width="1.5"/>
  <rect x="3.5" y="7" width="9" height="7" rx="1.4" fill="INK"/>
</svg>
"""


# Folders: light blue, flat with a soft gradient, and an engraved glyph on the front.
FOLDER_GLYPHS = {
    "": "",
    "documents": '<path d="M26 29.5h9l5 5V49H26z M35 29.5v5h5 M29.5 39.5h7 M29.5 43.5h7"/>',
    "download": '<circle cx="32" cy="40" r="8.5"/><path d="M32 34.5v10.5 M27.8 41l4.2 4.2 4.2-4.2"/>',
    "music": '<path d="M30 46V33.5l10-2.2V44"/><circle cx="27.6" cy="46" r="2.5" fill="G"/><circle cx="37.6" cy="44" r="2.5" fill="G"/>',
    "pictures": '<rect x="23.5" y="32" width="17" height="15" rx="1.5"/><path d="M24 45.5l6-6.5 4 4 2.6-2.6 3.9 3.9"/><circle cx="36" cy="36" r="1.6" fill="G"/>',
    "videos": '<rect x="23.5" y="32" width="17" height="16" rx="2"/><path d="M29.5 36v8l7-4z" fill="G"/>',
    "templates": '<path d="M24.5 33h15 M32 33v15 M27 48h10"/>',
    "publicshare": '<circle cx="32" cy="35.5" r="3.6"/><path d="M24.8 48.5a7.2 6.4 0 0 1 14.4 0"/>',
    "remote": '<circle cx="32" cy="40" r="8.5"/><ellipse cx="32" cy="40" rx="3.6" ry="8.5"/><path d="M23.5 40h17"/>',
    "desktop": '<rect x="23" y="31.5" width="18" height="12.5" rx="1.5"/><path d="M32 44v3.5 M28 48h8"/>',
    "home": '<path d="M23.5 40.5l8.5-7.5 8.5 7.5 M26.8 38v10h10.4V38"/>',
}
FOLDER_ICONS = {
    "": ["folder", "folder-open", "folder-drag-accept", "folder-visiting", "inode-directory"],
    "documents": ["folder-documents", "folder-documents-open"],
    "download": ["folder-download", "folder-download-open"],
    "music": ["folder-music", "folder-music-open"],
    "pictures": ["folder-pictures", "folder-pictures-open"],
    "videos": ["folder-videos", "folder-videos-open"],
    "templates": ["folder-templates", "folder-templates-open"],
    "publicshare": ["folder-publicshare", "folder-publicshare-open"],
    "remote": ["folder-remote", "folder-remote-open", "network-workgroup"],
    "desktop": ["user-desktop"],
    "home": ["user-home", "folder-home"],
}


def folder_svg(glyph):
    g = FOLDER_GLYPHS[glyph]
    art = ""
    if g:
        # engraved: a white edge one step below, then the darker glyph on top
        art = (f'<g fill="none" stroke="#ffffff" stroke-opacity="0.45" stroke-width="2" stroke-linecap="round" '
               f'stroke-linejoin="round" transform="translate(0 0.9)">{g.replace("fill=\"G\"", "fill=\"#ffffff\"")}</g>'
               f'<g fill="none" stroke="#3b84c4" stroke-opacity="0.62" stroke-width="2" stroke-linecap="round" '
               f'stroke-linejoin="round">{g.replace("fill=\"G\"", "fill=\"#3b84c4\"")}</g>')
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <defs>
    <linearGradient id="front" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#9ad3fa"/><stop offset="1" stop-color="#6db4ef"/>
    </linearGradient>
    <linearGradient id="back" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#6fb5ee"/><stop offset="1" stop-color="#4f9ae0"/>
    </linearGradient>
  </defs>
  <path d="M6 13.5a2.5 2.5 0 0 1 2.5-2.5h14.2a3 3 0 0 1 2.2 1l2.6 2.8h28a2.5 2.5 0 0 1 2.5 2.5V53H6z" fill="url(#back)"/>
  <rect x="4" y="19.5" width="56" height="36.5" rx="3" fill="#3f86c9" opacity="0.35"/>
  <rect x="4" y="19" width="56" height="36.5" rx="3" fill="url(#front)"/>
  <rect x="4.5" y="19.5" width="55" height="1.2" rx="0.6" fill="#ffffff" opacity="0.55"/>
  <path d="M4 52.5v0.5a3 3 0 0 0 3 3h50a3 3 0 0 0 3-3v-0.5a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3z" fill="#3f86c9" opacity="0.6"/>
  {art}
</svg>
"""


# ---------------------------------------------------------------- original app icons (Yosemite-era style)

SHADOW = """<filter id="sh" x="-20%" y="-20%" width="140%" height="150%">
  <feDropShadow dx="0" dy="2.5" stdDeviation="2.5" flood-color="#000" flood-opacity="0.28"/></filter>"""

MUSIC_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><defs>""" + SHADOW + """
  <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="#ff6aa2"/><stop offset="0.5" stop-color="#9b5cff"/><stop offset="1" stop-color="#3f6dff"/></linearGradient>
  <linearGradient id="hi" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#fff" stop-opacity="0.35"/><stop offset="0.5" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>
  <circle cx="64" cy="62" r="54" fill="url(#g)" filter="url(#sh)"/>
  <circle cx="64" cy="62" r="54" fill="url(#hi)"/>
  <circle cx="64" cy="62" r="53.5" fill="none" stroke="#000" stroke-opacity="0.12"/>
  <g fill="#fff">
    <path d="M50 40 L88 31 L88 43 L50 52 Z"/>
    <rect x="50" y="44" width="6" height="40" rx="1"/>
    <rect x="82" y="35" width="6" height="40" rx="1"/>
    <ellipse cx="45" cy="85" rx="11" ry="8.5" transform="rotate(-18 45 85)"/>
    <ellipse cx="77" cy="76" rx="11" ry="8.5" transform="rotate(-18 77 76)"/></g></svg>"""

MAIL_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><defs>""" + SHADOW + """
  <linearGradient id="p" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#e4e9f0"/></linearGradient>
  <linearGradient id="f" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f4f6f9"/><stop offset="1" stop-color="#d7dee8"/></linearGradient>
  <linearGradient id="st" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#6fb2ff"/><stop offset="1" stop-color="#2f7ae6"/></linearGradient>
  <clipPath id="c"><rect x="10" y="30" width="108" height="72" rx="6"/></clipPath></defs>
  <rect x="10" y="30" width="108" height="72" rx="6" fill="url(#p)" filter="url(#sh)"/>
  <g clip-path="url(#c)">
    <path d="M10 102 L64 64 L118 102 Z" fill="#000" fill-opacity="0.05"/>
    <path d="M10 30 L64 72 L118 30 Z" fill="url(#f)" stroke="#a9b6c7" stroke-width="1.2"/>
    <g fill="#3d8ef7"><path d="M10 30 h10 l-10 8z"/><path d="M118 102 h-10 l10 -8z"/></g></g>
  <rect x="10.5" y="30.5" width="107" height="71" rx="5.5" fill="none" stroke="#000" stroke-opacity="0.14"/>
  <g transform="translate(84 74)">
    <rect width="26" height="20" rx="1.5" fill="#fff" stroke="#b8c2cf" stroke-dasharray="2 1.4"/>
    <rect x="3" y="3" width="20" height="14" rx="1" fill="url(#st)"/>
    <path d="M5 12 q4 -4 8 0 t8 0" fill="none" stroke="#fff" stroke-width="1.8"/></g></svg>"""

def calendar_svg(blank):
    grid = "" if blank else "".join(
        f'<rect x="{30 + c * 14}" y="{58 + r * 13}" width="9" height="8" rx="1.5" fill="{"#f0504a" if (r, c) == (1, 3) else "#c9c9ce"}"/>'
        for r in range(3) for c in range(5))
    return """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><defs>""" + SHADOW + """
  <linearGradient id="b" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ff6b5f"/><stop offset="1" stop-color="#e2443b"/></linearGradient>
  <linearGradient id="p" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#ececef"/></linearGradient>
  <clipPath id="c"><rect x="18" y="14" width="92" height="100" rx="10"/></clipPath></defs>
  <rect x="18" y="14" width="92" height="100" rx="10" fill="url(#p)" filter="url(#sh)"/>
  <g clip-path="url(#c)"><rect x="18" y="14" width="92" height="30" fill="url(#b)"/>
    <rect x="18" y="44" width="92" height="1.2" fill="#000" fill-opacity="0.12"/></g>
  <rect x="18.5" y="14.5" width="91" height="99" rx="9.5" fill="none" stroke="#000" stroke-opacity="0.15"/>""" + grid + "</svg>"

CONTACTS_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><defs>""" + SHADOW + """
  <linearGradient id="k" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#5cc6b9"/><stop offset="1" stop-color="#25877e"/></linearGradient></defs>
  <g fill="#f2f2f2" stroke="#000" stroke-opacity="0.12">
    <rect x="98" y="24" width="10" height="16" rx="2" fill="#f6c343"/>
    <rect x="98" y="44" width="10" height="16" rx="2" fill="#ef6f5e"/>
    <rect x="98" y="64" width="10" height="16" rx="2" fill="#6aa8f5"/></g>
  <rect x="20" y="14" width="84" height="100" rx="8" fill="url(#k)" filter="url(#sh)"/>
  <rect x="20" y="14" width="12" height="100" rx="6" fill="#000" fill-opacity="0.16"/>
  <rect x="20.5" y="14.5" width="83" height="99" rx="7.5" fill="none" stroke="#000" stroke-opacity="0.15"/>
  <g fill="#fff"><circle cx="66" cy="52" r="15"/>
    <path d="M38 96 c2 -18 14 -25 28 -25 s26 7 28 25 z"/></g></svg>"""

PHOTOS_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><defs>""" + SHADOW + """
  <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7db8ff"/><stop offset="1" stop-color="#d8ecff"/></linearGradient>
  <linearGradient id="m1" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7c8a9e"/><stop offset="1" stop-color="#4c5a6c"/></linearGradient>
  <linearGradient id="m2" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5f9e5a"/><stop offset="1" stop-color="#3d7a3b"/></linearGradient></defs>
  <rect x="22" y="22" width="84" height="72" rx="3" fill="#f7f7f7" transform="rotate(-9 64 58)" filter="url(#sh)"/>
  <g filter="url(#sh)"><rect x="18" y="32" width="92" height="76" rx="3" fill="#ffffff"/></g>
  <rect x="25" y="39" width="78" height="56" fill="url(#sky)"/>
  <circle cx="86" cy="54" r="7" fill="#ffd34d"/>
  <path d="M25 95 L25 80 L46 58 L62 74 L74 64 L103 90 L103 95 Z" fill="url(#m1)"/>
  <path d="M25 95 L25 88 Q50 76 72 84 T103 82 L103 95 Z" fill="url(#m2)"/>
  <rect x="18.5" y="32.5" width="91" height="75" rx="2.5" fill="none" stroke="#000" stroke-opacity="0.15"/></svg>"""

def gear_path(cx, cy, teeth, r_out, r_in, hole):
    """A gear outline (teeth with sloped flanks) and its centre hole, as one even-odd path."""
    pts = []
    step = 2 * math.pi / teeth
    for i in range(teeth):
        a = i * step
        for da, r in ((-0.30, r_in), (-0.17, r_out), (0.17, r_out), (0.30, r_in)):
            pts.append((cx + r * math.cos(a + da * step), cy + r * math.sin(a + da * step)))
    d = "M" + " L".join(f"{x:.2f} {y:.2f}" for x, y in pts) + " Z"
    d += f" M{cx + hole} {cy} a{hole} {hole} 0 1 0 {-2 * hole} 0 a{hole} {hole} 0 1 0 {2 * hole} 0 Z"
    return d


SETTINGS_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><defs>""" + SHADOW + """
  <linearGradient id="t" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#9aa1aa"/><stop offset="1" stop-color="#5d646e"/></linearGradient>
  <linearGradient id="gr" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f4f5f7"/><stop offset="1" stop-color="#c3c8cf"/></linearGradient>
  <linearGradient id="hi" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0.30"/><stop offset="0.5" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>
  <rect x="12" y="12" width="104" height="104" rx="24" fill="url(#t)" filter="url(#sh)"/>
  <rect x="12" y="12" width="104" height="104" rx="24" fill="url(#hi)"/>
  <rect x="12.5" y="12.5" width="103" height="103" rx="23.5" fill="none" stroke="#000" stroke-opacity="0.18"/>
  <path d='""" + gear_path(64, 64, 12, 40, 32, 13) + """' fill="url(#gr)" fill-rule="evenodd" stroke="#3d434b" stroke-opacity="0.45"/>
  <circle cx="64" cy="64" r="22" fill="none" stroke="#8a919b" stroke-width="3"/>
  <circle cx="64" cy="64" r="13" fill="none" stroke="#3d434b" stroke-opacity="0.45"/></svg>"""

APPS_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><defs>""" + SHADOW + """
  <radialGradient id="b" cx="0.5" cy="0.35" r="0.7"><stop offset="0" stop-color="#4a5468"/><stop offset="1" stop-color="#232838"/></radialGradient>
  <linearGradient id="hi" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0.22"/><stop offset="0.5" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>
  <circle cx="64" cy="62" r="54" fill="url(#b)" filter="url(#sh)"/>
  <circle cx="64" cy="62" r="54" fill="url(#hi)"/>
  <circle cx="64" cy="62" r="53.5" fill="none" stroke="#000" stroke-opacity="0.25"/>""" + "".join(
    f'<rect x="{35 + c * 21}" y="{33 + r * 21}" width="16" height="16" rx="4.5" fill="{col}"/>'
    for (r, c), col in zip([(r, c) for r in range(3) for c in range(3)],
                           ["#ff6b5f", "#ffb340", "#ffd84d", "#5fd36b", "#3ec7e0", "#4c8dff",
                            "#9d6bff", "#ff6fb5", "#e8ecf2"])) + "</svg>"

DMS_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><defs>""" + SHADOW + """
  <linearGradient id="m" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#eef0f3"/><stop offset="0.55" stop-color="#c9ced6"/><stop offset="1" stop-color="#9ba2ad"/></linearGradient>
  <linearGradient id="f" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5a616c"/><stop offset="1" stop-color="#363b43"/></linearGradient></defs>
  <g filter="url(#sh)">
    <rect x="12" y="34" width="104" height="58" rx="9" fill="url(#m)"/>
    <rect x="12" y="78" width="104" height="14" rx="0" fill="url(#f)"/>
    <path d="M12 78 h104 v5 a9 9 0 0 1 -9 9 h-86 a9 9 0 0 1 -9 -9z" fill="url(#f)"/></g>
  <rect x="12.5" y="34.5" width="103" height="57" rx="8.5" fill="none" stroke="#000" stroke-opacity="0.2"/>
  <g fill="#000" fill-opacity="0.18"><circle cx="22" cy="44" r="2.2"/><circle cx="106" cy="44" r="2.2"/></g>
  <circle cx="24" cy="85" r="2.6" fill="#59e07a"/>
  <g fill="#9aa3ae"><rect x="34" y="83.5" width="22" height="3" rx="1.5"/></g>
  <g transform="translate(84 62)">
    <circle r="27" fill="#fff" filter="url(#sh)"/>
    <path d="M0 0 L0 -23 A23 23 0 0 1 21.9 -7.1 Z" fill="#ff9f2e"/>
    <path d="M0 0 L21.9 -7.1 A23 23 0 0 1 -13.5 18.6 Z" fill="#3e8ef7"/>
    <path d="M0 0 L-13.5 18.6 A23 23 0 0 1 0 -23 Z" fill="#45c486"/>
    <circle r="8" fill="#fff"/></g></svg>"""

HORIZON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><defs>""" + SHADOW + """
  <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1846c9"/><stop offset="0.45" stop-color="#4b8bf4"/><stop offset="0.62" stop-color="#ffc681"/></linearGradient>
  <linearGradient id="sea" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1d43a6"/><stop offset="1" stop-color="#0d2363"/></linearGradient>
  <radialGradient id="sun" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="#fffdf0"/><stop offset="0.7" stop-color="#ffe08a"/><stop offset="1" stop-color="#ffc34d"/></radialGradient>
  <clipPath id="c"><circle cx="64" cy="64" r="49"/></clipPath></defs>
  <circle cx="64" cy="64" r="56" fill="#f5f6f8" filter="url(#sh)"/>
  <circle cx="64" cy="64" r="55.5" fill="none" stroke="#000" stroke-opacity="0.12"/>
  <g clip-path="url(#c)">
    <rect width="128" height="128" fill="url(#sky)"/>
    <circle cx="64" cy="77" r="17" fill="url(#sun)"/>
    <path d="M10 78 C22 66 36 65 50 78 Z" fill="#2d56b8"/><path d="M76 78 C90 63 104 63 120 78 Z" fill="#284fae"/>
    <rect y="77" width="128" height="51" fill="url(#sea)"/>
    <g fill="#ffd877"><rect x="49" y="82" width="30" height="2.6" rx="1.3" opacity="0.9"/>
      <rect x="54" y="88" width="20" height="2.6" rx="1.3" opacity="0.7"/><rect x="59" y="94" width="10" height="2.6" rx="1.3" opacity="0.5"/></g></g>
  <circle cx="64" cy="64" r="49" fill="none" stroke="#000" stroke-opacity="0.18"/></svg>"""

SYSINFO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><defs>""" + SHADOW + """
  <linearGradient id="chip" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4b525c"/><stop offset="1" stop-color="#23272d"/></linearGradient>
  <linearGradient id="die" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#d9dde3"/><stop offset="1" stop-color="#9aa2ad"/></linearGradient>
  <linearGradient id="i" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4fa3ff"/><stop offset="1" stop-color="#1f6fe0"/></linearGradient></defs>
  <g fill="#b9c0c9">""" + "".join(f'<rect x="{30 + k * 12}" y="14" width="5" height="12" rx="1.5"/><rect x="{30 + k * 12}" y="102" width="5" height="12" rx="1.5"/>'
                               f'<rect x="14" y="{30 + k * 12}" width="12" height="5" rx="1.5"/><rect x="102" y="{30 + k * 12}" width="12" height="5" rx="1.5"/>'
                               for k in range(6)) + """</g>
  <rect x="22" y="22" width="84" height="84" rx="12" fill="url(#chip)" filter="url(#sh)"/>
  <rect x="38" y="38" width="52" height="52" rx="6" fill="url(#die)"/>
  <rect x="38.5" y="38.5" width="51" height="51" rx="5.5" fill="none" stroke="#000" stroke-opacity="0.2"/>
  <g transform="translate(88 88)" filter="url(#sh)"><circle r="22" fill="url(#i)"/>
    <circle r="21.2" fill="none" stroke="#fff" stroke-opacity="0.9" stroke-width="1.6"/>
    <circle cy="-10" r="3.6" fill="#fff"/><rect x="-3.2" y="-3" width="6.4" height="17" rx="2" fill="#fff"/></g></svg>"""

SCRIPT_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><defs>""" + SHADOW + """
  <linearGradient id="pg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#e4e7ec"/></linearGradient>
  <linearGradient id="pl" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5fd17a"/><stop offset="1" stop-color="#2f9e48"/></linearGradient></defs>
  <rect x="22" y="12" width="78" height="100" rx="8" fill="url(#pg)" filter="url(#sh)"/>
  <rect x="22.5" y="12.5" width="77" height="99" rx="7.5" fill="none" stroke="#000" stroke-opacity="0.15"/>
  <g stroke-linecap="round" stroke-width="5" fill="none">
    <path d="M34 30 h18" stroke="#c74bd6"/><path d="M57 30 h26" stroke="#3e8ef7"/>
    <path d="M42 44 h30" stroke="#8a929e"/><path d="M42 58 h14" stroke="#e0453c"/><path d="M61 58 h20" stroke="#8a929e"/>
    <path d="M42 72 h24" stroke="#f09a37"/><path d="M34 86 h12" stroke="#c74bd6"/></g>
  <g transform="translate(92 92)" filter="url(#sh)"><circle r="21" fill="url(#pl)"/>
    <path d="M-6 -10 L11 0 L-6 10 Z" fill="#fff"/></g></svg>"""

AUDIO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><defs>""" + SHADOW + """
  <linearGradient id="bx" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f0f2f5"/><stop offset="1" stop-color="#b8bec7"/></linearGradient>
  <linearGradient id="wv" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#ff7a59"/><stop offset="0.5" stop-color="#f5c542"/><stop offset="1" stop-color="#4fc3f7"/></linearGradient></defs>
  <rect x="12" y="22" width="104" height="84" rx="12" fill="url(#bx)" filter="url(#sh)"/>
  <rect x="12.5" y="22.5" width="103" height="83" rx="11.5" fill="none" stroke="#000" stroke-opacity="0.18"/>
  <rect x="22" y="32" width="84" height="34" rx="6" fill="#20242a"/>
  <path d="M28 49 C34 49 34 37 40 37 S46 61 52 61 S58 41 64 41 S70 57 76 57 S82 45 88 45 S94 52 100 49" stroke="url(#wv)" stroke-width="3.4" fill="none" stroke-linecap="round"/>
  <g>""" + "".join(f'<rect x="{22 + k * 12}" y="72" width="11" height="26" rx="2" fill="#fff" stroke="#000" stroke-opacity="0.25"/>' for k in range(7)) + """</g>
  <g fill="#2a2e35">""" + "".join(f'<rect x="{30 + k * 12}" y="72" width="6" height="15" rx="1.5"/>' for k in (0, 1, 3, 4, 5)) + """</g></svg>"""

STORE_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><defs>""" + SHADOW + """
  <linearGradient id="t" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3fc0ff"/><stop offset="1" stop-color="#1665e0"/></linearGradient>
  <linearGradient id="hi" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0.30"/><stop offset="0.5" stop-color="#fff" stop-opacity="0"/></linearGradient>
  <linearGradient id="bag" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#e3ecf8"/></linearGradient></defs>
  <rect x="12" y="12" width="104" height="104" rx="24" fill="url(#t)" filter="url(#sh)"/>
  <rect x="12" y="12" width="104" height="104" rx="24" fill="url(#hi)"/>
  <rect x="12.5" y="12.5" width="103" height="103" rx="23.5" fill="none" stroke="#000" stroke-opacity="0.16"/>
  <path d="M50 48 V42 a14 14 0 0 1 28 0 V48" fill="none" stroke="#fff" stroke-width="6" stroke-linecap="round"/>
  <path d="M36 46 h56 a3 3 0 0 1 3 2.8 l3.2 44 a6 6 0 0 1 -6 6.4 H35.8 a6 6 0 0 1 -6 -6.4 l3.2 -44 a3 3 0 0 1 3 -2.8z"
        fill="url(#bag)" filter="url(#sh)"/>
  <g fill="#1f78ea"><circle cx="50" cy="58" r="3.4"/><circle cx="78" cy="58" r="3.4"/></g>
  <path d="M50 58 v4 a14 14 0 0 0 28 0 v-4" fill="none" stroke="#1f78ea" stroke-width="4.5" stroke-linecap="round"/></svg>"""

NOTE_SYMBOLIC = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><g fill="INK">
  <path d="M5.5 3.6 L13 2 V4 L5.5 5.6 Z"/><rect x="5.5" y="4" width="1.3" height="7"/><rect x="11.7" y="2.6" width="1.3" height="7"/>
  <ellipse cx="4.6" cy="11.4" rx="2.1" ry="1.6"/><ellipse cx="10.8" cy="10" rx="2.1" ry="1.6"/></g></svg>"""

APP_ICONS = {
    "halcyon-music": MUSIC_SVG,
    "org.gnome.Geary": MAIL_SVG,
    "org.gnome.Calendar": calendar_svg(False),
    "halcyon-calendar-blank": calendar_svg(True),
    "org.gnome.Contacts": CONTACTS_SVG,
    "org.gnome.Shotwell": PHOTOS_SVG,
    "halcyon-settings": SETTINGS_SVG,
    "halcyon-apps": APPS_SVG,
    "halcyon-dms": DMS_SVG,
    "halcyon-horizon": HORIZON_SVG,
    "halcyon-sysinfo": SYSINFO_SVG,
    "halcyon-script-editor": SCRIPT_SVG,
    "halcyon-audio": AUDIO_SVG,
    "halcyon-store": STORE_SVG,
}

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
        with open(path(icons, f"{d}/halcyon-notification-center-symbolic.svg"), "w") as f:
            f.write(NOTIFICATION_CENTER_SVG.replace("INK", "#2e3436"))
    # No fixed-size PNGs: GTK would pick one and stretch it on a scaled (HiDPI) screen.
    # Small icon themes layered on elementary: they hold the menu-bar glyphs, dark for the
    # light appearance and white for dark, so switching appearance swaps them automatically.
    for theme, ink, base in (("Halcyon", "#1a1a1a", "elementary-xfce"), ("Halcyon-Dark", "#f2f2f2", "elementary-xfce-dark")):
        root = os.path.join(ROOT, "usr/share/icons", theme)
        with open(path(root, "index.theme"), "w") as f:
            f.write(f"""[Icon Theme]
Name={theme}
Comment=Halcyon menu bar icons on top of {base}
Inherits={base},Adwaita,hicolor
Directories=scalable/apps,scalable/places

[scalable/apps]
Size=16
MinSize=8
MaxSize=512
Type=Scalable
Context=Applications

[scalable/places]
Size=64
MinSize=8
MaxSize=512
Type=Scalable
Context=Places
""")
        for glyph, names in FOLDER_ICONS.items():
            svg = folder_svg(glyph)
            for name in names:
                with open(path(root, f"scalable/places/{name}.svg"), "w") as f:
                    f.write(svg)
        with open(path(root, "scalable/apps/halcyon-logo-symbolic.svg"), "w") as f:
            f.write(logo_svg(ink))
        with open(path(root, "scalable/apps/halcyon-control-center-symbolic.svg"), "w") as f:
            f.write(CONTROL_CENTER_SVG.replace("#2e3436", ink).replace('fill="#fff"', 'fill="' + ("#ffffff" if ink != "#f2f2f2" else "#2b2b2b") + '"'))
        with open(path(root, "scalable/apps/halcyon-search-symbolic.svg"), "w") as f:
            f.write(SEARCH_SVG.replace("INK", ink))
        with open(path(root, "scalable/apps/halcyon-notification-center-symbolic.svg"), "w") as f:
            f.write(NOTIFICATION_CENTER_SVG.replace("INK", ink))
        # off = outline only; none = on but not connected (all faint); 0-3 = signal strength
        for name, level in (("off", None), ("none", -1), ("0", 0), ("1", 1), ("2", 2), ("3", 3)):
            with open(path(root, f"scalable/apps/halcyon-wifi-{name}-symbolic.svg"), "w") as f:
                f.write(wifi_svg(level, ink))
        with open(path(root, "scalable/apps/halcyon-lock-symbolic.svg"), "w") as f:
            f.write(LOCK_SVG.replace("INK", ink))
        with open(path(root, "scalable/apps/halcyon-music-note-symbolic.svg"), "w") as f:
            f.write(NOTE_SYMBOLIC.replace("INK", ink))
        for name, svg in APP_ICONS.items():
            with open(path(root, f"scalable/apps/{name}.svg"), "w") as f:
                f.write(svg)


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


WALLPAPERS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wallpapers")


WAVE_PALETTES = {
    # (top of sky, bottom of sky), then the bands from back to front, each (top colour, bottom colour)
    "day": (("#3d7bd9", "#a9c8f5"), [("#7fa6ef", "#4f6fd8"), ("#8a6fe0", "#5a4cc7"),
                                     ("#e98bb8", "#b45fbf"), ("#ffb37a", "#f0708a"), ("#ffd29a", "#ff9a6b")]),
    "night": (("#0b1230", "#26316b"), [("#2c3f8f", "#1a2766"), ("#3e2f86", "#241d5e"),
                                       ("#6a2f78", "#3d1f5c"), ("#a2456e", "#5b2556"), ("#d0706e", "#7a3352")]),
}


def wave_wallpaper(kind, w=3840, h=2160, seed=7):
    """Original abstract art: soft overlapping waves of colour, lit from above (the default)."""
    rnd = random.Random(seed)
    sky, bands = WAVE_PALETTES[kind]
    top, bottom = hexrgb(sky[0])[:3], hexrgb(sky[1])[:3]
    col = Image.new("RGB", (1, h))
    for y in range(h):
        col.putpixel((0, y), lerp(top, bottom, y / (h - 1)))
    img = col.resize((w, h)).convert("RGBA")
    n = len(bands)
    for i, (c1, c2) in enumerate(bands):
        base = h * (0.42 + 0.11 * i)
        amp = h * (0.10 - 0.012 * i)
        f1, f2 = rnd.uniform(0.6, 1.1), rnd.uniform(1.4, 2.2)
        p1, p2 = rnd.uniform(0, math.tau), rnd.uniform(0, math.tau)
        pts = [(x, base + amp * math.sin(f1 * math.tau * x / w + p1) + amp * 0.35 * math.sin(f2 * math.tau * x / w + p2))
               for x in range(0, w + 16, 16)]
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).polygon(pts + [(w, h), (0, h)], fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(h * 0.004))
        a, b = hexrgb(c1)[:3], hexrgb(c2)[:3]
        g = Image.new("RGB", (1, h))
        y0 = int(min(p[1] for p in pts))
        for y in range(h):
            g.putpixel((0, y), lerp(a, b, max(0.0, min(1.0, (y - y0) / max(1, h - y0)))))
        layer = g.resize((w, h)).convert("RGBA")
        # a soft shadow above each band separates it from the one behind
        shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        shadow.putalpha(mask.point(lambda v: v * 0.22).filter(ImageFilter.GaussianBlur(h * 0.02)))
        img.alpha_composite(shadow, (0, -int(h * 0.006)))
        layer.putalpha(mask)
        img.alpha_composite(layer)
    return img.convert("RGB")


def write_wallpapers():
    """The drawn waves are the defaults; the Half Dome photos and drawn ridges stay as choices."""
    for kind, name in (("day", "waves"), ("night", "waves-night")):
        wave_wallpaper(kind).save(path(ROOT, f"usr/share/backgrounds/halcyon/{name}.jpg"), quality=92)
    for kind, name in (("day", "ridge-day"), ("night", "ridge-night")):
        wallpaper(kind).save(path(ROOT, f"usr/share/backgrounds/halcyon/{name}.jpg"), quality=90)
    for name in ("half-dome.jpg", "half-dome-night.jpg", "CREDITS"):
        shutil.copyfile(os.path.join(WALLPAPERS, name), path(ROOT, f"usr/share/backgrounds/halcyon/{name}"))
    return Image.open(os.path.join(WALLPAPERS, "half-dome-night.jpg")).convert("RGB")  # reused for boot art


# ---------------------------------------------------------------- window decorations (xfwm4)

TITLE_H = 28
RADIUS = 10
BTN_W = 20
DOT = 12

XFWM_STYLES = {
    "Halcyon": {
        # Big Sur: flat title bars, a hairline under them, no shine
        "active": ((232, 232, 232), (232, 232, 232)), "inactive": ((246, 246, 246), (246, 246, 246)),
        "outline": (0, 0, 0, 46), "outline_inactive": (0, 0, 0, 30), "sep": (0, 0, 0, 26),
        "highlight": (255, 255, 255, 0), "dot_inactive": (221, 221, 221),
        "text": "#4d4d4d", "text_inactive": "#b2b2b2",
    },
    "Halcyon-Dark": {
        "active": ((58, 58, 60), (58, 58, 60)), "inactive": ((44, 44, 46), (44, 44, 46)),
        "outline": (0, 0, 0, 170), "outline_inactive": (0, 0, 0, 140), "sep": (0, 0, 0, 110),
        "highlight": (255, 255, 255, 18), "dot_inactive": (82, 82, 86),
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
    # The edge lines are blended ONTO the title bar, never written as see-through pixels: a
    # translucent edge lets the wallpaper show through as a seam, so the title bar looks narrower
    # than the window and detached from it.
    img = grad.copy()
    lines = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lines)
    d.rounded_rectangle([S, S, W - 1 - S, H + RADIUS * S * 2], radius=RADIUS * S - S, outline=style["highlight"], width=S)
    d.rounded_rectangle(box, radius=RADIUS * S, outline=outline, width=S)
    d.rectangle([0, H - S, W, H], fill=style["sep"])
    img.alpha_composite(lines)
    img.putalpha(mask)
    return img.resize((width, TITLE_H), Image.LANCZOS)


def solid(color, under):
    """A translucent frame colour as the solid colour it looks like over the window."""
    r, g, b, a = color
    t = a / 255
    return tuple(round(u * (1 - t) + c * t) for u, c in zip(under, (r, g, b))) + (255,)


def draw_button(bg_column, color, glyph, kind):
    """Draw the light on its own layer, then place it on the exact 1x title background,
    so the title bar's edge lines stay pixel-crisp behind the buttons."""
    W, H = BTN_W * S, TITLE_H * S
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    cx, cy, r = W / 2, H / 2, DOT * S / 2
    ring = tuple(max(0, int(c * 0.82)) for c in color)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color + (255,), outline=ring + (255,), width=max(1, S * DOT // 24))
    sheen = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sheen).ellipse([cx - r * 0.8, cy - r * 0.95, cx + r * 0.8, cy + r * 0.1], fill=(255, 255, 255, 34))
    layer.alpha_composite(sheen)
    if glyph:
        g = (60, 20, 10, 165) if kind != "maximize" else (10, 60, 20, 165)
        k = DOT / 12  # 2 for the 2x (-xhdpi) theme
        lw, a = round(1.3 * S * k), 2.6 * S * k
        if kind == "close":
            d.line([cx - a, cy - a, cx + a, cy + a], fill=g, width=lw)
            d.line([cx - a, cy + a, cx + a, cy - a], fill=g, width=lw)
        elif kind == "hide":
            d.line([cx - a - S * 0.4 * k, cy, cx + a + S * 0.4 * k, cy], fill=g, width=lw)
        else:
            d.line([cx - a, cy, cx + a, cy], fill=g, width=lw)
            d.line([cx, cy - a, cx, cy + a], fill=g, width=lw)
    img = bg_column.convert("RGBA").resize((BTN_W, TITLE_H), Image.NEAREST)
    img.alpha_composite(layer.resize((BTN_W, TITLE_H), Image.LANCZOS))
    return img


def write_xfwm4():
    """Write each frame theme at 1x, and a "-xhdpi" copy at 2x that xfwm4 picks by itself when
    the screen is scaled 2x, so title bars and buttons stay sharp on 4K displays."""
    global TITLE_H, RADIUS, BTN_W, DOT
    base = TITLE_H, RADIUS, BTN_W, DOT
    for k, suffix in ((1, ""), (2, "-xhdpi")):
        TITLE_H, RADIUS, BTN_W, DOT = (v * k for v in base)
        write_xfwm4_at(k, suffix)
    TITLE_H, RADIUS, BTN_W, DOT = base


def write_xfwm4_at(k, suffix):
    for name, st in XFWM_STYLES.items():
        out = os.path.join(ROOT, "usr/share/themes", name + suffix, "xfwm4")
        os.makedirs(out, exist_ok=True)
        for state in ("active", "inactive"):
            t = title_template(st, state)
            w = t.width
            t.crop((0, 0, RADIUS, TITLE_H)).save(f"{out}/top-left-{state}.png")
            t.crop((w - RADIUS, 0, w, TITLE_H)).save(f"{out}/top-right-{state}.png")
            mid = t.crop((RADIUS, 0, RADIUS + 8 * k, TITLE_H))
            for i in range(1, 6):
                mid.save(f"{out}/title-{i}-{state}.png")
            line = solid(st["outline" if state == "active" else "outline_inactive"], st[state][1])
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
button_offset={8 * k}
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

    names, fonts = {}, {}
    src = FONT or find_font("DejaVuSans.ttf")
    for size in (14, 18):
        fn = os.path.join(out, f"halcyon-{size}.pf2")
        subprocess.run(["grub-mkfont", "-s", str(size), "-o", fn, src], check=True)
        names[size] = pf2_name(fn)
        fonts[size] = fn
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
    return fonts


def drive_icon(size=96, badge=None):
    """A plain internal drive, drawn here: a silver slab with a status light. badge: a picture
    to put on its face (the Halcyon logo for Halcyon's own entries)."""
    W = size * S
    im = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = int(W * 0.06), int(W * 0.30), int(W * 0.94), int(W * 0.74)
    d.rounded_rectangle([x0, y0 + 3 * S, x1, y1 + 3 * S], radius=int(W * 0.07), fill=(0, 0, 0, 70))  # shadow
    body = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    grad = Image.new("RGBA", (1, y1 - y0), (0, 0, 0, 0))
    for y in range(y1 - y0):
        grad.putpixel((0, y), lerp(hexrgb("#f4f4f6"), hexrgb("#a9adb4"), y / (y1 - y0)))
    body.paste(grad.resize((x1 - x0, y1 - y0)), (x0, y0))
    mask = Image.new("L", (W, W), 0)
    ImageDraw.Draw(mask).rounded_rectangle([x0, y0, x1, y1], radius=int(W * 0.07), fill=255)
    im.paste(body, (0, 0), mask)
    d.rounded_rectangle([x0, y0, x1, y1], radius=int(W * 0.07), outline=(110, 114, 122, 255), width=S * 2)
    seam = y0 + int((y1 - y0) * 0.72)
    d.line([x0 + 4 * S, seam, x1 - 4 * S, seam], fill=(120, 124, 132, 160), width=S)
    r = int(W * 0.022)
    cx, cy = x1 - int(W * 0.09), seam + (y1 - seam) // 2
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(92, 214, 110, 255))
    im = im.resize((size, size), Image.LANCZOS)
    if badge is not None:
        b = badge.resize((int(size * 0.30), int(size * 0.30)), Image.LANCZOS)
        im.alpha_composite(b, ((size - b.width) // 2, int(size * 0.33)))
    return im


def write_startup_manager(night, logo, fonts):
    """The boot menu of an installed Halcyon, in the style of a Mac's Startup Manager: a drive
    icon for each system it can start (Halcyon, and anything else os-prober finds, such as
    another Linux or Windows). /etc/default/grub.d/halcyon.cfg points GRUB at it."""
    theme = os.path.join(ROOT, "usr/share/grub/themes/halcyon")
    icons = os.path.join(theme, "icons")
    os.makedirs(icons, exist_ok=True)
    bg = night.resize((1920, 1200), Image.LANCZOS).convert("RGBA")
    bg = Image.alpha_composite(bg, Image.new("RGBA", bg.size, (0, 0, 0, 140))).convert("RGB")
    bg.save(f"{theme}/background.png")
    for part in ("select_w.png", "select_e.png", "select_c.png"):
        shutil.copy(os.path.join(OUT, "grub/theme", part), theme)
    for size, fn in fonts.items():
        shutil.copy(fn, theme)
    plain = drive_icon()
    plain.save(f"{icons}/os.png")
    for cls in ("gnu-linux", "linux", "windows", "debian", "ubuntu", "osx", "unknown"):
        shutil.copy(f"{icons}/os.png", f"{icons}/{cls}.png")
    drive_icon(badge=logo).save(f"{icons}/halcyon.png")
    # Recovery: the Halcyon drive with a small orange ring (a life preserver) in the corner.
    rec = drive_icon(badge=logo)
    ring = Image.new("RGBA", (40 * S, 40 * S), (0, 0, 0, 0))
    rd = ImageDraw.Draw(ring)
    rd.ellipse([2 * S, 2 * S, 38 * S, 38 * S], fill=(245, 130, 40, 255))
    rd.ellipse([12 * S, 12 * S, 28 * S, 28 * S], fill=(0, 0, 0, 0))
    for a in (45, 135, 225, 315):
        ax, ay = 20 * S + 13 * S * math.cos(math.radians(a)), 20 * S + 13 * S * math.sin(math.radians(a))
        rd.ellipse([ax - 4 * S, ay - 4 * S, ax + 4 * S, ay + 4 * S], fill=(255, 255, 255, 255))
    rec.alpha_composite(ring.resize((40, 40), Image.LANCZOS), (54, 52))
    rec.save(f"{icons}/halcyon-recovery.png")
    names = {size: pf2_name(fn) for size, fn in fonts.items()}
    with open(f"{theme}/theme.txt", "w") as f:
        f.write(f"""# Halcyon Startup Manager (generated by assets/generate.py)
title-text: ""
desktop-image: "background.png"
desktop-color: "#14161c"
terminal-font: "GNU Unifont Regular 16"

+ boot_menu {{
  left = 22%
  width = 56%
  top = 24%
  height = 58%
  item_font = "{names[18]}"
  item_color = "#c9cddb"
  selected_item_color = "#ffffff"
  icon_width = 72
  icon_height = 72
  item_icon_space = 18
  item_height = 84
  item_padding = 12
  item_spacing = 10
  selected_item_pixmap_style = "select_*.png"
  scrollbar = false
}}

+ label {{
  top = 86%
  left = 0
  width = 100%
  align = "center"
  text = "Choose a system with the arrow keys and press Return"
  color = "#8a90a8"
  font = "{names[14]}"
}}

+ label {{
  top = 90%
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
    logo.resize((256, 256), Image.LANCZOS).save(f"{out}/logo.png")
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


# Default user pictures (Settings > Users & Groups, the login window): original flat art on soft
# gradients, cropped to a circle where they're shown.
def _pic(c1, c2, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256"><defs><linearGradient id="g" '
            f'x1="0" y1="0" x2="0.3" y2="1"><stop offset="0" stop-color="{c1}"/><stop offset="1" '
            f'stop-color="{c2}"/></linearGradient></defs><rect width="256" height="256" fill="url(#g)"/>{body}</svg>')


USER_PICTURES = {
    "sunrise": _pic("#ffb35c", "#f0607a",
                    '<path d="M48 168h160" stroke="#fff" stroke-width="10" stroke-linecap="round"/>'
                    '<path d="M84 160a44 44 0 0 1 88 0z" fill="#fff"/>'
                    + "".join(f'<path d="M128 104v-22" stroke="#fff" stroke-width="9" stroke-linecap="round" '
                              f'transform="rotate({a} 128 160)"/>' for a in (-60, -30, 0, 30, 60))
                    + '<path d="M78 194h100M100 216h56" stroke="#fff" stroke-opacity=".7" stroke-width="9" stroke-linecap="round"/>'),
    "wave": _pic("#43d6c8", "#1f7fc4",
                 '<path d="M30 170c30-10 44-70 98-70 40 0 58 30 46 52-8 14-28 14-34 2 18 2 22-22 2-26-34-6-50 40-30 '
                 '62 26 28 86 18 114-20v58H30z" fill="#fff"/>'),
    "leaf": _pic("#9be070", "#2f9e57",
                 '<path d="M70 190c-8-70 40-120 126-124 0 90-50 136-120 128" fill="#fff"/>'
                 '<path d="M70 192c30-40 60-70 96-96" stroke="#3aa564" stroke-width="7" stroke-linecap="round" fill="none"/>'),
    "mountains": _pic("#8fb4ff", "#5b4aa8",
                      '<circle cx="178" cy="80" r="20" fill="#fff" fill-opacity=".9"/>'
                      '<path d="M0 200l70-92 44 54 36-40 106 112H0z" fill="#fff" fill-opacity=".55"/>'
                      '<path d="M0 230l92-96 60 70 34-30 70 86H0z" fill="#fff"/>'),
    "moon": _pic("#2b3a74", "#101733",
                 '<path d="M150 64a70 70 0 1 0 50 112 58 58 0 1 1-50-112z" fill="#f6e7a8"/>'
                 '<g fill="#fff"><circle cx="70" cy="70" r="4"/><circle cx="96" cy="44" r="3"/>'
                 '<circle cx="198" cy="58" r="3.5"/><circle cx="60" cy="140" r="2.5"/></g>'),
    "flower": _pic("#ffa7c8", "#e2588f",
                   "".join(f'<ellipse cx="128" cy="86" rx="24" ry="40" fill="#fff" transform="rotate({a} 128 128)"/>'
                           for a in range(0, 360, 60))
                   + '<circle cx="128" cy="128" r="22" fill="#ffd34d"/>'),
    "plane": _pic("#8fd6ff", "#3f8fe6",
                  '<path d="M44 128l168-70-50 150-34-52z" fill="#fff"/><path d="M128 156l84-98-112 84z" fill="#dbeeff"/>'
                  '<path d="M128 156v40l20-28z" fill="#cfe6ff"/>'),
    "snowflake": _pic("#cfeeff", "#6fb6ea",
                      '<g stroke="#fff" stroke-width="12" stroke-linecap="round" fill="none">'
                      + "".join(f'<g transform="rotate({a} 128 128)"><path d="M128 52v152"/>'
                                f'<path d="M128 78l-18-18M128 78l18-18M128 178l-18 18M128 178l18 18"/></g>'
                                for a in (0, 60, 120)) + '</g>'),
    "cactus": _pic("#ffe2a8", "#f3b162",
                   '<path d="M112 210V84a16 16 0 0 1 32 0v126z" fill="#3fa267"/>'
                   '<path d="M112 160H90a14 14 0 0 1-14-14v-32a10 10 0 0 1 20 0v26h16zM144 140h22v-30a10 10 0 0 1 20 0v38'
                   'a12 12 0 0 1-12 12h-30z" fill="#3fa267"/><rect x="84" y="206" width="88" height="20" rx="6" fill="#c86b3c"/>'),
    "planet": _pic("#b99cff", "#5a3fb8",
                   '<circle cx="128" cy="128" r="52" fill="#fff"/>'
                   '<ellipse cx="128" cy="128" rx="96" ry="26" fill="none" stroke="#ffe08a" stroke-width="10" '
                   'transform="rotate(-18 128 128)"/>'
                   '<path d="M76 128a52 52 0 0 0 104 0" fill="#fff"/>'),
    "bolt": _pic("#ffe066", "#ff9a3d", '<path d="M142 40L70 146h48l-10 70 76-110h-50z" fill="#fff"/>'),
    "paw": _pic("#e9b88a", "#a8683f",
                '<g fill="#fff"><ellipse cx="128" cy="160" rx="42" ry="36"/><ellipse cx="78" cy="112" rx="16" ry="21"/>'
                '<ellipse cx="108" cy="84" rx="16" ry="22"/><ellipse cx="148" cy="84" rx="16" ry="22"/>'
                '<ellipse cx="178" cy="112" rx="16" ry="21"/></g>'),
}


def write_user_pictures():
    for name, svg in USER_PICTURES.items():
        render_svg(svg, 256, path(ROOT, "usr/share/halcyon/user-pictures", name + ".png"))


def main():
    os.makedirs(ROOT, exist_ok=True)
    write_user_pictures()
    write_icons()
    tmp = os.path.join(OUT, "tmp")
    os.makedirs(tmp, exist_ok=True)
    logo = render_svg(logo_svg(), 512, f"{tmp}/logo.png")
    logo_white = render_svg(logo_svg("#ffffff"), 512, f"{tmp}/logo-white.png")
    night = write_wallpapers()
    day = Image.open(os.path.join(WALLPAPERS, "half-dome.jpg")).convert("RGB")
    write_xfwm4()
    write_plymouth(logo_white)
    fonts = write_grub(night, logo_white)
    write_startup_manager(night, logo, fonts)
    write_calamares(day, logo)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import sounds
    sounds.write_theme(ROOT)
    print("artwork and sounds generated in", OUT)


if __name__ == "__main__":
    main()
