"""Halcyon's system sounds, synthesized from scratch (no samples, nothing borrowed).

Writes a freedesktop.org sound theme ("Halcyon") of short WAV files named after the standard
event IDs, so GTK apps, the volume keys, notifications and Halcyon's own tools all find them
through libcanberra. Run on its own to listen to them:

    python3 assets/sounds.py /tmp/halcyon-sounds
"""
import math
import os
import random
import struct
import sys
import wave

SR = 44100


# ---------------------------------------------------------------- building blocks

def silence(seconds):
    return [0.0] * int(SR * seconds)


def mix(*tracks):
    """Add tracks together; each is (offset_seconds, samples)."""
    end = max(int(off * SR) + len(s) for off, s in tracks)
    out = [0.0] * end
    for off, s in tracks:
        o = int(off * SR)
        for i, v in enumerate(s):
            out[o + i] += v
    return out


def tone(freq, seconds, partials=((1, 1.0),), decay=0.5, attack=0.004, detune=0.0, gain=1.0):
    """A struck tone: a few partials, each fading faster the higher it is."""
    n = int(SR * seconds)
    out = [0.0] * n
    for ratio, amp in partials:
        f = freq * ratio * (1 + detune)
        tau = decay / (1 + 0.6 * (ratio - 1))
        w = 2 * math.pi * f / SR
        for i in range(n):
            t = i / SR
            env = min(1.0, t / attack) * math.exp(-t / tau)
            out[i] += amp * env * math.sin(w * i)
    return [v * gain for v in out]


def glass(freq, seconds, decay=0.45, gain=1.0):
    """Clear, slightly glassy bell: inharmonic partials like a small glass or a tuned bar."""
    return tone(freq, seconds, ((1, 1.0), (2.76, 0.32), (5.40, 0.10), (8.93, 0.03)), decay, 0.002, gain=gain)


def noise(seconds, seed):
    rnd = random.Random(seed)
    return [rnd.uniform(-1, 1) for _ in range(int(SR * seconds))]


def biquad(samples, kind, freq, q=0.707):
    """RBJ cookbook filter. freq may be a number or a function of time (seconds)."""
    out = []
    x1 = x2 = y1 = y2 = 0.0
    fixed = not callable(freq)
    coeffs = None
    for i, x in enumerate(samples):
        if coeffs is None or not fixed:
            f = freq if fixed else freq(i / SR)
            w0 = 2 * math.pi * max(20.0, min(f, SR * 0.45)) / SR
            alpha = math.sin(w0) / (2 * q)
            cw = math.cos(w0)
            if kind == "lowpass":
                b0, b1, b2 = (1 - cw) / 2, 1 - cw, (1 - cw) / 2
            elif kind == "highpass":
                b0, b1, b2 = (1 + cw) / 2, -(1 + cw), (1 + cw) / 2
            else:  # bandpass, constant peak gain
                b0, b1, b2 = alpha, 0.0, -alpha
            a0, a1, a2 = 1 + alpha, -2 * cw, 1 - alpha
            coeffs = (b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0)
        b0, b1, b2, a1, a2 = coeffs
        y = b0 * x + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        x2, x1, y2, y1 = x1, x, y1, y
        out.append(y)
    return out


def envelope(samples, fn):
    return [v * fn(i / SR) for i, v in enumerate(samples)]


def normalize(samples, peak_db=-3.0):
    peak = max(abs(v) for v in samples) or 1.0
    g = 10 ** (peak_db / 20) / peak
    out = [v * g for v in samples]
    # 3 ms fade-out so nothing ends on a click
    k = int(SR * 0.003)
    for i in range(1, min(k, len(out)) + 1):
        out[-i] *= i / k
    return out


def write_wav(path, samples):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1.0, min(1.0, v)) * 32767)) for v in samples))


# ---------------------------------------------------------------- the sounds

def alert():
    """The alert sound (errors, warnings, the terminal bell): a soft wooden-glass knock."""
    knock = glass(1180, 0.42, decay=0.11)
    body = tone(590, 0.42, ((1, 0.5), (2, 0.15)), decay=0.07, attack=0.001)
    tap = envelope(biquad(noise(0.02, 1), "bandpass", 2600, 1.2), lambda t: math.exp(-t / 0.004))
    return normalize(mix((0, knock), (0, body), (0, [v * 0.25 for v in tap])), -4)


def notification():
    """A two-note chime for notifications and messages."""
    return normalize(mix((0, glass(1046.5, 0.9, 0.38)), (0.085, glass(1568.0, 0.9, 0.42, 0.85))), -5)


def new_mail():
    """Three quick rising glass notes."""
    return normalize(mix((0, glass(1046.5, 0.8, 0.3)), (0.07, glass(1318.5, 0.8, 0.3, 0.9)),
                         (0.14, glass(1568.0, 0.9, 0.38, 0.85))), -5)


def sent_mail():
    """A whoosh: noise swept up through a band-pass filter."""
    d = 0.55
    sweep = biquad(noise(d, 2), "bandpass", lambda t: 350 * (8 ** (t / d)), 2.2)
    return normalize(envelope(sweep, lambda t: math.sin(math.pi * min(1, t / d)) ** 1.6), -6)


