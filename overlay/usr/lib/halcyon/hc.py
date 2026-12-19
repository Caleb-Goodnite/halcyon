"""Shared helpers for Halcyon's small desktop apps (GTK 3, architecture independent)."""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time
import traceback

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

CONFIG = os.path.join(os.path.expanduser("~"), ".config", "halcyon")


def run(*cmd, timeout=4):
    """Run a command and return its stdout ("" on any failure)."""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def ok(*cmd, timeout=8):
    try:
        return subprocess.run(cmd, capture_output=True, timeout=timeout).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def spawn(*cmd):
    try:
        subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def have(cmd):
    return shutil.which(cmd) is not None


def play_sound(event_id, description=None):
    """Play a system sound by its freedesktop event ID ("trash-empty", "screen-capture", ...),
    unless sound effects are turned off in Settings > Sound."""
    settings = Gtk.Settings.get_default()
    if settings is not None and not settings.props.gtk_enable_event_sounds:
        return
    if have("canberra-gtk-play"):
        spawn("canberra-gtk-play", "-i", event_id, "-d", description or event_id)


def read(path, default=""):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return default


def appearance():
    return "dark" if read(os.path.join(CONFIG, "appearance")) == "dark" else "light"


def label(text, css=None, xalign=0.0, wrap=False, markup=False):
    lbl = Gtk.Label()
    if markup:
        lbl.set_markup(text)
    else:
        lbl.set_text(text)
    lbl.set_xalign(xalign)
    if wrap:
        lbl.set_line_wrap(True)
        lbl.set_max_width_chars(60)
    for c in (css or "").split():
        lbl.get_style_context().add_class(c)
    return lbl


def add_class(widget, *classes):
    for c in classes:
        widget.get_style_context().add_class(c)
    return widget


def titlebar(window, title=None):
    """Give a window one unified bar for its title, traffic lights and toolbar controls (like
    classic macOS apps), instead of a window-manager title bar stacked on top of a toolbar.
    Returns the Gtk.HeaderBar so callers can pack buttons into it."""
    bar = Gtk.HeaderBar()
    bar.set_show_close_button(True)
    bar.set_decoration_layout("close,minimize,maximize:")
    if title is not None:
        bar.set_title(title)
    window.set_titlebar(bar)
    return bar


def alert(title, text="", buttons=("OK",), default=None, icon=None, gicon=None, parent=None, on_response=None,
          extra=None):
    """A Mac-style alert: the app's icon on the left, a bold message, smaller explanatory text,
    and buttons on the right with the default one in blue (Return picks it, Esc picks the first).

    Without on_response it runs modally and returns the label of the button chosen (None if
    closed). With on_response(label) it returns the dialog right away."""
    dlg = Gtk.Dialog(transient_for=parent, modal=parent is not None, title="")
    dlg.set_resizable(False)
    dlg.set_position(Gtk.WindowPosition.CENTER_ON_PARENT if parent else Gtk.WindowPosition.CENTER)
    dlg.set_keep_above(parent is None)
    add_class(dlg, "hc-alert")
    box = Gtk.Box(spacing=18)
    box.set_border_width(18)
    if gicon is not None:
        img = Gtk.Image.new_from_gicon(gicon, Gtk.IconSize.DIALOG)
    else:
        img = Gtk.Image.new_from_icon_name(icon or "dialog-information", Gtk.IconSize.DIALOG)
    img.set_pixel_size(64)
    img.set_valign(Gtk.Align.START)
    box.pack_start(img, False, False, 0)
    col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    head = label(title, "hc-alert-title", wrap=True)
    head.set_max_width_chars(46)
    col.pack_start(head, False, False, 0)
    if text:
        body = label(text, "hc-alert-text", wrap=True)
        body.set_max_width_chars(52)
        col.pack_start(body, False, False, 0)
    if extra is not None:
        col.pack_start(extra, False, False, 4)
    box.pack_start(col, True, True, 0)
    dlg.get_content_area().pack_start(box, True, True, 0)
    for i, b in enumerate(buttons):
        w = dlg.add_button(b, i)
        if b == default:
            add_class(w, "suggested-action")
            dlg.set_default_response(i)
            w.grab_default()
    dlg.get_action_area().set_border_width(10)
    dlg.show_all()

    def pick(response):
        return buttons[response] if isinstance(response, int) and 0 <= response < len(buttons) else None
    def detach():
        # The caller's extra widgets (entries, choosers) are read after the alert closes, so take
        # them out before the dialog is destroyed.
        if extra is not None and extra.get_parent() is not None:
            extra.get_parent().remove(extra)
    if on_response is not None:
        dlg.connect("response", lambda d, r: (detach(), d.destroy(), on_response(pick(r))))
        return dlg
    r = dlg.run()
    detach()
    dlg.destroy()
    return pick(r)


