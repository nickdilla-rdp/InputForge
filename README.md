# InputForge

**Free, open-source input remapping for Windows.** An independent project, not affiliated with reWASD or Microsoft.

## v0.1.0 — developer preview

- Read up to four XInput controller slots (one selected at a time).
- Map controller buttons, triggers and left stick directions to keyboard keys, mouse buttons or simultaneous key combinations.
- Hold, toggle and turbo modes.
- Right-stick mouse movement, adjustable radial dead zone, response exponent, speed and vertical inversion.
- Live controller monitor, editable local profile, JSON import/export.
- Mapping starts disabled and requires explicit enabling. Disconnection and normal exit release outputs.
- No telemetry, accounts, network requests, elevation or bundled drivers.

This first milestone is **not** yet a full replacement for reWASD. The mapping engine is unit-tested; compatibility with physical Windows hardware still needs verification. Output via SendInput does not suppress the original controller input, and some games may not accept synthetic input. Do not use remapping where game rules prohibit it.

## Run from source (Windows 10/11)
Install a supported Python 3.12 distribution from python.org with Tkinter, then in the project folder:

```powershell
py -3.12 -m inputforge
```

Select your controller slot under Input monitor, edit the profile, then click **Enable mapping**. Test in Notepad before using a game. To stop, click Disable mapping or press F8/Escape while the app is focused. Unplugging the controller also stops mapping. If abnormal shutdown leaves a key pressed, tap/release it physically.

## Build a portable executable
```powershell
py -3.12 -m pip install -r requirements-build.txt
py -3.12 -m PyInstaller --noconfirm --clean --onefile --windowed --name InputForge launch.py
```
Output: `dist/InputForge.exe`. GitHub Actions is configured to build on Windows and upload an artifact. The executable is unsigned until a code-signing process is established.

## Test
```sh
python -m unittest discover -s tests -v
```

## Roadmap
See [ROADMAP.md](ROADMAP.md). InputForge is MIT-licensed and welcomes contributions.

## API references
- [Microsoft XInput](https://learn.microsoft.com/en-us/windows/win32/api/xinput/)
- [Microsoft SendInput](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendinput)
