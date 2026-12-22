#!/usr/bin/env python3
"""Try the ISO in a virtual machine (QEMU with KVM), using it the way a person does: the test reads
the screen (tesseract) and clicks and types. Used by .github/workflows/iso.yml.

    vmtest.py boot-bios|boot-secureboot|apps|install-bios|install-uefi|install-encrypted ISO SHOTS_DIR

A serial console, added to the kernel's command line, is used only to collect facts and logs.
"""
import base64
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageOps

TEST, ISO, SHOTS = sys.argv[1:4]
HERE = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp()
PASSWORD = "sunny7river"
OVMF = "/usr/share/OVMF/"
KEYS = {" ": "spc", "\n": "ret", "\t": "tab", "-": "minus", ".": "dot"}
os.makedirs(SHOTS, exist_ok=True)
problems = []


def say(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def connect(path, timeout=20):
    end = time.time() + timeout
    while True:
        s = socket.socket(socket.AF_UNIX)
        try:
            s.connect(path)
            return s
        except OSError:
            s.close()
            if time.time() > end:
                raise
            time.sleep(0.2)


class VM:
    count = 0

    def __init__(self, firmware, cdrom=None, disk=None, kernel=False):
        VM.count += 1
        self.shot_no = 0
        d = self.dir = os.path.join(TMP, f"vm{VM.count}")
        os.makedirs(d)
        cmd = ["qemu-system-x86_64", "-accel", "kvm", "-cpu", "host", "-smp", "4", "-m", "4096", "-vga", "std",
               "-display", "none", "-device", "qemu-xhci", "-device", "usb-tablet",
               "-nic", "user,model=virtio-net-pci", "-qmp", f"unix:{d}/qmp,server,nowait",
               "-serial", f"unix:{d}/serial,server,nowait"]
        if firmware == "bios":
            cmd += ["-machine", "q35"]
        else:
            secure = firmware == "secureboot"
            code = OVMF + ("OVMF_CODE_4M.secboot.fd" if secure else "OVMF_CODE_4M.fd")
            nvram = os.path.join(TMP, firmware + ".vars")
            if not os.path.exists(nvram):
                shutil.copy(OVMF + ("OVMF_VARS_4M.ms.fd" if secure else "OVMF_VARS_4M.fd"), nvram)
            cmd += ["-machine", "q35,smm=on", "-global", "driver=cfi.pflash01,property=secure,value=on"] if secure \
                else ["-machine", "q35"]
            cmd += ["-drive", f"if=pflash,format=raw,readonly=on,file={code}",
                    "-drive", f"if=pflash,format=raw,file={nvram}"]
        if cdrom:
            cmd += ["-cdrom", cdrom]
        if disk:
            cmd += ["-drive", f"file={disk},if=virtio,cache=unsafe"]
        if kernel:
            cmd += ["-kernel", f"{TMP}/vmlinuz", "-initrd", f"{TMP}/initrd.img", "-append",
                    "boot=live components console=ttyS0,115200 console=tty0 loglevel=3"]
        self.proc = subprocess.Popen(cmd)
        self.qmp = connect(d + "/qmp").makefile("rw")
        self.qmp.readline()
        self.cmd("qmp_capabilities")
        self.serial = connect(d + "/serial")
        self.serial.settimeout(1)

    def cmd(self, name, **args):
        self.qmp.write(json.dumps({"execute": name, "arguments": args}) + "\n")
        self.qmp.flush()
        while True:
            r = json.loads(self.qmp.readline())
            if "return" in r:
                return r["return"]
            if "error" in r:
                raise RuntimeError(r["error"])

    # --- screen, mouse, keyboard
    def screen(self, keep=None):
        ppm = self.dir + "/s.ppm"
        self.cmd("screendump", filename=ppm)
        img = Image.open(ppm).convert("RGB")
        img.load()
        if keep:
            self.shot_no += 1
            img.save(os.path.join(SHOTS, f"{TEST}-{VM.count}-{self.shot_no:02d}-{keep}.png"))
        return img

    def read(self, img=None):
        """[(line text, [(word, start, end, box)])] for what's on the screen."""
        img = img or self.screen()
        self.size = img.size
        lines = []
        gray, red = ImageOps.grayscale(img), img.getchannel("R")   # red: white text on blue buttons

        def ocr(job):
            n, (im, scale, mode) = job
            f = f"{self.dir}/ocr{n}.png"
            im.resize((im.width * scale, im.height * scale), Image.LANCZOS).save(f)
            return scale, subprocess.run(["tesseract", f, "-", "--psm", mode, "tsv"], capture_output=True, text=True,
                                         env=dict(os.environ, OMP_THREAD_LIMIT="1")).stdout
        # Each way of reading the screen misses something different, so use a few at once.
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(ocr, enumerate(((gray, 2, "3"), (red, 2, "3"), (gray, 3, "11"), (red, 3, "3")))))
        for scale, tsv in results:
            group = {}
            for row in tsv.splitlines()[1:]:
                c = row.split("\t")
                if len(c) == 12 and c[11].strip():
                    group.setdefault(tuple(c[1:5]), []).append((c[11], [int(v) / scale for v in c[6:10]]))
            for words in group.values():
                text, spans = "", []
                for w, box in words:
                    spans.append((len(text), len(text) + len(w), box))
                    text += w + " "
                lines.append((text, spans))
        return lines

    def find(self, pattern, lines=None):
        hits = []
        for text, spans in lines or self.read():
            for m in re.finditer(pattern, text, re.I):
                b = [s[2] for s in spans if s[0] < m.end() and s[1] > m.start()]
                if b:
                    x0, y0 = min(v[0] for v in b), min(v[1] for v in b)
                    x1, y1 = max(v[0] + v[2] for v in b), max(v[1] + v[3] for v in b)
                    hits.append(((x0 + x1) / 2, (y0 + y1) / 2))
        w, h = self.size
        return min(hits, key=lambda p: (p[0] - w / 2) ** 2 + (p[1] - h / 2) ** 2) if hits else None

    def wait(self, pattern, timeout=60, bad=None):
        end = time.time() + timeout
        while True:
            lines = self.read()
            if bad and self.find(bad, lines):
                self.screen("failed")
                raise SystemExit(self.fail(f"the screen says {bad!r} while waiting for {pattern!r}"))
            p = self.find(pattern, lines)
            if p:
                return p
            if time.time() > end:
                self.screen("timeout")
                raise SystemExit(self.fail(f"never saw {pattern!r}. On screen: "
                                           + " | ".join(t.strip() for t, _ in lines)[:1500]))
            time.sleep(1.5)

    def fail(self, why):
        say("FAILED:", why)
        return 1

    def move(self, x, y):
        w, h = self.size
        self.cmd("input-send-event", events=[
            {"type": "abs", "data": {"axis": "x", "value": int(x * 32767 / w)}},
            {"type": "abs", "data": {"axis": "y", "value": int(y * 32767 / h)}}])
        time.sleep(0.2)

    def mouse(self, x, y):
        self.move(x, y)
        for down in (True, False):
            self.cmd("input-send-event", events=[{"type": "btn", "data": {"button": "left", "down": down}}])
            time.sleep(0.1)

    def click(self, pattern, timeout=60, dy=0):
        x, y = self.wait(pattern, timeout)
        say("click", pattern)
        self.mouse(x, y + dy)
        self.move(self.size[0] * 0.3, 40)   # out of the way: the pointer hides the words under it
        time.sleep(1)
        return x, y

    def key(self, *names):
        self.cmd("send-key", keys=[{"type": "qcode", "data": n} for n in names])
        time.sleep(0.12)

    def type(self, text):
        for ch in text:
            self.key(*(["shift", ch.lower()] if ch.isupper() else [KEYS.get(ch, ch)]))

    # --- serial console
    def until(self, pattern, timeout):
        buf, end = "", time.time() + timeout
        while time.time() < end:
            try:
                buf += self.serial.recv(65536).decode(errors="replace")
            except socket.timeout:
                pass
            if re.search(pattern, buf):
                return buf
        raise SystemExit(self.fail(f"serial console never showed {pattern!r}; last output: {buf[-1500:]}"))

    def login(self, user, password, timeout=180):
        end = time.time() + timeout
        self.serial.sendall(b"\n")
        seen = ""
        while True:
            try:
                got = self.serial.recv(65536).decode(errors="replace")
            except socket.timeout:
                got = ""
            seen = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07|\r", "", seen + got)[-400:]
            if re.search(r"[$#] ?$", seen):
                break
            if re.search(r"login: ?$", seen):
                seen = ""
                self.serial.sendall(user.encode() + b"\n")
                self.until("assword:", 20)
                self.serial.sendall(password.encode() + b"\n")
                time.sleep(3)
            elif time.time() > end:
                raise SystemExit(self.fail(f"no login prompt on the serial console, only: {seen!r}"))
            if not got:
                self.serial.sendall(b"\n")
        self.serial.sendall(b"stty -echo cols 200; PS1=; bind 'set enable-bracketed-paste off'\n")
        time.sleep(1)
        self.sh("true")

    def sh(self, command, timeout=60):
        """Run a command; returns (status, output)."""
        script = base64.b64encode(command.encode()).decode()
        self.serial.sendall(b"rm -f /tmp/t.b64\n")
        for i in range(0, len(script), 900):
            self.serial.sendall(f"printf %s {script[i:i + 900]} >> /tmp/t.b64\n".encode())
            time.sleep(0.05)
        self.serial.sendall(b"echo BE''GIN; base64 -d /tmp/t.b64 > /tmp/t.sh; bash /tmp/t.sh </dev/null; echo \"EN''D:$?:\"\n"
                            .replace(b"\"EN''D:$?:\"", b"EN''D:$?:"))
        buf = self.until(r"END:\d+:", timeout)
        m = re.search(r"BEGIN\r?\n(.*?)END:(\d+):", buf, re.S)
        return int(m[2]), m[1].replace("\r", "")

    def off(self):
        try:
            self.cmd("quit")
        except (OSError, ValueError):
            pass
        self.proc.wait(20)