# ---------------------------------------------------------------- crashes

def crash_folder():
    return os.path.join(GLib.get_user_runtime_dir(), "halcyon", "crashes")


def report_crash(desktop_id, details):
    """Leave a crash note for the session's crash reporter (halcyon-agent), the same kind the
    kernel-side handler writes for native crashes, so a Python app that dies gets the usual
    "<App> quit unexpectedly." alert with Reopen."""
    info = None
    try:
        info = Gio.DesktopAppInfo.new(desktop_id + ".desktop")
    except TypeError:
        pass
    now = int(time.time())
    note = {"pid": os.getpid(), "uid": os.getuid(), "signal": 0, "signal_name": "Python error", "time": now,
            "comm": os.path.basename(sys.argv[0]), "exe": os.path.realpath(sys.argv[0]), "cmdline": sys.argv[:16],
            "desktop_file": info.get_filename() if info else "", "traceback": details}
    folder = crash_folder()
    try:
        os.makedirs(folder, mode=0o700, exist_ok=True)
        name = f"{now}-{os.getpid()}.json"
        tmp = os.path.join(folder, "." + name)
        with open(tmp, "w") as f:
            json.dump(note, f)
        os.rename(tmp, os.path.join(folder, name))
    except OSError:
        pass
    log = os.path.join(GLib.get_user_cache_dir(), "halcyon", "logs", desktop_id + ".log")
    try:
        os.makedirs(os.path.dirname(log), exist_ok=True)
        with open(log, "a") as f:
            f.write(time.strftime("\n--- %Y-%m-%d %H:%M:%S\n") + details)
    except OSError:
        pass


def main(run, desktop_id):
    """Run an app (usually App().run) and turn an uncaught error into a crash report instead
    of a silent disappearance. Returns the exit status for sys.exit()."""
    try:
        return run()
    except KeyboardInterrupt:
        return 130
    except Exception:  # noqa: BLE001 - reporting anything that escapes is the point
        details = traceback.format_exc()
        sys.stderr.write(details)
        report_crash(desktop_id, details)
        return 1


def make_translucent(window):
    """Let a window be partly see-through so the compositor can blur behind it."""
    screen = window.get_screen()
    visual = screen.get_rgba_visual()
    if visual is not None and screen.is_composited():
        window.set_visual(visual)
        window.set_app_paintable(True)