def trash():
    """Crumpling paper: a dense scatter of tiny filtered crackles that thins out."""
    rnd = random.Random(7)
    d = 0.62
    out = [0.0] * int(SR * d)
    t = 0.0
    while t < d:
        density = 1 - t / d
        n = int(SR * rnd.uniform(0.002, 0.007))
        burst = biquad(noise(n / SR, rnd.random()), "bandpass", rnd.uniform(1500, 5500), 1.6)
        amp = rnd.uniform(0.3, 1.0) * density
        o = int(t * SR)
        for i, v in enumerate(burst):
            if o + i < len(out):
                out[o + i] += v * amp * math.exp(-i / (n * 0.35))
        t += rnd.expovariate(140 * density + 10)
    bed = envelope(biquad(noise(d, 8), "lowpass", 900), lambda t: 0.08 * (1 - t / d))
    return normalize(mix((0, out), (0, bed)), -5)


def shutter():
    """A camera shutter: two mechanical clicks."""
    def click(seed, f):
        c = biquad(noise(0.03, seed), "bandpass", f, 1.4)
        return envelope(c, lambda t: math.exp(-t / 0.005))
    ring = tone(3100, 0.12, ((1, 0.3), (1.5, 0.1)), decay=0.02, attack=0.0005)
    return normalize(mix((0, click(3, 2400)), (0, ring), (0.075, click(4, 1800)),
                         (0.075, [v * 0.6 for v in ring])), -4)


def volume_pop():
    """The volume keys' feedback: a quick, round pop that drops in pitch."""
    d = 0.07
    out, phase = [], 0.0
    for i in range(int(SR * d)):
        t = i / SR
        f = 700 + 650 * math.exp(-t / 0.012)
        phase += 2 * math.pi * f / SR
        out.append(math.sin(phase) * min(1, t / 0.002) * math.exp(-t / 0.018))
    return normalize(out, -5)


def two_tone(f1, f2):
    return normalize(mix((0, glass(f1, 0.45, 0.16)), (0.09, glass(f2, 0.55, 0.2))), -6)


def low_battery():
    return normalize(mix((0, glass(880, 0.3, 0.09)), (0.16, glass(880, 0.4, 0.12))), -6)


def startup():
    """The startup chord: a slow, open D-major-ninth bloom with a little shimmer on top.
    Soft attack and long tail, so it greets rather than announces."""
    d = 3.4
    notes = (146.83, 220.0, 293.66, 369.99, 440.0, 659.26)
    harm = ((1, 1.0), (2, 0.42), (3, 0.18), (4, 0.08), (5, 0.03))
    tracks = []
    for k, f in enumerate(notes):
        for dt in (-0.0018, 0.0018):
            s = tone(f, d, harm, decay=1.35 - 0.1 * k, attack=0.07, detune=dt, gain=0.55 / (1 + 0.15 * k))
            tracks.append((0.012 * k, s))
    tracks.append((0.16, glass(1318.5, 2.2, 0.9, 0.16)))
    tracks.append((0.22, glass(1760.0, 2.0, 0.8, 0.10)))
    body = mix(*tracks)
    body = biquad(body, "lowpass", 5200)
    return normalize(envelope(body, lambda t: min(1.0, (d - t) / 0.4)), -5)


SOUNDS = {
    "bell": alert, "dialog-warning": alert, "dialog-error": alert,
    "dialog-information": notification, "message-new-instant": notification, "message": notification,
    "complete": notification,
    "message-new-email": new_mail, "message-sent-email": sent_mail,
    "trash-empty": trash, "screen-capture": shutter, "camera-shutter": shutter,
    "audio-volume-change": volume_pop,
    "device-added": lambda: two_tone(659.26, 987.77), "device-removed": lambda: two_tone(987.77, 659.26),
    "power-plug": lambda: two_tone(783.99, 1174.66), "power-unplug": lambda: two_tone(1174.66, 783.99),
    "battery-low": low_battery, "battery-caution": low_battery,
    "system-bootup": startup,
}

INDEX = """[Sound Theme]
Name=Halcyon
Comment=Halcyon's system sounds (original, synthesized)
Inherits=freedesktop
Directories=stereo

[stereo]
OutputProfile=stereo
"""


def write_theme(root):
    """Write the theme to <root>/usr/share/sounds/Halcyon."""
    base = os.path.join(root, "usr", "share", "sounds", "Halcyon")
    os.makedirs(os.path.join(base, "stereo"), exist_ok=True)
    with open(os.path.join(base, "index.theme"), "w") as f:
        f.write(INDEX)
    first = {}
    for name, fn in SOUNDS.items():
        target = os.path.join(base, "stereo", name + ".wav")
        if os.path.lexists(target):
            os.remove(target)
        if fn in first:  # same sound under another event name: link, don't duplicate
            os.symlink(first[fn] + ".wav", target)
            continue
        first[fn] = name
        write_wav(target, fn())
    return base


if __name__ == "__main__":
    print(write_theme(sys.argv[1] if len(sys.argv) > 1 else "/tmp/halcyon-sounds"))