def check(ok, what, detail=""):
    say("ok  " if ok else "BAD ", what, "" if ok else "\n" + detail)
    if not ok:
        problems.append(what)


def extract_kernel():
    mnt = TMP + "/iso"
    os.makedirs(mnt)
    subprocess.check_call(["sudo", "mount", "-o", "loop,ro", ISO, mnt])
    for f in ("vmlinuz", "initrd.img"):
        shutil.copy(f"{mnt}/live/{f}", TMP)
    subprocess.check_call(["sudo", "umount", mnt])


def boot(firmware):
    vm = VM(firmware, cdrom=ISO)
    time.sleep(4)
    vm.screen("menu")
    vm.wait("Welcome to Halcyon", 240)
    time.sleep(5)
    vm.screen("desktop")
    vm.off()


def apps():
    extract_kernel()
    vm = VM("bios", cdrom=ISO, kernel=True)
    vm.wait("Welcome to Halcyon", 240)
    vm.login("halcyon", "live")
    script = open(os.path.join(HERE, "guest-apps.sh")).read()
    vm.sh(f"echo {base64.b64encode(script.encode()).decode()} | base64 -d > /tmp/apps.sh")
    vm.sh("nohup bash /tmp/apps.sh > /tmp/apps.log 2>&1 &")
    for i in range(10):
        time.sleep(9)
        vm.screen("apps")
    for _ in range(12):
        if vm.sh("pgrep -f '^bash /tmp/apps.sh'")[0]:
            break
        time.sleep(5)
    out = vm.sh("cat /tmp/apps.log")[1]
    say(out)
    check("APPFAIL" not in out and "APPOK" in out, "every app opens", out)
    check("CRASHNOTE" not in out, "nothing crashed")
    vm.off()


