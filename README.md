# Clawdmeter XuanFang

A desktop Claude API usage monitor for the **XuanFang / Turing Smart Screen 3.5" Type-C** USB LCD display.

Polls the Anthropic API for your Claude Code usage data and renders it in real-time on the display sitting on your desk — no microcontroller required.

![Usage Screen](screenshots/usage.png) ![Splash Screen](screenshots/splash.png) ![Status Screen](screenshots/status.png)

## Features

- **Real-time usage tracking** — session and weekly utilization with color-coded progress bars (green < 50%, amber 50–79%, red 80%+)
- **Reset countdown** — shows time until your rate limit window resets
- **Pixel-art animations** — 13 animated Clawd creatures from [claudepix](https://claudepix.vercel.app), grouped by usage intensity (idle, normal, active, heavy)
- **Auto-cycling** — animations rotate every 5 seconds within the active usage group
- **Display rotation** — rotate 90 degrees at a time via keyboard
- **System tray** — minimize to tray and keep the display running in the background
- **Windows executable** — double-click `Clawdmeter.exe`, no Python required

## Requirements

- **Display**: XuanFang 3.5" Type-C USB LCD (also sold as "Turing Smart Screen 3.5")
- **OS**: Windows 10/11
- **Claude Code**: logged in (the app reads your OAuth token from `~/.claude/.credentials.json`)

## Quick Start

### Option A: Run from source

```bash
pip install -r requirements.txt
python main.py --port COM3
```

### Option B: Windows executable

Download `Clawdmeter.exe` from [Releases](../../releases) and double-click. No Python installation needed.

> **Important:** Close the Turing Smart Screen Monitor app first — it locks the COM port.

### Finding your COM port

1. Open Device Manager (`devmgmt.msc`)
2. Expand "Ports (COM & LPT)"
3. Look for "USB Serial Device (COMx)"
4. Use that port number: `python main.py --port COMx`

## Usage

### Command-line options

```
python main.py                                # default: COM3, brightness 80%
python main.py --port COM4                    # different serial port
python main.py --brightness 50                # brightness 0-100
python main.py --poll-interval 30             # poll API every 30s (default: 60)
python main.py --gui                          # GUI window + system tray
```

### Keyboard shortcuts

| Key | Action |
|-----|--------|
| **Space / Enter** | Toggle between splash and last screen |
| **Tab** | Cycle between Usage and Status screens |
| **R** | Rotate display 90 degrees |
| **N** | Next animation (on splash screen) |
| **Q** | Quit |

### Screens

1. **Usage** — Session and weekly utilization bars with percentage, color-coded progress, and reset countdown. Animated spinner with random verbs at the bottom.
2. **Splash** — 20x20 pixel-art animations that change based on your usage rate. Auto-cycles every 5 seconds.
3. **Status** — Display connection info, COM port, last poll time, and usage summary.

### GUI mode & system tray

When running with `--gui` or as the `.exe`:
- The window shows current status and accepts keyboard shortcuts
- Closing the window (X) minimizes to the system tray — the display keeps updating
- Double-click the tray icon to restore the window
- Right-click the tray icon and select "Quit" to fully exit
- Logs are saved to `%USERPROFILE%\.clawdmeter\clawdmeter.log`

## Building the executable

```bash
pip install -r requirements.txt
python make_ico.py
pyinstaller clawdmeter.spec --noconfirm
```

Output: `dist/Clawdmeter.exe` (~34 MB, single file, no console).

## Claude Code session data (optional)

The display can show your active Claude Code session's **model**, **cost**, and **context window usage**. To enable this, configure Claude Code's statusLine to use the included bridge script:

Edit `~/.claude/settings.json` and set:

```json
"statusLine": {
  "type": "command",
  "command": "python C:\\path\\to\\Claudmeter-xuanfang\\clawdmeter_bridge.py"
}
```

Restart Claude Code. The session bar appears automatically on the Usage screen:

```
claude-opus-4-6  |  $1.37  |  [█████░░░░░] 52%
```

If the statusLine is not configured, the Usage screen works normally without the session bar.

## How it works

The app reads your Claude Code OAuth token from `~/.claude/.credentials.json`, makes a minimal API call to `api.anthropic.com/v1/messages`, and extracts usage data from the rate-limit response headers. The UI is rendered with Pillow and sent to the display as RGB565 pixel data over the Turing Smart Screen serial protocol.

```
Claude Code token  -->  Anthropic API  -->  Rate-limit headers
                                                   |
                                            Usage percentages
                                                   |
                                         Pillow renders frame
                                                   |
                                      USB Serial (COM port) --> XuanFang LCD
```

### Display protocol

The XuanFang 3.5" uses the Turing Smart Screen RevB serial protocol:
- 115200 baud, RTS/CTS flow control
- 10-byte command frames (HELLO, DISPLAY_BITMAP, SET_BRIGHTNESS, SET_ORIENTATION)
- RGB565 big-endian pixel data
- Partial region updates for animation efficiency

## Project structure

```
main.py              Entry point (console and GUI modes)
gui.py               tkinter window + pystray system tray
display.py           Turing Smart Screen serial driver
renderer.py            Pillow-based UI rendering (3 screens)
api_poller.py          OAuth token reader + Anthropic API polling
animations.py          Pixel-art animation engine
usage_rate.py          Usage rate tracker (ring buffer)
session_monitor.py     Claude Code session data reader
clawdmeter_bridge.py   StatusLine bridge (saves session JSON for the app)
theme.py               Colors, fonts, and layout constants
make_ico.py            Generates .ico from logo
clawdmeter.spec        PyInstaller build config
requirements.txt       Python dependencies
assets/                Fonts (Styrene, Tiempos, DejaVu Mono), logo, icon
tools/                 Animation data (13 JSON files from claudepix)
screenshots/           Reference renders of each screen
```

## Troubleshooting

| Problem | Solution |
|---------|----------|
| "Display did not respond to HELLO" | Close Turing Smart Screen Monitor. Check COM port. Reconnect USB. |
| "No Claude Code token found" | Make sure Claude Code is logged in. Check `~/.claude/.credentials.json` exists. |
| "API poll failed" | Check internet connection. Token may have expired — reopen Claude Code. |
| Display stays black | Your model may use RevA or RevC protocol — open an issue. |
| Weekly shows same as Session | Enterprise plans return a single "overage" limit instead of separate 5h/7d windows. |

## Credits

- Clawd pixel-art animations by [@amaanbuilds](https://claudepix.vercel.app)
- Inspired by the [Clawdmeter](https://github.com/hermannbjorgvin/Clawdmeter) ESP32 firmware by [@hermannbjorgvin](https://github.com/hermannbjorgvin)
- Fonts: Styrene B (Anthropic), Tiempos Text, DejaVu Sans Mono

## License

MIT
