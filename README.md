# Magio Remote Bridge

Use a TV remote control with a Windows PC – browse the web, control YouTube and other players,
move the mouse pointer and type with your voice, all from the sofa.

It works with Bluetooth and USB remotes that send media / consumer-control buttons (the kind
that pairs with Windows as a “remote control” or “consumer control device”). It was made for the
Telekom **Magio Remote L**, but nothing is tied to that model: you pick your remote in the app and
map its buttons yourself.

![icon](rb/assets/app.png)

![Buttons](docs/screenshots/buttons.png)

<details>
<summary>More screenshots</summary>

![Setup](docs/screenshots/setup.png)
![Voice typing](docs/screenshots/voice.png)
![Options](docs/screenshots/options.png)

</details>

## Features

- **Any button, any action** – keys and shortcuts, media keys, web pages, programs, sleep / lock,
  mouse clicks, or several steps in a row. Separate actions for a short press and for holding a button,
  auto-repeat for arrows.
- **Home Assistant and web requests** – switch lights, run scenes and scripts, or call any REST API /
  webhook from a button.
- **Button layouts** – when you choose your remote, pick a ready-made layout for a known remote
  (e.g. Magenta L remote), the common buttons that work with most remotes, or start empty and map everything yourself.
- **Press, hold or press twice** – up to three actions per button, plus separate ones for cursor mode.
- **Interactive mapping** – click “Map a button…”, press the button on the remote, choose what it does.
- **Cursor mode** – the arrows move the mouse pointer (with acceleration), OK clicks, hold OK for a
  right click, channel buttons scroll.
- **Voice typing** – for Android-TV style remotes with a microphone (ATVV voice service): press the
  Assistant button, speak, and the text is typed where the cursor is (Google speech recognition,
  many languages). The Assistant button is taken over, so Windows and browsers do not open a search.
- **On-screen messages** – volume level bar, cursor mode on/off and important actions (full screen,
  next video, opening a page…) are shown briefly on the screen you are looking at.
- **Keyboard-layout aware** – numbers and symbols are typed correctly on any layout (e.g. Slovak, Czech, French).
- **Settings window** with built-in help, sharp on high-DPI screens and TVs, moves between monitors
  with different scaling.
- **Backup** – export / import all settings to a file.
- **Runs in the background** – tray icon, starts at sign-in, restarts itself if it ever stops.

## Requirements

- Windows 10 or 11 (64-bit)
- A remote paired with Windows (Bluetooth) or with its USB receiver plugged in
- Internet connection for voice typing

## Installing

