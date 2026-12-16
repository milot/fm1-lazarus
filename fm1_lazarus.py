#!/usr/bin/env python3
# SPDX-License-Identifier: Unlicense
"""fm1-lazarus: a guided recovery for an M-VAVE FM-1 that stays black after an interrupted update.

This Python program only guides you through the process. It is a wrapper around the Flipper Zero app
"FM1 Recovery" by merthsoft (source in flipper-fm1-recovery/): it builds the app, copies it to your Flipper and
walks you through each step. For the backup and the write it runs the existing tool fm1_rescue.py.
It has no recovery method of its own.

Use it when the FM-1 has no screen, no lit keys, and the computer sees no USB device at all
(not "FM-1", not "Felucca Update", not "WL80UBOOT"). It walks you through the steps:

  1. checks your computer and what the USB bus shows
  2. downloads and checks (SHA-256) the tools it needs
  3. builds the FM1 Recovery app and copies it to your Flipper Zero
  4. makes the Flipper send the chip's "USB key", which forces the chip's own ROM download mode
  5. saves a full backup of the FM-1 flash, then asks before it writes anything
  6. writes M-VAVE's stock firmware, then checks that the FM-1 reports its identity

  python3 fm1_lazarus.py            guided recovery (macOS or Linux)
  python3 fm1_lazarus.py doctor     read-only check of your set-up and the USB bus
  python3 fm1_lazarus.py verify     ask a running FM-1 for its firmware identity (read-only)

Writes only the app area [0x4000, 0x93000) of the FM-1 flash, only after a full backup and only
after you type "yes". The boot head and your data area are never written. Unofficial: use at your
own risk. Not affiliated with M-VAVE. Keep the backup file private: it holds your projects.

CREDITS. This script is only the guide. The real work is by others. Each file is checked against a fixed hash.
  FM1 Recovery (Flipper Zero app)   by merthsoft, Unlicense
      https://github.com/merthsoft/flipper-fm1-recovery  (commit df88b862). Its source is copied here
      without change, so it can be built on your machine. Its key timing follows FM-1 Transporter.
  fm1_rescue.py                     by Charles Vestal (from fm1-x0x), kept in hugelton/felucca-bsp, MPL-2.0
      https://github.com/hugelton/felucca-bsp   (downloaded, not copied)
  FM-1 Transporter                  by Leo Kuroshita (kurogedelic), MIT
      https://github.com/kurogedelic/FM-1-transporter   (the ROM key, the protocol and the write policy)
  fm1_install.py, fm1ports.py       by Charles Vestal, fm1-base, MPL-2.0
      https://github.com/charlesvestal/fm1-base  (downloaded; used only to read the identity)
  jl-uboot-tool, wl82loader.bin     by Andrey Grigoryev (kagaimiq), MIT
      https://github.com/kagaimiq/jl-uboot-tool  (fetched and checked by fm1_rescue.py)
  Stock firmware V15 and V16        by M-VAVE (V15 from the Internet Archive copy)
Run  python3 fm1_lazarus.py credits  to see this list.
Tested with Momentum firmware mntm-012 on the Flipper, a Mac host, and flash type B36014.
"""
import argparse
import glob
import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
import textwrap
import time
import urllib.request

VERSION = "1.0.0"
HOME = os.environ.get("FM1_LAZARUS_HOME") or os.path.join(os.path.expanduser("~"), ".fm1-lazarus")
BACKUPS = os.environ.get("FM1_LAZARUS_BACKUPS") or os.path.join(os.path.expanduser("~"), "fm1-lazarus-backups")
VENV = os.path.join(HOME, "venv")
VPY = os.path.join(VENV, "bin", "python")

