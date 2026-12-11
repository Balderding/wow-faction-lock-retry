"""Exercise the macOS window, focus, screenshot, Retina and click code with TextEdit standing in for WoW.

Prints a report; exits non-zero only if the code itself breaks (permission limits of the
machine are reported as WARN, not failures). Run on a Mac:
    WOW_WINDOW_NAME=TextEdit python tests/mac_window_check.py
"""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.setdefault("WOW_WINDOW_NAME", "TextEdit")
import pyautogui  # noqa: E402
import wow_faction_lock_retry as w  # noqa: E402

OUT = os.environ.get("CHECK_OUT", os.path.dirname(os.path.abspath(__file__)))
problems, warns = [], []

subprocess.run(["open", "-a", "TextEdit"], check=True)
time.sleep(3)
subprocess.run(["osascript", "-e",
                'tell application "TextEdit"\n'
                '  if (count of documents) = 0 then make new document\n'
                '  set bounds of front window to {200, 150, 1000, 750}\n'
                'end tell'], capture_output=True)
time.sleep(2)

area = w.find_wow()
print("find_wow:", area)
if not area:
    problems.append("find_wow found no TextEdit window")
else:
    x, y, wd, ht = area
    if not (700 <= wd <= 900 and 450 <= ht <= 650):
        warns.append(f"window size {wd}x{ht} differs from the 800x600 asked for")

    w.focus_wow()
    front = subprocess.run(["osascript", "-e",
                            'tell application "System Events" to get name of first process whose frontmost is true'],
                           capture_output=True, text=True).stdout.strip()
    print("frontmost app after focus_wow:", front)
    if front != "TextEdit":
        warns.append(f"frontmost app is {front!r}, not TextEdit")

    s = w.Screen(area, os.path.join(OUT, "mac-window.png"))
    print(f"screenshot {s.img.size}, scale {s.sx:.2f} x {s.sy:.2f}")
    if abs(s.sx - s.sy) > 0.01 or s.sx not in (1.0, 2.0, 3.0):
        warns.append(f"unusual scale {s.sx} x {s.sy}")
    colours = s.img.convert("L").getextrema()
    print("brightness range in screenshot:", colours)
    if colours[0] == colours[1]:
        warns.append("screenshot is one flat colour (Screen Recording permission missing?)")

    # Click mapping: put a fake 'finish' at the window centre and check where the mouse goes.
    s.found["finish"] = (999, s.img.width // 2, s.img.height // 2)
    want = (x + wd / 2, y + ht / 2)
    try:
        s.click("finish")
        time.sleep(0.5)
        got = pyautogui.position()
        print(f"click target {want}, mouse now at {tuple(got)}")
        if abs(got[0] - want[0]) > 3 or abs(got[1] - want[1]) > 3:
            warns.append(f"mouse at {tuple(got)}, wanted {want} (Accessibility permission missing?)")
    except Exception as e:  # noqa: BLE001
        warns.append(f"click raised {type(e).__name__}: {e}")

    # Full 'once' path must stop safely: TextEdit has no Back button -> 'stop'.
    r = w.attempt(99)
    print("attempt() on a non-WoW window returned:", r)
    if r != "stop":
        problems.append(f"attempt() returned {r!r}, expected 'stop' (must never click when not on the create screen)")

subprocess.run(["osascript", "-e", 'tell application "TextEdit" to quit saving no'], capture_output=True)
for m in warns:
    print("WARN", m)
for m in problems:
    print("FAIL", m)
print("RESULT:", "PASS" if not problems else "FAILED", f"({len(warns)} warnings)")
sys.exit(1 if problems else 0)
