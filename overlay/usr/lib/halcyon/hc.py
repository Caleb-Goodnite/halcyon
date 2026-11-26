"""Shared helpers for Halcyon's small desktop apps (GTK 3, architecture independent)."""
import json
import os
import shutil
import subprocess

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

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


def make_translucent(window):
    """Let a window be partly see-through so the compositor can blur behind it."""
    screen = window.get_screen()
    visual = screen.get_rgba_visual()
    if visual is not None and screen.is_composited():
        window.set_visual(visual)
        window.set_app_paintable(True)


def pointer_monitor_geometry():
    display = Gdk.Display.get_default()
    seat = display.get_default_seat()
    _, x, y = seat.get_pointer().get_position()
    return display.get_monitor_at_point(x, y).get_geometry()


# ---------------------------------------------------------------- privacy probes

def _pw_nodes():
    try:
        data = json.loads(run("pw-dump", timeout=3) or "[]")
    except ValueError:
        return []
    return [o for o in data if o.get("type") == "PipeWire:Interface:Node"]


IGNORED_AUDIO_APPS = {"org.PulseAudio.pavucontrol", "pavucontrol", "xfce4-pulseaudio-plugin"}


def microphone_users():
    """Apps currently recording audio from an input device."""
    users = set()
    for node in _pw_nodes():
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


def camera_users():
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
    for node in _pw_nodes():
        info = node.get("info", {})
        props = info.get("props", {})
        if props.get("media.class") == "Stream/Input/Video" and info.get("state") == "running":
            users.add(props.get("application.name") or "Unknown app")
    return sorted(users)


# ---------------------------------------------------------------- Low Power Mode

LOW_POWER_STATE = "/run/halcyon/power-mode"


def low_power_on():
    return read(LOW_POWER_STATE) == "power-saver"


def set_low_power(on, reason="manual"):
    """Switch TLP to its power-saver profile (or back to automatic) and drop visual effects.

    The root helper is allowed for the signed-in user without a password by a polkit
    policy that only covers this one helper (see org.halcyon.power-mode.policy)."""
    ok("pkexec", "/usr/lib/halcyon/power-mode", "power-saver" if on else "auto")
    os.makedirs(CONFIG, exist_ok=True)
    marker = os.path.join(CONFIG, "low-power-auto")
    if on and reason == "auto":
        open(marker, "w").close()
    elif os.path.exists(marker):
        os.remove(marker)
    spawn("halcyon-compositor", "--restart")
    if have("gsettings"):
        spawn("gsettings", "set", "net.launchpad.plank.dock.settings:/net/launchpad/plank/docks/dock1/",
              "zoom-enabled", "false" if on else "true")
