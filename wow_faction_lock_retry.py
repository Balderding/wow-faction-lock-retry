#!/usr/bin/env python3
"""Keep pressing Finish on WoW's character-create screen until a realm's faction lock lifts.

Works on Windows and macOS, at any resolution, full screen or windowed.

Usage:
    python wow_faction_lock_retry.py          keep trying (about every 72-93 s)
    python wow_faction_lock_retry.py once     one try
    python wow_faction_lock_retry.py test IMAGE.png
                                              show what the button finder sees in a
                                              screenshot (clicks nothing)

Stop: create a file named STOP next to this script, press Ctrl+C,
or slam the mouse into a screen corner (pyautogui fail-safe).
"""
import datetime
import os
import random
import subprocess
import sys
import time

import mss
import pyautogui
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "log.txt")
STOP = os.path.join(HERE, "STOP")
IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform.startswith("win")
# Window title (Windows) / app name (macOS) to look for. Override only for testing.
WOW_NAME = os.environ.get("WOW_WINDOW_NAME", "World of Warcraft")

# Search boxes as fractions of WoW's window (left, top, right, bottom).
# Measured at 2560x1440; WoW keeps this UI in the same place relative to the window.
BOX = {
    "okay":   (0.4297, 0.4722, 0.5703, 0.5833),  # Okay button of the error dialog (centre)
    "finish": (0.8398, 0.9028, 1.0000, 1.0000),  # Finish button (bottom right)
    "back":   (0.0117, 0.9028, 0.1563, 1.0000),  # Back button (bottom left) = create screen is up
}
REF_AREA = 2560 * 1440
MIN_REF = 150  # red samples needed to count as a button, at 2560x1440 with a 4 px step

pyautogui.FAILSAFE = True   # mouse into a screen corner aborts
pyautogui.PAUSE = 0.05


def log(msg):
    line = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


# ---------------------------------------------------------------- window: Windows
if IS_WIN:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    try:  # real pixels even with display scaling (125 %, 150 % ...)
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        user32.SetProcessDPIAware()

    def _find_hwnd():
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def cb(hwnd, _):
            if user32.IsWindowVisible(hwnd):
                n = user32.GetWindowTextLengthW(hwnd)
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                if buf.value.startswith(WOW_NAME):
                    found.append(hwnd)
            return True

        user32.EnumWindows(cb, 0)
        return found[0] if found else None

    def find_wow():
        """Return (left, top, width, height) of WoW's game picture, or None."""
        hwnd = _find_hwnd()
        if not hwnd:
            return None
        r = wintypes.RECT()
        user32.GetClientRect(hwnd, ctypes.byref(r))
        p = wintypes.POINT(0, 0)
        user32.ClientToScreen(hwnd, ctypes.byref(p))
        w, h = r.right - r.left, r.bottom - r.top
        if w < 100 or h < 100:
            return None
        return (p.x, p.y, w, h)

    def focus_wow():
        hwnd = _find_hwnd()
        if hwnd:
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            user32.SetForegroundWindow(hwnd)
            time.sleep(0.6)

    def keep_awake(on):
        # ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000003 if on else 0x80000000)

# ---------------------------------------------------------------- window: macOS
elif IS_MAC:
    import Quartz

    _caffeinate = None

    def find_wow():
        """Return (left, top, width, height) in points of WoW's window, or None."""
        wins = Quartz.CGWindowListCopyWindowInfo(
            Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements,
            Quartz.kCGNullWindowID)
        best = None
        for w in wins:
            owner = w.get("kCGWindowOwnerName", "") or ""
            if not owner.startswith(WOW_NAME) or w.get("kCGWindowLayer", 0) != 0:
                continue
            b = w["kCGWindowBounds"]
            box = (int(b["X"]), int(b["Y"]), int(b["Width"]), int(b["Height"]))
            if box[2] >= 100 and box[3] >= 100 and (best is None or box[2] * box[3] > best[2] * best[3]):
                best = box
        if best is None:
            return None
        # A windowed game has a title bar; the game picture is below it.
        # Full screen has none. Title bar height is ~28 pt when present.
        x, y, w, h = best
        screen_h = Quartz.CGDisplayBounds(Quartz.CGMainDisplayID()).size.height
        if h < screen_h - 1 and h > 200:
            tb = 28
            return (x, y + tb, w, h - tb)
        return best

    def focus_wow():
        for name in dict.fromkeys((WOW_NAME, "World of Warcraft", "World of Warcraft Classic")):
            r = subprocess.run(["osascript", "-e", f'tell application "{name}" to activate'],
                               capture_output=True)
            if r.returncode == 0:
                break
        time.sleep(0.8)

    def keep_awake(on):
        global _caffeinate
        if on and _caffeinate is None:
            _caffeinate = subprocess.Popen(["caffeinate", "-dimsu", "-w", str(os.getpid())])
        elif not on and _caffeinate is not None:
            _caffeinate.terminate()
            _caffeinate = None

else:
    sys.exit("This script supports Windows and macOS.")