def install(firmware, encrypt=False):
    extract_kernel()
    disk = TMP + "/disk.qcow2"
    subprocess.check_call(["qemu-img", "create", "-q", "-f", "qcow2", disk, "24G"])
    vm = VM(firmware, cdrom=ISO, disk=disk, kernel=True)
    vm.wait("Welcome to Halcyon", 240)
    vm.login("halcyon", "live")
    vm.click("Install Halcyon")
    try:
        vm.wait("Next", 60)
        vm.screen("installer")
        forward = vm.click("Next")
        vm.wait("Region", 30)
        vm.click("Next")
        vm.wait("Keyboard Model|Type here", 30)
        vm.click("Next")
        vm.click("Erase disk", 90)
        if encrypt:
            vm.click("Encrypt system")
            vm.click("(?<!Confirm )Passphrase")
            vm.type(PASSWORD + "\t" + PASSWORD)
        time.sleep(2)
        vm.screen("disk")
        vm.click("Next")
        vm.click("What is your name", 30, dy=28)
        vm.type("Test Person\t\t\t" + PASSWORD + "\t" + PASSWORD)
        time.sleep(2)
        vm.screen("user")
        vm.click("Next")
        time.sleep(5)
        vm.screen("summary")
        vm.mouse(*forward)   # the same button, now called Install (as is a step in the sidebar)
        vm.wait("Continue with Installation|not be able to undo", 30)
        vm.screen("confirm")
        vm.key("ret")        # Install Now is already selected
        time.sleep(20)
        vm.screen("installing")
        vm.wait("All done|Restart now", 1200, bad="Installation Failed|Error")
        vm.screen("done")
    finally:
        log = vm.sh("sudo -n cat /root/.cache/calamares/session.log | tail -n 400", 60)[1]
        with open(os.path.join(SHOTS, f"{TEST}-installer.log"), "w") as f:
            f.write(log)
    if not encrypt:
        rc, out = vm.sh("""set -e
root=$(lsblk -lnpo NAME,FSTYPE /dev/vda | awk '$2=="ext4"{print $1}')
sudo mount "$root" /mnt
sudo ln -s /lib/systemd/system/serial-getty@.service /mnt/etc/systemd/system/getty.target.wants/serial-getty@ttyS0.service
sudo umount /mnt; sync""")
        check(rc == 0, "the new system's disk can be read", out)
    else:
        rc, out = vm.sh(f"""printf %s {PASSWORD} | sudo cryptsetup open --key-file - /dev/vda2 chk && sudo mount /dev/mapper/chk /mnt
sudo cat /mnt/etc/crypttab; ls -l /mnt/boot /mnt/crypto_keyfile.bin; tail -n 3 /mnt/etc/cryptsetup-initramfs/conf-hook
sudo unshare -m sh -c 'mount --bind /dev /mnt/dev; mount -t proc proc /mnt/proc; chroot /mnt sh -c "lsinitramfs /boot/initrd.img-*"' > /tmp/i
grep -i crypt /tmp/i | grep -v modules; grep -q 'cryptroot/keyfiles/.*key' /tmp/i; r=$?
sudo umount /mnt; sudo cryptsetup close chk; exit $r""", 120)
        check(rc == 0, "the start-up image has the disk's key", "")
        say(out)
    vm.sh("sync")
    vm.off()
    # As the firmware's boot entry, then (UEFI) through the fallback path with Secure Boot on.
    for fw in [firmware] + (["secureboot"] if firmware == "uefi" else []):
        started(VM(fw, disk=disk), encrypt)


