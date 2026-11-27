"""halcyon: automate your computer from a Python script (Script Editor imports it for you).

    from halcyon import *
    notify("Hello", "This came from a script.")
    if alert("Turn on Dark Mode?", buttons=("No", "Yes")) == "Yes":
        dark_mode(True)

Every function works on its own; nothing needs setting up first. help(halcyon) or Script Editor's
Help > Scripting Library lists them all.
"""
import os
import subprocess
import sys
import time as _time

sys.path.insert(0, "/usr/lib/halcyon")
import hc  # noqa: E402

__all__ = ["notify", "alert", "ask", "choose", "open_app", "open_url", "open_file", "volume", "mute",
           "brightness", "dark_mode", "low_power", "wifi", "bluetooth", "battery", "clipboard", "screenshot",
           "windows", "activate", "keystroke", "type_text", "run", "wait", "apps"]


def _gtk():
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    return Gtk


def notify(title, text="", icon="dialog-information"):
    """Show a notification in the top-right corner."""
    subprocess.run(["notify-send", "-a", "Script", "-i", icon, str(title), str(text)])


def alert(message, text="", buttons=("OK",), default=None, icon="dialog-information"):
    """Show an alert and wait. Returns the label of the button clicked (None if closed)."""
    _gtk()
    return hc.alert(str(message), str(text), buttons=tuple(buttons), default=default or buttons[-1], icon=icon)


def ask(question, default="", secret=False):
    """Ask for a line of text. Returns what was typed, or None for Cancel."""
    Gtk = _gtk()
    entry = Gtk.Entry(text=str(default), visibility=not secret, activates_default=True)
    answer = hc.alert(str(question), "", buttons=("Cancel", "OK"), default="OK", icon="dialog-question", extra=entry)
    return entry.get_text() if answer == "OK" else None


def choose(prompt, items):
    """Pick one item from a list. Returns the item, or None for Cancel."""
    Gtk = _gtk()
    combo = Gtk.ComboBoxText()
    items = [str(i) for i in items]
    for i in items:
        combo.append_text(i)
    combo.set_active(0)
    answer = hc.alert(str(prompt), "", buttons=("Cancel", "Choose"), default="Choose", icon="dialog-question",
                      extra=combo)
    return combo.get_active_text() if answer == "Choose" else None


def apps():
    """Names of the apps you can open with open_app()."""
    from gi.repository import Gio
    return sorted({a.get_display_name() for a in Gio.AppInfo.get_all() if a.should_show()}, key=str.lower)


def open_app(name):
    """Open an app by its name, like open_app("Calculator"). Returns True if it was found."""
    from gi.repository import Gio
    want = str(name).lower()
    for a in Gio.AppInfo.get_all():
        if a.should_show() and want in ((a.get_display_name() or "").lower(), (a.get_name() or "").lower()):
            return a.launch([], None)
    return False


def open_url(url):
    """Open a web address in your browser."""
    subprocess.Popen(["xdg-open", str(url)], start_new_session=True)


def open_file(path):
    """Open a file or folder with its usual app."""
    subprocess.Popen(["xdg-open", os.path.expanduser(str(path))], start_new_session=True)


def volume(level=None):
    """Get the volume (0-100), or set it: volume(30)."""
    if level is not None:
        level = max(0, min(100, float(level)))
        hc.ok("wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", f"{level / 100:.2f}")
    v, _m = hc.volume()
    return None if v is None else round(v * 100)


def mute(on=None):
    """Is the sound muted? mute(True) or mute(False) to change it."""
    if on is not None:
        hc.ok("wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "1" if on else "0")
    return hc.volume()[1]


def brightness(level=None):
    """Get the screen brightness (0-100), or set it: brightness(70)."""
    if level is not None:
        hc.ok("brightnessctl", "-q", "-c", "backlight", "set", f"{max(1, min(100, int(level)))}%")
    return hc.backlight()


def dark_mode(on=None):
    """Is Dark Mode on? dark_mode(True) or dark_mode(False) to change it."""
    if on is not None and (hc.appearance() == "dark") != bool(on):
        hc.ok("halcyon-appearance", "dark" if on else "light")
    return hc.appearance() == "dark"


def low_power(on=None):
    """Is Low Power Mode on? low_power(True) or low_power(False) to change it."""
    if on is not None:
        hc.set_low_power(bool(on))
    return hc.low_power_on()


def wifi(on=None):
    """Is Wi-Fi on? wifi(True) or wifi(False) to change it. Returns (on, network name)."""
    if on is not None:
        hc.ok("nmcli", "radio", "wifi", "on" if on else "off")
    return hc.wifi_state()


def bluetooth(on=None):
    """Is Bluetooth on? bluetooth(True) or bluetooth(False) to change it."""
    if on is not None:
        if on:
            hc.ok("rfkill", "unblock", "bluetooth")
        hc.ok("bluetoothctl", "power", "on" if on else "off")
    return hc.bluetooth_state()


def battery():
    """(percent, charging) for the battery, or None on a computer without one."""
    try:
        import psutil
        b = psutil.sensors_battery()
    except ImportError:
        return None
    return (round(b.percent), bool(b.power_plugged)) if b else None


def clipboard():
    """The text on the clipboard (what you last copied)."""
    Gtk = _gtk()
    from gi.repository import Gdk
    return Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).wait_for_text() or ""


def screenshot(path=None):
    """Save a picture of the whole screen. Returns the file's path."""
    path = os.path.expanduser(path or f"~/Pictures/Screenshot {_time.strftime('%Y-%m-%d at %H.%M.%S')}.png")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    subprocess.run(["xfce4-screenshooter", "-f", "-s", path])
    return path


def windows():
    """Titles of the open windows."""
    out = hc.run("wmctrl", "-l")
    return [line.split(None, 3)[3] for line in out.splitlines() if len(line.split(None, 3)) == 4]


def activate(title):
    """Bring forward the window whose title contains this text."""
    return hc.ok("wmctrl", "-a", str(title))


def keystroke(*keys):
    """Press keys in the frontmost app: keystroke("ctrl+s"), keystroke("Return")."""
    return hc.ok("xdotool", "key", "--clearmodifiers", *[str(k) for k in keys])


def type_text(text):
    """Type text into the frontmost app, as if from the keyboard."""
    return hc.ok("xdotool", "type", "--delay", "12", "--", str(text))


def run(command):
    """Run a shell command and return what it printed."""
    return subprocess.run(command, shell=True, capture_output=True, text=True).stdout.rstrip("\n")


def wait(seconds):
    """Pause the script."""
    _time.sleep(float(seconds))

