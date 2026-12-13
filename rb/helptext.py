HELP = """
# Getting started
- Pair your remote in Windows Settings → Bluetooth & devices (or plug in its USB receiver). Press a button on the remote if Windows asks for it.
- Open the “Remote” tab, select the remote and click “Use this remote”. The dot at the top of this window turns green.
- Choose a button layout (the app asks right after you pick the remote; later: Buttons → Layout…):
  – Ready-made – for remotes the app knows (e.g. Magenta L remote). Everything is set up.
  – Common buttons – arrows, OK, back, home, volume, channel, numbers… with sensible actions; works with most remotes.
  – Empty – nothing is set up; press the buttons and choose what each one does.
- Change anything on the “Buttons” tab.

The app runs in the background with an icon in the notification area (next to the clock). Right-click it for Settings, Cursor mode, Pause and Quit.

# Mapping buttons
## The quick way
Click “Map a button…”, press a button on the remote and choose what it should do. Use “Save and map another” to go through all buttons one after another.

## In the list
While this window is in front, pressing a button on the remote only selects it in the list – it does nothing else, so you can safely try any button. Buttons you press for the first time are added to the list automatically.

Each button can do two things:
- When pressed – runs immediately (or when you let go, if the button also has a hold action).
- When held – runs after the button has been held for a moment (Options → Timing).
- When pressed twice – runs when you press the button twice quickly. A button with this action waits a moment after a single press (Options → Timing → Double press within) to see whether a second press follows; buttons without it react at once.

“Repeat while held” makes a button act like a keyboard key: hold an arrow and it keeps moving.

## Choosing an action
Click “Change…” next to an action. You can pick from ready-made lists (Navigation, Media, Browser, YouTube, Cursor, System, Voice), record a keyboard shortcut, enter a web page, choose a program, call Home Assistant or send a web request.

Actions can also be typed by hand:
- A key or shortcut: `Enter`, `Ctrl+W`, `Alt+Tab`, `F11`, `K`, `5`.
- Media and volume: `MediaPlayPause`, `MediaNext`, `VolumeUp`, `VolumeMute`.
- Open a web page: `https://www.youtube.com`.
- Start a program: `"C:\\Program Files\\App\\app.exe" --option`.
- System: `Sleep`, `Lock`, `MonitorOff`.
- Mouse: `CursorMode`, `LeftClick`, `RightClick`, `ScrollUp`, `PointerUp`, …
- Home Assistant: `ha:light.toggle light.living_room` or `ha:light.turn_on {"entity_id": "light.desk", "brightness_pct": 40}`.
- Web request: `request:{"method": "POST", "url": "https://…", "body": {…}}`.
- Several steps in a row, separated with ` ; ` – for example `Ctrl+L ; Voice`.

# Home Assistant and web requests
A button can switch lights, start scenes or scripts, or call any web API.

Home Assistant: on the “Options” tab enter the address of your Home Assistant (e.g. `http://homeassistant.local:8123`) and a long-lived access token (in Home Assistant: your profile → Security → Long-lived access tokens), then click “Test connection”. Choose an action → “Home Assistant”: pick a service (e.g. `light.toggle`, `scene.turn_on`, `script.turn_on`) and an entity – both lists are filled from your Home Assistant. “Test now” runs it right away.

Web request: choose an action → “Web request” to call any URL – for example a Home Assistant webhook, a smart-plug API or an IFTTT / Node-RED endpoint. Set the method, address, optional headers (one per line, `Name: value`) and a body; a JSON body is sent as `application/json`.

If a request fails, a short message appears on screen and the details are in the log. The token is never written to exported settings files.

Single characters such as `5` or `/` are typed the way your keyboard layout produces them, so numbers work on any layout.

## Buttons Windows already understands
Volume, mute, play/pause, back, home and a few others are also handled by Windows itself. Leave them empty to keep only the Windows behaviour; if you give them an action, both happen.

# Cursor mode
Cursor mode turns the remote into a mouse: the arrows move the pointer (slowly at first, faster the longer you hold them), OK clicks, holding OK right-clicks and the channel buttons scroll.

Switch it on and off with a button mapped to `CursorMode` (by default: hold the Record button, if your remote has one), from the tray icon or with the “Cursor mode” button at the top of this window.

What each button does in cursor mode is set in the “In cursor mode” part of the button editor. Buttons without a cursor-mode action keep working normally. Pointer speed is on the “Options” tab.

# On-screen messages
A short message near the bottom of the screen shows what just happened: the volume level, cursor mode on/off, and actions such as full screen, next video, reload, a page or program being opened. Frequent actions whose effect you see anyway (arrows, seeking, play/pause, clicks) show nothing. Turn them off on the “Options” tab.

# Voice typing
If your remote has a microphone (Android-TV style Bluetooth remotes), press its Assistant / microphone button, wait for the sound and speak. The text is typed wherever the text cursor is; a second sound means it has stopped listening.
- Choose the language on the “Voice” tab.
- Recognition uses Google's online speech service, so it needs an internet connection. The recording is sent to Google only while you use voice typing.
- With “Handle the Assistant button here” on, Windows and browsers no longer react to that button (no search pop-ups).
- Other buttons can use voice too: `Voice` types the text, `Ctrl+L ; voice:https://www.youtube.com/results?search_query={q}` searches YouTube.
- “Play last recording” lets you hear what the microphone picked up.

# Useful keys
## YouTube
`K` play/pause · `J` / `L` back / forward 10 s · `F` full screen · `C` subtitles · `M` mute · `Shift+N` next video · `/` search · `Shift+.` / `Shift+,` faster / slower.

## Web pages
`Tab` and `Shift+Tab` jump between links and buttons, `Enter` opens them, `Space` / `PageDown` scroll, `BrowserBack` goes back. Cursor mode is often the easiest way to use a page made for a mouse.

# Backup and sharing
Options → Backup exports all buttons and options to a file and imports them again – handy for a second PC or to share a set-up for the same remote. When importing, the remote from the file is used only if it is paired with this PC.

# Installing and removing
Install“Install on this PC…” on the “Options” tab (or start it with `--install`). It is copied to Program Files, added to the Start menu and starts automatically when you sign in. Remove it in Windows Settings → Apps → Installed apps. Your settings stay in `%APPDATA%\\Magio Remote Bridge`.

# Troubleshooting
## “Waiting for the remote”
Press any button – Bluetooth remotes go to sleep and wake up on a key press. Check that the remote is connected in Windows Bluetooth settings.

## A button does nothing
Make sure it has an action, and that this window is not in front (while it is, buttons only select themselves here). Check that the app is not paused.

## A new remote is not in the list
Only devices with media / remote-control buttons are listed. Pair it with Windows first, then click “Refresh” on the “Remote” tab.

## The microphone does not work
The “Voice” tab shows whether the microphone is ready. Only Android-TV style voice remotes are supported. Press a button to wake the remote, then try again.

## Sleep and wake
`Sleep` puts the PC to sleep. Whether the remote can wake the PC again depends on the Bluetooth adapter; many cheap adapters cannot.

## Something else
“Options → Show log” opens a log file with details of what the background agent did.
"""