def started(vm, encrypt):
    if encrypt:
        vm.wait("passphrase", 90)
        vm.screen("unlock")
        vm.type(PASSWORD + "\n")
    user = vm.wait("Test Person", 240)
    vm.screen("login")
    vm.mouse(*user)
    time.sleep(1)
    vm.type(PASSWORD + "\n")
    time.sleep(25)
    vm.screen("desktop")
    check(vm.find("Test Person") is None and vm.find("File|Trash|Files|Desktop") is not None, "logs in to the desktop")
    if encrypt:
        return vm.off()   # no console on this one to shut down with: like pulling the plug
    check(vm.find("shut down properly") is None, "doesn't claim the last shut down went wrong")
    vm.login("testp", PASSWORD)   # the name the installer suggests
    root = f"echo {PASSWORD} | sudo -S -p '' "
    for what, command in (
        ("no live-USB leftovers", "! ls /etc/polkit-1/rules.d/49-halcyon-live.rules /etc/live /etc/calamares 2>/dev/null; "
                                  "! dpkg -l live-boot calamares 2>/dev/null | grep ^ii"),
        ("packages are consistent", f"{root} dpkg --audit | grep . && exit 1; {root} apt-get check"),
        ("no failed services", "systemctl --failed --no-legend --plain | grep . && exit 1; true"),
        ("Halcyon's update source works", f"{root} apt-get update -q 2>&1 | tee /tmp/u; grep -q caleb-goodnite /tmp/u && ! grep -E '^(E|W|Err)' /tmp/u"),
        ("checking for updates works", f"{root} /usr/lib/halcyon/updates-check"),
        ("the firewall is on", f"{root} ufw status | grep -q 'Status: active'"),
        ("the desktop is running", "pgrep -f halcyon-dock && pgrep -x xfce4-panel && pgrep -x xfwm4 && pgrep -f halcyon-agent"),
        ("recovery is in the start-up menu", "grep -q halcyon-recovery /boot/grub/grub.cfg"),
        ("the disk is in fstab and swap works", f"{root} findmnt --verify && {root} swapon --show | grep -q swapfile"),
    ):
        rc, out = vm.sh(command, 240)
        check(rc == 0, what, out[-2500:])
    say(vm.sh("cat /etc/os-release /usr/share/halcyon/build-info; free -m; df -h /; systemd-analyze; cat /proc/cmdline")[1])
    if os.path.isdir("update") and TEST == "install-bios":
        update(vm, root)
    vm.serial.sendall(f"{root} systemctl poweroff\n".encode())
    try:
        vm.proc.wait(90)
        check(True, "shuts down")
    except subprocess.TimeoutExpired:
        check(False, "shuts down")
        vm.off()