MVAVE = "https://yms-file-store.oss-cn-hongkong.aliyuncs.com/software/firmware/FM-1.fwsc"
BASE = "https://raw.githubusercontent.com/charlesvestal/fm1-base/5649be98b517df053ccc5f48981b2838c8a4f9fa/tools/"
FILES = {  # name: (url, sha256)
    "fm1_rescue.py": ("https://raw.githubusercontent.com/hugelton/felucca-bsp/2600dc6e735e079f93426ec9073acb8bb3a09492/tools/fm1_rescue.py",
                      "14492607b4b56dabe802c0c433c195ede7bba7ffd64797dbf5d351be76d39e77"),
    "FM-1-V15.fwsc": ("https://web.archive.org/web/20261009203224id_/" + MVAVE,
                      "db1642b2b6fa5c2cccb11ffd13878068bb28601678d3644049f99dc40e7edb8a"),
    "FM-1-V16.fwsc": (MVAVE, "d017fb65e70aca97ee29d944470c3515a74581df5c0576bf70de917c7b2b61d5"),
    "fm1_install.py": (BASE + "fm1_install.py", "b974802574566ad68f056208b777e8ef732429193d863bd98135fa70e0de016b"),
    "fm1ports.py": (BASE + "fm1ports.py", "61389a9287a6210e2a81634b651a087fb9cb146b212f3b9c27f4d797e07f282f"),
}
MOMENTUM_SDK = "https://github.com/Next-Flip/Momentum-Firmware/releases/download/{tag}/flipper-z-f7-sdk-{tag}.zip"
FAP_PATH = "/ext/apps/Tools/fm1_boot_key.fap"
PIP = ["pyusb", "libusb-package", "pyserial", "ufbt"]
PIP_OPTIONAL = ["mido", "python-rtmidi", "packaging"]   # only for the identity check

# ---------------------------------------------------------------------------- the Flipper Zero app
# "FM1 Recovery" by merthsoft (Unlicense, public domain): sends the chip's USB key (0x16EF) on the USB
# data lines. Its source is built here on your machine; no binary is shipped (it links the Flipper SDK).
APP_FILES = {   # name: zlib+base64; from merthsoft/flipper-fm1-recovery @ df88b862 (Unlicense)
    "application.fam": (
        "eNpVjjELwjAQhff+ipJJoQQFER0ydNBJHaSDIBJivJag5o4kCvHXm1qL9oaDe+/ed1cSjbI8lSIyF8Hq+1SeEYO8QmTF"
        "x7HqDoKtt9N8Dxqf4HojRUIkEOubIQJXElVp5KtDtdrvyk23BDa4KAmNDUO6TPEvyAelr9KbF4jZZDnvxFqR1CpAgy4K"
        "ViHePPs56Q1v0Ao24Ys/2ehWazsn2/R4fDgNXhwH97lmpyIbZ29TP09z"),
    "fm1_boot_key.c": (
        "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"),
    "trace.h": (
        "eNqFUm1r2zAQ/u5fcTAoaRMn0G7ZmJdAloStsEFYU7oxRlCkSyxqS0Y6N3Ql/32SLTsvbEwfbN3dc7rnnrvBAO4Ws+/x"
        "F8lRWYxvBSqSG4nmPdyrrPZGrwrDtjkDrbgzpOJZKRA+WBJSUT8dRxGqMocXWBrG8SNuperV90+sCLcJfwy3Bybpjpih"
        "I3suttiLoD4HrxIBsyizrGyemjLHIwvGTCuEfdIy+DaZzlfTyWIyvV3+gBFcvxn6MD0XKHADlkzJCV6qWqWjf3O9IiCZ"
        "46q0PSgYf0RHTG82Fsm5khb4zuGKlFnsQSYVusi+ZjB/cpr9o8IBAOi/9ucpwV/JKRFtZCUef+YZ2ooS16VyjITRhSvQ"
        "Vk2iyBIjyUEqzweetBRAPrRiQnQq0FXt6B0KKL07sgxm6DtqlP/7aeGNOmdyNGYly2XoXG46Ve14XDUAo9HZbBwQut2A"
        "abpzjKg0KoH9mXxXtX5uoBchJeh5XKTbDXoOBm57rdwqFGDLtceQ1ApSpoTTFfzOzB6WsDOs6MOECPOCLDCDYFNtCA2Q"
        "wzZvUYowfBtb5FqJKgkKNFILYATD118//05grSkFgRkxC3lpvbY5kwrWmOkdSOpXj1Wk43HYN9dNxw0EYghd1OO/hEHj"
        "aPcgOU5vt/PwQJjkf1PrEbq8+nIa8+P0If8/iVSTdZH6fwE3924Poz8iXl89"),
    "icon.png": (
        "eNrrDPBz5+WS4mJgYOD19HAJAtIgNhcHkGBYETkhEUipe7o4hlTMSf7Bz87zX3IBwxGWT5IHkv4nxnC4dPxz73Cq1FBT"
        "WN3EyHDFyfbwbZ+CKJBWT1c/l3VOCU0ARsYbIA=="),
    "LICENSE": (
        "eNptVF2PmzgUfedXXPWZzryvqpU8idNYJRAZ0uw8OmAm3oJJbdMq++v3XJLOdFYrIYHNPR/3+EJzdpFw9cFaMr6j2Vvf"
        "zuPJBttRnPr00wRLwQ7WROw4nyZKZ0uX+TS4lrppNM4/ZJnw18nbVypUtdPlmtM4da7HfamP55zmaHO8Gy9uwEO0w5DT"
        "FLLOxRTcaU7Asqdf0jlZB70AZezNobUAd5b6KYzAkYlkftF12cl5E6DW8xt/hWq4THfB0YbWmYFBfvIf33bypfHTlRHZ"
        "aI2P6Ed5+nsOLnauTW7yEa5MQg7t9OLdP3bpLriXc6LB/Iz5komZ0xnsrL08xWzq33dDnQWhSXZxx7JmGH7jQrwIPvID"
        "M2avuP9NnY6WRvPtntidGmaX9rn8ZL3tXbrZeEUb9hxebud9J+4s0h+tT4RaxExn60LkiizObWtjRDuLIFtk3H8kwXNi"
        "Rpp+2JDItMyUYW6c/z7j4BdudHWx4WLT7NKVlbj7Cxrml+ymn9PM48ZhxJs3F99SmH2HSXgXPY6q2Uqqq01zFFqSqmmv"
        "q69qLdf0QdRYf8jpqJptdWgIFVqUzTNVGxLlM31R5TrP5F97LeuaKk1qty+UXOekylVxWKvyMz0BV1YNFWqnGpA2FbHg"
        "nUpJ4DbZTurVFkvxpArVPOe0UU3JnBuQCtoL3ajVoRCa9ge9r2oJ+TVoS1VuNFTkTpbNQ6ZK7JH8igXVW1EUi5Q4wL2u"
        "6UnChHgq5I0V/leFULuc1mInPrMRnVUA6KXsbuS4lcsWqAWuVaOqkttfVWWjsczRkG649wV6VLXMM6FVzb1vdAV6Tg6I"
        "aiEBrpQ3Fk6V3oWPEl4favnmZS1FAa6awb8X4+A2GNNxCjxT/Dkvg4Q/xfKrwafW46wxAp/OKV3iH4+Ps8f0Wh/twxRe"
        "Hv/M/gXUM4tO"),
}
APP_SHA256 = "421a09b2c63427e030f8ef0c6cc3dd8721fba2a3434b92dd184eeb85a04baaf6"   # of name, NUL, bytes for each file in the order above
ROM, NORMAL, LOADER = (0x4C4A, 0x8057), (0x1209, 0x0001), (0x1209, 0x0002)

