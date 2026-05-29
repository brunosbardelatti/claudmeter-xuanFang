# Contributing

Thanks for your interest in contributing to Clawdmeter XuanFang!

## Getting started

1. Fork the repository
2. Clone your fork locally
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Connect your XuanFang 3.5" display and run:
   ```bash
   python main.py --port COM3
   ```

## Development

### Running from source

```bash
python main.py                    # console mode
python main.py --gui              # GUI mode with system tray
```

### Building the executable

```bash
python make_ico.py
pyinstaller clawdmeter.spec --noconfirm
```

The output will be at `dist/Clawdmeter.exe`.

### Project structure

| File | Purpose |
|------|---------|
| `main.py` | Entry point (console and GUI modes) |
| `gui.py` | tkinter window + pystray system tray |
| `display.py` | Turing Smart Screen serial driver (RevB protocol) |
| `renderer.py` | Pillow-based UI rendering (3 screens) |
| `api_poller.py` | OAuth token reader + Anthropic API polling |
| `animations.py` | Pixel-art animation engine |
| `usage_rate.py` | Usage rate tracker (ring buffer) |
| `theme.py` | Colors, fonts, and layout constants |

### Key design decisions

- **No external GUI framework** — tkinter (stdlib) keeps dependencies minimal
- **Pillow for rendering** — frames are rendered as PIL Images and sent as RGB565 to the display
- **Thread model** — main thread owns tkinter/render loop; poller and tray run in daemon threads
- **Display protocol** — custom minimal driver (~120 lines) instead of depending on the full `turing-smart-screen-python` app

## Submitting changes

1. Create a branch for your change: `git checkout -b my-feature`
2. Make your changes
3. Test with your display connected (or at minimum verify `python -c "import main"` succeeds)
4. Commit with a clear message describing what and why
5. Push to your fork and open a Pull Request

## What to contribute

- **New display protocols** — if your XuanFang model uses RevA or RevC instead of RevB, a driver variant would be welcome
- **New screens** — additional data visualizations beyond Usage, Splash, and Status
- **Platform support** — Linux/macOS adaptations (the serial driver and API poller should work; GUI and tray need platform adjustments)
- **Bug fixes** — especially around serial reconnection, token refresh, and edge cases

## Code style

- Python 3.10+ with type hints
- No comments unless the "why" is non-obvious
- Keep modules focused — each file has a single responsibility
- Don't add dependencies without a strong reason

## Reporting issues

Open an issue with:
- Your XuanFang model and where you bought it
- The COM port and what Device Manager shows
- The error message or unexpected behavior
- Python version (`python --version`)

## License

By contributing, you agree that your contributions will be licensed under the MIT License.