def update(vm, root):
    """Software Update: download a newer Halcyon, install it during a restart, log in again."""
    server = subprocess.Popen([sys.executable, "-m", "http.server", "8000", "-d", "update"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    rc, out = vm.sh(f"echo 'deb [trusted=yes] http://10.0.2.2:8000 ./' > /tmp/t.list; "
                    f"{root} cp /tmp/t.list /etc/apt/sources.list.d/test.list; {root} /usr/lib/halcyon/updates-check; "
                    "grep -x halcyon-desktop /var/lib/halcyon/updates-ready", 240)
    check(rc == 0, "an update is found and downloaded", out[-1500:])
    server.terminate()   # the install has to manage without the network
    vm.sh(f"{root} /usr/lib/halcyon/updates-install --prepare")
    vm.serial.sendall(f"{root} systemctl reboot\n".encode())
    time.sleep(12)
    vm.screen("updating")
    time.sleep(20)
    user = vm.wait("Test Person", 420)
    vm.screen("after-update")
    vm.mouse(*user)
    time.sleep(1)
    vm.type(PASSWORD + "\n")
    time.sleep(20)
    vm.screen("updated-desktop")
    vm.login("testp", PASSWORD)
    rc, out = vm.sh("dpkg-query -W -f '${Version} ${Status}' halcyon-desktop; pgrep -f halcyon-dock >/dev/null && "
                    f"dpkg-query -W -f '${{Version}} ${{Status}}\n' halcyon-desktop | grep -q '9999.* ok installed' && "
                    f"[ -z \"$({root} dpkg --audit)\" ] || {{ {root} tail -n 40 /var/log/halcyon-update.log; false; }}")
    check(rc == 0, "the update installs during the restart", out[-3000:])
    check(vm.find("shut down properly") is None, "no shut down warning after updating")


if TEST.startswith("boot-"):
    boot(TEST[5:])
elif TEST == "apps":
    apps()
else:
    install("bios" if TEST == "install-bios" else "uefi", TEST == "install-encrypted")
say("problems:", problems or "none")
sys.exit(1 if problems else 0)