# ----------------------------------------------------------------------------- look and feel
COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
def c(code, s): return f"\033[{code}m{s}\033[0m" if COLOR else s
def bold(s): return c("1", s)
def dim(s): return c("2", s)
def red(s): return c("31", s)
def green(s): return c("32", s)
def yellow(s): return c("33", s)
def cyan(s): return c("36", s)
W = min(shutil.get_terminal_size((80, 24)).columns, 88)

def say(msg="", indent=2):
    for line in (msg.split("\n") if msg else [""]):
        print(textwrap.fill(line, W - indent, initial_indent=" " * indent, subsequent_indent=" " * indent) if line.strip() else "")
def ok(msg): print(f"  {green('✔')} {msg}")
def warn(msg): print(f"  {yellow('⚠')} {msg}")
def bad(msg): print(f"  {red('✖')} {msg}")
def info(msg): print(f"  {dim('·')} {dim(msg)}")

def banner():
    top = "╭" + "─" * (W - 2) + "╮"
    row = lambda s, f=lambda x: x: "│" + f(s.center(W - 2)) + "│"
    print("\n".join([cyan(top), cyan(row("")), cyan(row("F M - 1   L A Z A R U S", bold)),
                     cyan(row("bring a black FM-1 back to life", dim)), cyan(row(f"v{VERSION}", dim)),
                     cyan(row("")), cyan("╰" + "─" * (W - 2) + "╯")]))

STEPS = ["Check your set-up", "Get the tools", "Prepare the Flipper", "Send the key", "Back up and restore", "Check the result"]
def step(n):
    print("\n" + bold(cyan(f"━━ Step {n}/{len(STEPS)} ▸ {STEPS[n - 1]} ")) + cyan("━" * max(2, W - 18 - len(STEPS[n - 1]))) + "\n")