def blurred_pixbuf(path, width, height):
    """A picture scaled to cover width x height and softly blurred (by scaling it down and back
    up a few times: fast, and good enough for a backdrop). None if it can't be read."""
    from gi.repository import GdkPixbuf
    try:
        pb = GdkPixbuf.Pixbuf.new_from_file(path)
    except GLib.Error:
        return None
    scale = max(width / pb.get_width(), height / pb.get_height())
    w, h = max(1, int(pb.get_width() * scale)), max(1, int(pb.get_height() * scale))
    pb = pb.scale_simple(w, h, GdkPixbuf.InterpType.BILINEAR).new_subpixbuf(
        (w - width) // 2, (h - height) // 2, width, height)
    for div in (4, 12, 36, 12, 4, 1):
        pb = pb.scale_simple(max(1, width // div), max(1, height // div), GdkPixbuf.InterpType.BILINEAR)
    return pb


def pointer_monitor_geometry():
    display = Gdk.Display.get_default()
    seat = display.get_default_seat()
    _, x, y = seat.get_pointer().get_position()
    return display.get_monitor_at_point(x, y).get_geometry()


# ---------------------------------------------------------------- hardware state

def wifi_state():
    on = run("nmcli", "radio", "wifi") == "enabled"
    ssid = ""
    for line in run("nmcli", "-t", "-f", "NAME,TYPE", "connection", "show", "--active").splitlines():
        name, _, kind = line.rpartition(":")
        if kind == "802-11-wireless":
            ssid = name.replace("\\:", ":")
    return on, ssid


def bluetooth_state():
    try:
        if not os.listdir("/sys/class/bluetooth"):
            return None
    except OSError:
        return None
    return "Powered: yes" in run("bluetoothctl", "show")


BACKLIGHT_DIR = "/sys/class/backlight"
BACKLIGHT_ORDER = {"firmware": 0, "platform": 1, "raw": 2}


def backlight_devices():
    """The screen's backlight controls, the one most likely to work first (as GNOME orders them).
    Many laptops list two, e.g. acpi_video0 and intel_backlight, and often only one of them works."""
    try:
        names = os.listdir(BACKLIGHT_DIR)
    except OSError:
        return []
    return sorted(names, key=lambda n: (BACKLIGHT_ORDER.get(read(os.path.join(BACKLIGHT_DIR, n, "type")), 3), n))


def set_backlight(percent):
    """Set every backlight control, so the one that drives this screen changes whichever it is.
    Writes the setting directly (allowed for the video group by 90-halcyon-backlight.rules) and
    otherwise asks systemd-logind, which lets the person at the computer set it without a password."""
    for name in backlight_devices():
        base = os.path.join(BACKLIGHT_DIR, name)
        try:
            top = int(read(os.path.join(base, "max_brightness"), "0"))
        except ValueError:
            continue
        if top <= 0:
            continue
        value = max(1, round(top * percent / 100))
        try:
            with open(os.path.join(base, "brightness"), "w") as f:
                f.write(str(value))
        except OSError:
            ok("busctl", "call", "org.freedesktop.login1", "/org/freedesktop/login1/session/auto",
               "org.freedesktop.login1.Session", "SetBrightness", "ssu", "backlight", name, str(value))


def backlight():
    devices = backlight_devices()
    if not devices:
        return None
    base = os.path.join(BACKLIGHT_DIR, devices[0])
    try:
        top = int(read(os.path.join(base, "max_brightness"), "0"))
        now = int(read(os.path.join(base, "brightness"), "0"))
    except ValueError:
        return None
    return round(100 * now / top) if top > 0 else None


def volume():
    out = run("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@")
    try:
        return min(1.0, float(out.split()[1])), "MUTED" in out
    except (IndexError, ValueError):
        return None, False


# ---------------------------------------------------------------- privacy probes

def _pw_nodes():
    try:
        data = json.loads(run("pw-dump", timeout=3) or "[]")
    except ValueError:
        return []
    return [o for o in data if o.get("type") == "PipeWire:Interface:Node"]


IGNORED_AUDIO_APPS = {"org.PulseAudio.pavucontrol", "pavucontrol", "xfce4-pulseaudio-plugin"}


def devices_maybe_in_use():
    """A cheap test (a few small files, no programs run) for whether a microphone or camera could
    be in use. False means certainly not, so a poller can skip the full scan and save battery.
    Bluetooth microphones don't show up here, so pollers still do a full scan now and then."""
    for path in glob.glob("/proc/asound/card*/pcm*c/sub*/status"):
        if "RUNNING" in read(path):
            return True
    for dev in glob.glob("/sys/class/video4linux/video*/device"):
        usb = os.path.dirname(os.path.realpath(dev))
        if read(os.path.join(usb, "power", "runtime_status"), "active") != "suspended":
            return True
    return False


def microphone_users(nodes=None):
    """Apps currently recording audio from an input device."""
    users = set()
    for node in _pw_nodes() if nodes is None else nodes:
        info = node.get("info", {})
        props = info.get("props", {})
        if props.get("media.class") != "Stream/Input/Audio" or info.get("state") != "running":
            continue
        if props.get("stream.capture.sink") or props.get("application.id") in IGNORED_AUDIO_APPS:
            continue
        name = props.get("application.name") or props.get("application.process.binary") or "Unknown app"
        if name in IGNORED_AUDIO_APPS:
            continue
        users.add(name)
    return sorted(users)


def camera_users(nodes=None):
    """Processes (owned by you) that have a camera device open."""
    users = set()
    for pid in filter(str.isdigit, os.listdir("/proc")):
        fd_dir = f"/proc/{pid}/fd"
        try:
            fds = os.listdir(fd_dir)
        except OSError:
            continue
        for fd in fds:
            try:
                if os.readlink(f"{fd_dir}/{fd}").startswith("/dev/video"):
                    users.add(read(f"/proc/{pid}/comm") or pid)
                    break
            except OSError:
                continue
    for node in _pw_nodes() if nodes is None else nodes:
        info = node.get("info", {})
        props = info.get("props", {})
        if props.get("media.class") == "Stream/Input/Video" and info.get("state") == "running":
            users.add(props.get("application.name") or "Unknown app")
    return sorted(users)


# ---------------------------------------------------------------- Low Power Mode

LOW_POWER_STATE = "/run/halcyon/power-mode"


LOW_POWER_PREF = os.path.join(CONFIG, "low-power-mode")


def low_power_pref():
    """When Low Power Mode is on: "never" (only at 20% battery), "always" or "battery" (whenever
    running on battery), like the Mac's Battery settings."""
    p = read(LOW_POWER_PREF)
    return p if p in ("always", "battery") else "never"


def set_low_power_pref(pref):
    os.makedirs(CONFIG, exist_ok=True)
    with open(LOW_POWER_PREF, "w") as f:
        f.write(pref + "\n")


def power_draw():
    """Watts the computer is using from its battery right now, or None (charging, or unknown)."""
    import glob
    for bat in sorted(glob.glob("/sys/class/power_supply/BAT*")):
        if read(os.path.join(bat, "status")) != "Discharging":
            continue
        try:
            uw = read(os.path.join(bat, "power_now"))
            if uw:
                return int(uw) / 1e6
            return int(read(os.path.join(bat, "current_now"))) * int(read(os.path.join(bat, "voltage_now"))) / 1e12
        except ValueError:
            continue
    return None


SCROLL_PROP = "libinput Scrolling Pixel Distance"
SCROLL_FILE = os.path.join(CONFIG, "scroll-distance")


def touchpads():
    """xinput ids of touchpads (devices with libinput's tapping and scroll-distance settings)."""
    ids = []
    for dev in run("xinput", "list", "--id-only").split():
        props = run("xinput", "list-props", dev)
        if SCROLL_PROP in props and "libinput Tapping Enabled (" in props:
            ids.append(dev)
    return ids


def scroll_distance():
    """Finger travel per scroll step (10 fast ... 50 slow): the person's choice, else the
    touchpad's current value, else Halcyon's default."""
    try:
        return max(10, min(50, int(read(SCROLL_FILE))))
    except (TypeError, ValueError):
        pass
    for dev in touchpads():
        m = re.search(re.escape(SCROLL_PROP) + r" \(\d+\):\s*(\d+)", run("xinput", "list-props", dev))
        if m:
            return int(m.group(1))
    return 30


def set_scroll_distance(value, save=True):
    value = max(10, min(50, int(value)))
    if save:
        os.makedirs(CONFIG, exist_ok=True)
        with open(SCROLL_FILE, "w") as f:
            f.write(f"{value}\n")
    for dev in touchpads():
        ok("xinput", "set-prop", dev, SCROLL_PROP, str(value))


def low_power_on():
    return read(LOW_POWER_STATE) == "power-saver"


def set_low_power(on, reason="manual"):
    """Switch TLP to its power-saver profile (or back to automatic). The look stays as it is, like
    on a Mac: changing picom's effects means rebuilding its whole picture, which made the desktop
    flash. Reduce Effects (Settings > General) is the switch for those.

    The root helper is allowed for the signed-in user without a password by a polkit
    policy that only covers this one helper (see org.halcyon.power-mode.policy)."""
    ok("pkexec", "/usr/lib/halcyon/power-mode", "power-saver" if on else "auto")
    os.makedirs(CONFIG, exist_ok=True)
    marker = os.path.join(CONFIG, "low-power-auto")
    if on and reason == "auto":
        open(marker, "w").close()
    elif os.path.exists(marker):
        os.remove(marker)

