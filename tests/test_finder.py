"""Button-finder test on synthetic create screens at many resolutions (no game, no clicks).

Draws dark-red Back / Finish / Okay buttons where WoW puts them, then checks that the
finder sees exactly the right buttons and puts the click inside each one.
Run: python tests/test_finder.py
"""
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import wow_faction_lock_retry as w  # noqa: E402

RED = (150, 12, 10)
BG = (40, 34, 30)
# Button rectangles as fractions (left, top, right, bottom), measured from a real 2560x1440 screen.
BUTTONS = {
    "back":   (0.018, 0.932, 0.142, 0.962),
    "finish": (0.858, 0.932, 0.982, 0.962),
    "okay":   (0.461, 0.515, 0.539, 0.541),
}
SCREENS = {
    "create": ("back", "finish"),
    "error":  ("back", "okay"),
    "made":   (),
}
SIZES = [(1280, 720), (1440, 900), (1920, 1080), (2560, 1440), (2560, 1600),
         (2880, 1800), (3024, 1964), (3440, 1440), (3840, 2160), (5120, 2880)]


def make(size, buttons):
    img = Image.new("RGB", size, BG)
    d = ImageDraw.Draw(img)
    W, H = size
    for b in buttons:
        l, t, r, bt = BUTTONS[b]
        d.rectangle([l * W, t * H, r * W, bt * H], fill=RED)
    return img


def main():
    fails = 0
    for size in SIZES:
        for screen, present in SCREENS.items():
            found, minimum = w.analyse(make(size, present))
            for b in BUTTONS:
                n, x, y = found[b]
                seen = n >= minimum
                ok = seen == (b in present)
                if ok and seen:
                    l, t, r, bt = BUTTONS[b]
                    W, H = size
                    ok = l * W <= x <= r * W and t * H <= y <= bt * H
                if not ok:
                    fails += 1
                    print(f"FAIL {size[0]}x{size[1]} {screen}: {b} n={n} min={minimum} at {x},{y}")
        print(f"ok   {size[0]}x{size[1]}")
    print(f"{'PASS' if not fails else 'FAILED'}: {len(SIZES) * len(SCREENS) * len(BUTTONS)} checks, {fails} failed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