class Stop(Exception):
    pass

def ask(prompt, default=None):
    try:
        a = input(f"  {bold('›')} {prompt} ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise Stop("Stopped by user. Nothing was written to the FM-1.")
    return a or (default or "")
def yes(prompt, default=True):
    a = ask(f"{prompt} [{'Y/n' if default else 'y/N'}]").lower()
    return default if not a else a.startswith("y")
def pause(prompt="Press Enter when done (Ctrl-C stops)."):
    ask(dim(prompt))

def spin(seconds, label, until=None):
    """wait with a small spinner; returns early if until() is true"""
    t0, frames, i = time.time(), "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏", 0
    while time.time() - t0 < seconds:
        if until and until():
            break
        if COLOR:
            print(f"\r  {cyan(frames[i % 10])} {label} {dim(str(int(time.time() - t0)) + 's')}  ", end="", flush=True)
        i += 1
        time.sleep(0.15)
    if COLOR:
        print("\r" + " " * (W - 1) + "\r", end="")

# ----------------------------------------------------------------------------- helpers
def run(cmd, **kw):
    return subprocess.run(cmd, text=True, capture_output=True, **kw)

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()

def fetch(name):
    url, want = FILES[name]
    path = os.path.join(HOME, "files", name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path) and sha256(path) == want:
        ok(f"{name} {dim('(already here, hash ok)')}")
        return path
    info(f"downloading {name}")
    req = urllib.request.Request(url, headers={"User-Agent": "fm1-lazarus"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r, open(path + ".part", "wb") as f:
            shutil.copyfileobj(r, f)
    except Exception as e:
        raise Stop(f"Cannot download {name}: {e}\nCheck your network and run the script again.")
    got = sha256(path + ".part")
    if got != want:
        os.remove(path + ".part")
        raise Stop(f"{name}: the hash does not match.\n  wanted {want}\n  got    {got}\nThe file was deleted. Do not use it.")
    os.replace(path + ".part", path)
    ok(f"{name} {dim('(hash ok)')}")
    return path

def usb_devices():
    """[(vid, pid, name)] from the OS; no extra tools needed"""
    out = []
    if sys.platform == "darwin":
        t = run(["ioreg", "-p", "IOUSB", "-l", "-w0"]).stdout
        for chunk in re.split(r"\+-o ", t)[1:]:
            v, p = re.search(r'"idVendor" = (\d+)', chunk), re.search(r'"idProduct" = (\d+)', chunk)
            n = re.search(r'"USB Product Name" = "([^"]*)"', chunk)
            if v and p:
                out.append((int(v.group(1)), int(p.group(1)), n.group(1) if n else chunk.split()[0]))
    elif shutil.which("lsusb"):
        for m in re.finditer(r"ID ([0-9a-f]{4}):([0-9a-f]{4}) ?(.*)", run(["lsusb"]).stdout):
            out.append((int(m.group(1), 16), int(m.group(2), 16), m.group(3)))
    return out

def fm1_state():
    devs = usb_devices()
    for vp, label in ((ROM, "rom"), (LOADER, "loader"), (NORMAL, "normal")):
        for v, p, n in devs:
            if (v, p) == vp:
                return label, n
    for v, p, n in devs:
        if re.search(r"FM-1|UBOOT|Felucca", n or "", re.I):
            return "normal", n
    return "none", None

def in_venv():
    return os.path.realpath(sys.prefix) == os.path.realpath(VENV)

# ----------------------------------------------------------------------------- steps
def step_check(force):
    step(1)
    if sys.platform not in ("darwin", "linux"):
        raise Stop("This script runs on macOS and Linux. On Windows, use the Windows tools in\n"
                   "https://github.com/merthsoft/flipper-fm1-recovery")
    ok(f"{platform.system()} {platform.release()}, Python {platform.python_version()}")
    if sys.version_info < (3, 9):
        raise Stop("Python 3.9 or newer is required.")
    for tool in ("sudo",):
        (ok if shutil.which(tool) else bad)(f"{tool} {'found' if shutil.which(tool) else 'NOT found'}")
        if not shutil.which(tool):
            raise Stop(f"Install {tool} and run the script again.")
    state, name = fm1_state()
    say()
    if state == "rom":
        ok("The FM-1 is ALREADY in ROM download mode (4C4A:8057). The Flipper is not needed.")
        return "rom"
    if state in ("normal", "loader") and not force:
        say(f"{green('Good news:')} the computer sees your FM-1 on USB ({name}).")
        if state == "loader":
            say("It waits in the Felucca update loader. It is not dead. Run your firmware installer again "
                "(it finishes the update). Use another USB data cable, and close all MIDI apps.")
        else:
            say("It is not dead. This script is for an FM-1 that shows NOTHING on USB. "
                "Use your firmware installer or M-Flasher.")
        say("Run with --force to go on anyway.")
        raise Stop("")
    (warn if state != "none" else ok)("The FM-1 does not show on USB. This is the case this script is for."
                                       if state == "none" else "The FM-1 shows on USB, but you chose --force.")
    say("\nBefore you go on, make sure of this:")
    say("• You tried more than one USB DATA cable (some cables only charge).\n"
        "• You tried both positions of the power switch.\n"
        "• You waited 2 minutes with the FM-1 on.")
    if not yes("Did you do all of these?"):
        raise Stop("Do those first. They cost nothing. Then run the script again.")
    return "none"

def ensure_venv():
    """one-time: make a private Python environment and re-start inside it"""
    if in_venv():
        return
    if not os.path.exists(VPY):
        info(f"creating a private Python environment in {VENV}")
        r = run([sys.executable, "-m", "venv", VENV])
        if r.returncode:
            raise Stop("Cannot create the venv:\n" + r.stderr.strip())
    r = run([VPY, "-c", "import usb.core, libusb_package, serial"])
    if r.returncode:
        info("installing pyusb, libusb-package, pyserial, ufbt (once)")
        r = run([VPY, "-m", "pip", "install", "--quiet", "--disable-pip-version-check"] + PIP)
        if r.returncode:
            raise Stop("pip failed:\n" + r.stderr.strip()[-600:])
    if run([VPY, "-c", "import mido, rtmidi"]).returncode:
        r = run([VPY, "-m", "pip", "install", "--quiet", "--disable-pip-version-check"] + PIP_OPTIONAL)
        if r.returncode:
            warn("The MIDI packages did not install. The recovery works; only the identity check is skipped.")
    ok("Python tools ready")
    os.environ["FM1_LAZARUS_RESTARTED"] = "1"            # the restart must not show the intro again
    os.execv(VPY, [VPY, os.path.abspath(__file__)] + sys.argv[1:])

def step_tools():
    step(2)
    os.makedirs(HOME, exist_ok=True)
    say("Each file is checked against a fixed SHA-256. A wrong hash stops the script.")
    say()
    for n in FILES:
        fetch(n)
    ok("All tools are ready")

# ---- Flipper ----
def flipper_port():
    ports = glob.glob("/dev/cu.usbmodemflip*") + glob.glob("/dev/serial/by-id/*Flipper*")
    return ports[0] if ports else None

class Flipper:
    def __init__(self, port):
        import serial
        self.s = serial.Serial(port, 230400, timeout=2)
        self.cmd("")
    def cmd(self, text, wait=1.2):
        self.s.reset_input_buffer()
        self.s.write((text + "\r").encode())
        time.sleep(wait)
        return self.s.read(30000).decode(errors="ignore")
    def kv(self, text):
        return {m.group(1): m.group(2).strip() for m in re.finditer(r"^(\S+)\s*:\s*(.*)$", self.cmd(text, 2.0), re.M)}
    def write_file(self, path, data):
        for i in range(0, len(data), 512):
            ch = data[i:i + 512]
            self.s.write(f"storage write_chunk {path} {len(ch)}\r".encode())
            time.sleep(0.15); self.s.read(2000)
            self.s.write(ch)
            time.sleep(0.15); self.s.read(2000)

def unpack_app():
    """write the embedded app source to the work folder; stop if it does not match its hash"""
    import base64, zlib
    src = os.path.join(HOME, "flipper-fm1-recovery")
    os.makedirs(src, exist_ok=True)
    h = hashlib.sha256()
    for name, parts in APP_FILES.items():
        data = zlib.decompress(base64.b64decode("".join(parts)))
        h.update(name.encode() + b"\0" + data)
        with open(os.path.join(src, name), "wb") as f:
            f.write(data)
    if h.hexdigest() != APP_SHA256:
        raise Stop("The embedded app source is damaged (hash mismatch). Download this script again.")
    return src

def step_flipper(args):
    step(3)
    say("This step needs a Flipper Zero with Momentum firmware, and the FM-1 is NOT connected to it yet.")
    if not args.no_flipper_check and not yes("Do you have a Flipper Zero?"):
        say("\nWithout a Flipper you need other hardware that sends the same key:\n"
            "• a Seeed XIAO RP2040 with the FM-1 Transporter (github.com/kurogedelic/FM-1-transporter)\n"
            "• a second working FM-1 or SMK-37 with M-Unbricker (github.com/jvitkauskas/m-unbricker)\n"
            "• or contact M-VAVE support (m-vave.com/contact)")
        raise Stop("")
    say("\nConnect the Flipper to this computer with its USB cable. Turn it on.")
    port = None
    for _ in range(3):
        port = flipper_port()
        if port:
            break
        pause("Press Enter when the Flipper is connected.")
    if not port:
        raise Stop("The Flipper is not found. Close qFlipper and other apps that use it, then run again.")
    fl = Flipper(port)
    dev, pw = fl.kv("info device"), fl.kv("info power")
    fork, ver = dev.get("firmware.origin.fork", "?"), dev.get("firmware.version", "?")
    ok(f"Flipper found: {fork} {ver}, API {dev.get('firmware.api.major')}.{dev.get('firmware.api.minor')}")
    pct = None
    try:
        pct = round(100 * int(pw["capacity.remain"]) / int(pw["capacity.full"]))
    except (KeyError, ValueError, ZeroDivisionError):
        pass
    if pct is not None:
        (ok if pct >= 40 else warn)(f"Flipper battery about {pct}%")
        if pct < 40:
            say("The app refuses to run while the Flipper has USB power, so it must run on its battery. "
                "Charge the Flipper to at least 50% first.")
            if not yes("Continue anyway?", False):
                raise Stop("Charge the Flipper, then run the script again.")
    sdk = args.sdk_url
    if not sdk:
        if fork != "Momentum" or not re.fullmatch(r"mntm-\d+", ver):
            raise Stop(f"This script builds the app for Momentum firmware (tested: mntm-012). Your Flipper runs {fork} {ver}.\n"
                       "Install Momentum, or pass --sdk-url with the matching ufbt SDK zip. Other firmwares are untested.")
        sdk = MOMENTUM_SDK.format(tag=ver)
    env = dict(os.environ, UFBT_HOME=os.path.join(HOME, "ufbt"))
    src = unpack_app()
    ok(f"app source unpacked and checked {dim('(' + APP_SHA256[:8] + '…)')}")
    info(f"building for {ver} (the first build downloads the SDK, about 1 minute)")
    ufbt = os.path.join(VENV, "bin", "ufbt")
    r = run([ufbt, "update", "--hw-target=f7", f"--url={sdk}"], env=env)
    if r.returncode:
        raise Stop("ufbt update failed:\n" + (r.stdout + r.stderr)[-600:])
    r = run([ufbt], env=env, cwd=src)
    fap = os.path.join(src, "dist", "fm1_boot_key.fap")
    if r.returncode or not os.path.exists(fap):
        raise Stop("The build failed:\n" + (r.stdout + r.stderr)[-800:])
    data = open(fap, "rb").read()
    md5 = hashlib.md5(data).hexdigest()
    ok(f"built fm1_boot_key.fap ({len(data)} bytes)")
    cur = fl.cmd(f"storage md5 {FAP_PATH}")
    m = re.search(r"\b[0-9a-f]{32}\b", cur)
    if m and m.group(0) == md5:
        ok("the app is already on the Flipper")
    else:
        if m and not yes("A different FM1 Recovery app is on the Flipper. Replace it?"):
            raise Stop("")
        fl.cmd("storage mkdir /ext/apps/Tools")
        fl.cmd(f"storage remove {FAP_PATH}")
        fl.write_file(FAP_PATH, data)
        if md5 not in fl.cmd(f"storage md5 {FAP_PATH}", 1.5):
            raise Stop("The copy to the Flipper failed the check. Copy dist/fm1_boot_key.fap with qFlipper to\n"
                       f"{FAP_PATH}\nfile: {fap}")
        ok(f"copied to the Flipper and checked {dim('(MD5 ' + md5[:8] + '…)')}")
    fl.s.close()
    say("\nNow charge the FM-1. It runs on its own battery during recovery, and a write on a low battery can fail. "
        "Leave it on USB power for 30 minutes or more.")
    pause("Press Enter when the FM-1 is charged.")

def step_key_and_restore():
    step(4)
    say(bold("Read all of this. The next screen starts the Mac side."))
    say()
    say(f"{bold('A. Flipper')}\n"
        "  1. Unplug the Flipper from the computer and from every charger.\n"
        "  2. Make sure  GPIO ▸ 5V on GPIO  is OFF.\n"
        "  3. Unplug every cable from the FM-1. Slide its power switch to OFF.\n"
        "  4. On the Flipper open  Apps ▸ Tools ▸ FM1 Recovery.\n"
        "  5. Press RIGHT. The screen must show  H3 L0.  (If not, stop: the pins are not free.)\n"
        "  6. Connect a USB-C data cable between the Flipper and the FM-1. Press OK.\n"
        "  7. Slide the FM-1 power switch to ON. Wait until the Flipper says it is finished.\n"
        "  8. Pull the cable end from the Flipper and plug it into this computer.\n"
        "     Do NOT turn the FM-1 off.")
    say()
    say("The script waits up to 10 minutes for the FM-1 to show up as 4C4A:8057 (WL82 UBOOT1.00). "
        "Start it first, then do A.1 to A.8.")
    if not yes("Start the Mac side now?"):
        raise Stop("")
    say("\nThe next line asks for your password (sudo). macOS must hand the chip to this script.\n")
    if subprocess.call(["sudo", "-v"]):
        raise Stop("sudo failed.")
    step(5)
    os.makedirs(BACKUPS, exist_ok=True)
    say("What happens now: the script reads the whole flash and saves a backup, tests that the FM-1 boot head is "
        "M-VAVE's, and then ASKS you before it writes. You answer  yes  or press Ctrl-C.\n")
    packages = os.path.join(HOME, "files")
    before = set(glob.glob(os.path.join(packages, "fm1-backup-*.bin")))
    rc = subprocess.call(["sudo", VPY, os.path.join(packages, "fm1_rescue.py"),
                          os.path.join(packages, "FM-1-V15.fwsc"), os.path.join(packages, "FM-1-V16.fwsc"),
                          "--ask", "--wait", "600"])
    for f in sorted(set(glob.glob(os.path.join(packages, "fm1-backup-*.bin"))) - before):
        dest = os.path.join(BACKUPS, os.path.basename(f))
        shutil.move(f, dest)
        ok(f"backup saved: {dest}")
        say("Keep it. It holds your projects and sounds. Do not put it in a public place.")
    if rc:
        say()
        bad("The rescue did not finish.")
        say("• Nothing found: do A.1 to A.8 again. Check the Flipper screen and the trace files in "
            "/ext/apps_data/fm1_boot_key/ on its SD card.\n"
            "• The tool refused: it protects you. It does not write when the chip, the flash or the boot head is unknown. "
            "Keep the backup and ask for help with the full output.\n"
            "• A write stopped half-way: the ROM mode is still there. Run the script again.")
        raise Stop("")

def verify(wait=60):
    """is the FM-1 back, and what does it say it is?"""
    base = os.path.join(HOME, "files")
    spin(wait, "waiting for the FM-1 to come back on USB", until=lambda: fm1_state()[0] in ("normal", "loader"))
    state, name = fm1_state()
    if state == "none":
        bad("The FM-1 is not on USB. Switch it off and on. Wait 10 seconds. Run: fm1_lazarus.py verify")
        return False
    ok(f"USB shows: {name}")
    if state == "rom":
        bad("It is still in ROM mode: the new firmware is not running.")
        return False
    time.sleep(3)
    r = run([VPY, "-B", os.path.join(base, "fm1_install.py"), "--info"], cwd=base)
    out = (r.stdout + r.stderr).strip().splitlines()
    line = next((l for l in out if "[" in l and "]" in l), out[-1] if out else "")
    if re.match(r"FM-1_\d+\s+\[running\]", line):
        ok(f"identity: {bold(line.strip())}")
        return True
    warn(f"The identity is not confirmed. The tool said: {line or 'nothing'}")
    return False

def step_verify():
    step(6)
    say("A recovery counts only when BOTH are true: the FM-1 shows its screen, and it reports its identity.\n")
    good = verify()
    say()
    screen = yes("Does the FM-1 show its screen and lit keys now?")
    say()
    if good and screen:
        print(green(bold("  ✔ RECOVERED.")) + " Stock firmware is running.\n")
        say("What next:\n"
            "• Install the firmware you want with its own installer. Charge the FM-1 first.\n"
            "• If you had a custom firmware, your old projects are in the backup file. Stock firmware may show "
            "them wrong. Do not save new projects until you decide.\n"
            f"• Backups: {BACKUPS}")
        say("\nThanks to merthsoft (the Flipper app), Charles Vestal, Leo Kuroshita and Andrey Grigoryev, whose "
            "tools did the real work. Run  fm1_lazarus.py credits  for the list.")
    else:
        warn("Not confirmed. Do not install anything yet.")
        say("Run  python3 fm1_lazarus.py verify  after a power cycle. If the FM-1 shows the Felucca update loader, "
            "run your installer to finish the update. If it stays dark, run this script again: the ROM mode is always available.")

# ----------------------------------------------------------------------------- commands
def credits():
    print()
    say(bold("Credits") + " - fm1-lazarus only guides you. These people did the real work:\n")
    for who, what, url in (
            ("merthsoft", "FM1 Recovery, the Flipper Zero app (Unlicense). Copied here without change.", "github.com/merthsoft/flipper-fm1-recovery"),
            ("Charles Vestal, hugelton", "fm1_rescue.py, the ROM-mode backup and restore tool (MPL-2.0)", "github.com/hugelton/felucca-bsp"),
            ("Leo Kuroshita (kurogedelic)", "FM-1 Transporter: the ROM key, the protocol and the write policy (MIT)", "github.com/kurogedelic/FM-1-transporter"),
            ("Charles Vestal", "fm1-base: the installer used to read the identity (MPL-2.0)", "github.com/charlesvestal/fm1-base"),
            ("Andrey Grigoryev (kagaimiq)", "jl-uboot-tool and the RAM flash loader (MIT)", "github.com/kagaimiq/jl-uboot-tool"),
            ("M-VAVE", "the FM-1 and its stock firmware", "m-vave.com")):
        print(f"  {bold(who)}\n    {what}\n    {dim(url)}\n")

def doctor():
    print()
    ok(f"{platform.platform()}  Python {platform.python_version()}")
    for t in ("sudo", "ioreg" if sys.platform == "darwin" else "lsusb"):
        (ok if shutil.which(t) else warn)(f"{t}: {shutil.which(t) or 'not found'}")
    state, name = fm1_state()
    labels = {"none": "no FM-1 on USB (dead, or not powered)", "rom": "ROM download mode (4C4A:8057)",
              "loader": "Felucca update loader (1209:0002)", "normal": "running firmware (1209:0001)"}
    (warn if state == "none" else ok)(f"FM-1: {labels[state]}" + (f" [{name}]" if name else ""))
    p = flipper_port()
    (ok if p else info)(f"Flipper: {p or 'not connected'}")
    ok(f"work folder {HOME}  {dim('(delete it to start clean)')}")

def main():
    ap = argparse.ArgumentParser(prog="fm1_lazarus.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("command", nargs="?", default="guide", choices=("guide", "doctor", "verify", "credits"))
    ap.add_argument("--force", action="store_true", help="go on even if the FM-1 shows on USB")
    ap.add_argument("--sdk-url", help="ufbt SDK zip for a Flipper firmware other than Momentum (untested)")
    ap.add_argument("--no-flipper-check", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--version", action="version", version=VERSION)
    args = ap.parse_args()
    try:
        if args.command == "doctor":
            doctor()
            return 0
        if args.command == "credits":
            credits()
            return 0
        fresh = not os.environ.get("FM1_LAZARUS_RESTARTED")
        if fresh:
            banner()
        if args.command == "guide" and fresh:
            say("\nThis script guides you step by step. It changes the FM-1 only at the very end of Step 5, "
                "after a full backup, and only if you type  yes.\n"
                "It is unofficial. Use it at your own risk.")
            if not yes("Do you understand and want to continue?"):
                raise Stop("")
        ensure_venv()
        if args.command == "verify":
            return 0 if verify(wait=1) else 1
        state = step_check(args.force)
        step_tools()
        if state != "rom":
            step_flipper(args)
        step_key_and_restore()
        step_verify()
        return 0
    except Stop as e:
        if str(e):
            print()
            say(str(e))
        print()
        return 1
    except KeyboardInterrupt:
        print("\n\n  Stopped. If you did not type 'yes', nothing was written to the FM-1.\n")
        return 130

if __name__ == "__main__":
    sys.exit(main())