1. Download `MagioRemoteBridge-1.0.exe` from the [releases](https://git.kjubounmedia.com/kubonm/magio-remote-bridge/releases).
2. Double-click it. The app unpacks itself to the temporary folder and opens its setup window.
3. Click **Install** and allow the Windows prompt. A progress bar shows the installation; at the end click **Open settings**.

The app is copied to `C:\Program Files\Magio Remote Bridge`, added to the Start menu and to
*Settings → Apps → Installed apps*, and registered as a background task that starts when you sign in
(and restarts if it stops). The downloaded file can be deleted afterwards.

To use it without installing, click **Run without installing** instead; it then runs until you quit it or sign out. Running a newer version's exe offers **Update**, which keeps your settings.

### Uninstalling

*Settings → Apps → Installed apps → Magio Remote Bridge → Uninstall.* Your settings in
`%APPDATA%\Magio Remote Bridge` are kept; delete that folder to remove them too.

## Getting started

1. Pair the remote: *Windows Settings → Bluetooth & devices → Add device*.
2. Open **Magio Remote Bridge** from the Start menu (or double-click the tray icon).
3. On the **Remote** tab select your remote and click **Use this remote**. The dot at the top turns green.
4. Choose a button layout: ready-made (known remotes), common buttons, or empty.
5. Press buttons. Change anything on the **Buttons** tab or with **Map a button…**.

While the settings window is in front, pressing a button on the remote only selects it in the list,
so you can safely find out which button is which.

The **Help** tab in the app explains everything in detail: actions, cursor mode, voice typing,
useful YouTube keys and troubleshooting.

## Actions

| Action | Example |
|---|---|
| Key or shortcut | `Enter`, `Ctrl+W`, `Alt+Tab`, `F11`, `K`, `5` |
| Media / volume | `MediaPlayPause`, `MediaNext`, `VolumeUp`, `VolumeMute` |
| Web page | `https://www.youtube.com` |
| Program | `"C:\Program Files\App\app.exe" --option` |
| System | `Sleep`, `Lock`, `MonitorOff` |
| Mouse | `CursorMode`, `LeftClick`, `RightClick`, `DoubleClick`, `ScrollUp`, `PointerUp` |
| Home Assistant | `ha:light.toggle light.living_room`, `ha:scene.turn_on {"entity_id": "scene.movie"}` |
| Web request | `request:{"method": "POST", "url": "https://…/api/webhook/tv", "body": {"x": 1}}` |
| Voice | `Voice`, `Ctrl+L ; voice:https://www.youtube.com/results?search_query={q}` |
| Several steps | separate with ` ; `, e.g. `Ctrl+L ; Voice` |

## Files

| What | Where |
|---|---|
| Program | `C:\Program Files\Magio Remote Bridge` |
| Settings | `%APPDATA%\Magio Remote Bridge\config.json` |
| Log | `%APPDATA%\Magio Remote Bridge\agent.log` |

## Building from source

Requires Python 3.11+ (tested with 3.14).

```powershell
.\build.ps1 -Python python
```

The script creates a virtual environment and builds with PyInstaller in
`%LOCALAPPDATA%\MagioRemoteBridge-build` (so the sources can be on a network drive),
then packs the app into one file, `release\MagioRemoteBridge-<version>.exe`.

To run from source without building:

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\pythonw main.py            # settings window
.venv\Scripts\pythonw main.py --agent    # background agent only
```

### Command line

| Argument | |
|---|---|
| *(none)* | installed: settings window; downloaded copy: setup window |
| `--settings` | settings window (starts the agent if it is not running) |
| `--agent` | background agent with automatic restart |
| `--install` | install to Program Files with a progress window (asks for administrator rights) |
| `--uninstall` | remove the installation |

### Project layout

| File | Purpose |
|---|---|
| `main.py` | entry point |
| `rb/agent.py` | background agent: reads the remote, tray icon, voice, status |
| `rb/engine.py` | press / hold / repeat logic and cursor mode |
| `rb/actions.py` | action syntax and execution (keyboard, mouse, programs…) |
| `rb/webreq.py` | web requests and Home Assistant |
| `rb/devices.py` | finding remotes (HID consumer-control devices) |
| `rb/voice.py`, `rb/adpcm.py` | remote microphone (ATVV over Bluetooth LE) and speech recognition |
| `rb/gui.py`, `rb/helptext.py` | settings window and built-in help |
| `rb/osd.py`, `rb/volume.py` | on-screen messages and volume bar |
| `rb/install.py`, `rb/setup_ui.py` | install / uninstall steps and their windows, background task |
| `rb/usages.py` | names and defaults of standard remote buttons |
| `rb/layouts.py` | ready-made button layouts for known remotes (add yours here) |
| `rb/theme.py` | the window theme |
| `tools/make_icon.py` | generates the icon |
| `tools/make_exe.ps1`, `tools/launcher.cs` | pack the built app into one self-unpacking exe |

### How it works

The remote is read as an HID device (non-exclusively, so Windows keeps its own handling of volume
and media keys). Button codes are standard HID Consumer usages, so most remotes are recognised with
proper names. Actions are sent with `SendInput`.

For voice, the app talks to the remote's Android-TV voice service over Bluetooth LE: it puts the
remote into a mode where the Assistant button is reported only to the app, and records 8 kHz
IMA-ADPCM audio, which is sent to Google's speech recognition.

## Privacy

Nothing is sent anywhere except the voice recording, which goes to Google's speech recognition
only while you are using voice typing.

---

Copyright © 2026 made by kjubounmedia (https://kjubounmedia.com) & AI
