# wow-faction-lock-retry

A single PowerShell script that keeps pressing **Finish** on World of Warcraft's character-create screen until a realm's **faction lock** lifts.

Some realms stop you from making a character of the bigger faction (for example Horde) while that faction is over its limit. The lock comes and goes as players log in and out. Normally you click Finish, get the error, click Okay and try again by hand. This script does that for you about every 1½ minutes and stops as soon as the character is made.

## Requirements

- Windows 10 or 11 with Windows PowerShell 5.1 (built in) or PowerShell 7.
- WoW running on the **character-create screen**, with your character set up (race, class, look, name) and the Finish button ready.
- Any resolution, full screen, borderless or windowed. The script measures WoW's window and scales everything to it.

## Use

1. Download `wow-faction-lock-retry.ps1` into a folder of its own (it writes its log and screenshots next to itself).
2. In WoW, go to the character-create screen and set the character up. Leave it there.
3. Open PowerShell in that folder and run:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\wow-faction-lock-retry.ps1
   ```

   For a single try, add `once`:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\wow-faction-lock-retry.ps1 once
   ```

4. Leave the PC alone. **The script brings WoW to the front and moves the mouse on every try**, so don't use the PC while it runs.

### Stopping it

- Create an empty file named `STOP` in the script's folder, or
- stop the process whose ID is in `pid.txt`, or
- press Ctrl+C in its PowerShell window.

It also stops by itself when:

| Situation | What it does |
|---|---|
| The character was made (the create screen is gone) | Saves `SUCCESS-tryN.png` and stops |
| WoW is not on the create screen before a try | Saves `CHECK-tryN.png` and stops (so it never clicks in the wrong place) |
| WoW is closed | Stops |

## What each try does

1. Brings WoW to the front.
2. Takes a screenshot of WoW's window.
3. If an old error dialog is still up, clicks its **Okay**.
4. Checks that the **Back** button is visible (proof it is on the create screen).
5. Clicks **Finish**.
6. Watches for up to 12 seconds:
   - error dialog appears → clicks **Okay**, logs "faction locked", waits 72–93 seconds, tries again;
   - create screen goes away → success.

## Files it writes (next to the script)

| File | What |
|---|---|
| `log.txt` | One line per try with the time and the result |
| `pid.txt` | Process ID, to stop it |
| `last.png` | The most recent screenshot |
| `lastfail.png` | The last "faction locked" screen |
| `SUCCESS-tryN.png` / `CHECK-tryN.png` | Screen at the moment it stopped |

While running, it also keeps the PC and display from going to sleep. That ends when the script ends.

## How it finds the buttons

WoW's Finish, Back and Okay buttons are dark red. The script looks for dark-red pixels (red > 60, green < 25, blue < 25) inside three search boxes:

| Button | Box (fraction of WoW's window: left, top, right, bottom) |
|---|---|
| Okay (error dialog) | 0.430, 0.472, 0.570, 0.583 |
| Finish | 0.840, 0.903, 1.000, 1.000 |
| Back | 0.012, 0.903, 0.156, 1.000 |

The boxes are fractions of the window, so they move with the resolution. The click goes to the **average position** of all red pixels found in the box, which is the middle of the button. A button counts as present when enough red pixels are found. The sampling step and the threshold scale with the window size, so the result is the same at 720p, 1080p, 1440p or 4K. It was tested on a real screenshot resized to 1280×720, 1920×1080, 2560×1440 and 3840×2160: all three buttons were found at the same relative position each time.

If your UI is scaled very differently, or uses a UI addon that moves these buttons, edit the `$BOX` numbers near the top of the script.

Windows display scaling (125 %, 150 %) is handled: the script asks Windows for real pixel coordinates.

## Troubleshooting

- **"not on the create screen before clicking"**: WoW was not on the create screen, or the Back button is hidden. Open `CHECK-tryN.png` to see what the script saw.
- **"Finish button not found/greyed"**: the name is missing or taken, or Finish is greyed out. Fix it in WoW; the script keeps trying.
- **"click missed?"**: no error and no success after 12 s. It tries again. If this repeats, check `last.png` and the `$BOX` values.
- **"running scripts is disabled on this system"**: use the `-ExecutionPolicy Bypass` form shown above. It applies to that one run only.

## Note

This only clicks the game's own buttons, the same way you would by hand, at a slow pace. Whether automated clicking is allowed is up to the rules of the server you play on. Use it at your own risk.

## License

MIT, see [LICENSE](LICENSE).