# ---------------------------------------------------------------- button finding
def scale(w, h):
    """Sampling step and threshold for an image of w x h pixels."""
    k = ((w * h) / REF_AREA) ** 0.5
    step = max(1, round(4 * k))
    minimum = max(10, int(MIN_REF * ((4 * k) / step) ** 2))
    return step, minimum


def find_red(img, frac, step):
    """Count dark-red pixels in a box; return (count, avg_x, avg_y) in image pixels."""
    w, h = img.size
    x0, y0 = int(frac[0] * w), int(frac[1] * h)
    x1, y1 = min(int(frac[2] * w), w), min(int(frac[3] * h), h)
    px = img.load()
    n = sx = sy = 0
    for y in range(y0, y1, step):
        for x in range(x0, x1, step):
            r, g, b = px[x, y][:3]
            if r > 60 and g < 25 and b < 25:
                n += 1
                sx += x
                sy += y
    return (n, sx // n, sy // n) if n else (0, 0, 0)


def analyse(img):
    step, minimum = scale(*img.size)
    found = {k: find_red(img, BOX[k], step) for k in BOX}
    return found, minimum


class Screen:
    """One look at WoW: screenshot + found buttons, with clicks mapped back to screen points."""

    def __init__(self, area, save_as):
        left, top, w, h = area
        with mss.mss() as sct:
            shot = sct.grab({"left": left, "top": top, "width": w, "height": h})
        self.img = Image.frombytes("RGB", shot.size, shot.rgb)
        self.img.save(save_as)
        # On a Retina Mac the picture has more pixels than the area has points.
        self.sx = self.img.width / w
        self.sy = self.img.height / h
        self.left, self.top = left, top
        self.found, self.min = analyse(self.img)

    def has(self, name):
        return self.found[name][0] >= self.min

    def click(self, name):
        _, x, y = self.found[name]
        pyautogui.click(self.left + x / self.sx, self.top + y / self.sy)


def look():
    area = find_wow()
    if not area:
        return None
    return Screen(area, os.path.join(HERE, "last.png"))


def copy_last(name):
    Image.open(os.path.join(HERE, "last.png")).save(os.path.join(HERE, name))


def attempt(n):
    if not find_wow():
        log("WoW is not running (no World of Warcraft window found)")
        return "gone"
    focus_wow()
    s = look()
    if s and s.has("okay"):  # clear a leftover error
        s.click("okay")
        time.sleep(2)
        s = look()
    if not s or not s.has("back"):
        copy_last(f"CHECK-try{n}.png")
        log(f"try {n} : not on the create screen before clicking. Stopping. See CHECK-try{n}.png")
        return "stop"
    if not s.has("finish"):
        log(f"try {n} : Finish button not found/greyed, will retry")
        return "retry"
    s.click("finish")
    for _ in range(6):
        time.sleep(2)
        s = look()
        if not s:
            return "gone"
        if s.has("okay"):
            copy_last("lastfail.png")
            s.click("okay")
            log(f"try {n} : faction locked (error shown, clicked Okay)")
            return "locked"
        if not s.has("back"):
            time.sleep(3)
            s = look()
            if s and not s.has("back") and not s.has("okay"):
                copy_last(f"SUCCESS-try{n}.png")
                log(f"try {n} : SUCCESS - create screen is gone, character made. Stopping. "
                    f"See SUCCESS-try{n}.png")
                return "success"
    log(f"try {n} : no error and still on create screen after 12 s (click missed?), will retry")
    return "retry"


def test_image(path):
    img = Image.open(path).convert("RGB")
    found, minimum = analyse(img)
    step, _ = scale(*img.size)
    print(f"{path}: {img.width}x{img.height}, step {step}, threshold {minimum}")
    for k, (n, x, y) in found.items():
        state = "FOUND" if n >= minimum else "not found"
        where = f" at {x},{y} ({x / img.width:.3f}, {y / img.height:.3f})" if n else ""
        print(f"  {k:6s} {state:9s} red samples {n}{where}")


def main():
    args = sys.argv[1:]
    if args[:1] == ["test"]:
        for p in args[1:] or sys.exit("usage: test IMAGE.png [...]"):
            test_image(p)
        return
    if args[:1] == ["once"]:
        attempt(0)
        return

    keep_awake(True)
    with open(os.path.join(HERE, "pid.txt"), "w") as f:
        f.write(str(os.getpid()))
    log(f"started (pid {os.getpid()})")
    n = 0
    try:
        while True:
            if os.path.exists(STOP):
                log("STOP file found, exiting")
                os.remove(STOP)
                break
            n += 1
            if attempt(n) in ("success", "stop", "gone"):
                break
            wait = 60 + random.randint(12, 33)  # 72-93 s
            log(f"next try in {wait} s")
            for _ in range(wait):
                if os.path.exists(STOP):
                    break
                time.sleep(1)
    except (KeyboardInterrupt, pyautogui.FailSafeException):
        log("stopped by the user")
    finally:
        keep_awake(False)
        log("exited")


if __name__ == "__main__":
    main()
