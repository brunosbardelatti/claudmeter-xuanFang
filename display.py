"""Turing Smart Screen 3.5" RevB serial driver.

Minimal implementation for sending images to the XuanFang 3.5" Type-C USB
LCD display. Protocol: 10-byte command frames + raw RGB565 big-endian pixel
data over serial at 115200 baud.

Reference: github.com/mathoudebine/turing-smart-screen-python (RevB variant).
"""

import struct
import subprocess
import sys
import time
import logging

import numpy as np
import serial
from PIL import Image

log = logging.getLogger(__name__)

# RevB command bytes
CMD_HELLO          = 0xCA
CMD_SET_ORIENTATION = 0xCB
CMD_DISPLAY_BITMAP = 0xCC
CMD_SET_BRIGHTNESS = 0xCE

ORIENT_PORTRAIT         = 0
ORIENT_REVERSE_PORTRAIT = 1
ORIENT_LANDSCAPE        = 2
ORIENT_REVERSE_LANDSCAPE = 3


def _image_to_rgb565_be(image: Image.Image) -> bytes:
    """Convert a PIL Image to RGB565 big-endian bytes using numpy."""
    arr = np.array(image.convert("RGB"), dtype=np.uint16)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    rgb565 = ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)
    return rgb565.astype(">u2").tobytes()


def list_serial_ports() -> list[str]:
    """Return a list of available serial port names."""
    from serial.tools.list_ports import comports
    return sorted(p.device for p in comports())


def _probe_port(port: str, timeout: float = 3.0) -> bool:
    """Probe a single COM port in an isolated subprocess.

    On Windows, serial.Serial() calls CreateFile() which can block the GIL
    indefinitely for certain port types. Running in a subprocess lets us kill
    it cleanly after `timeout` seconds.
    """
    script = (
        "import sys, time, serial\n"
        "try:\n"
        f"    s = serial.Serial('{port}', 115200, timeout=1, rtscts=True)\n"
        "    time.sleep(0.1)\n"
        "    frame = bytearray(10)\n"
        "    frame[0] = 0xCA; frame[9] = 0xCA\n"
        "    frame[1:9] = b'HELLO\\x00\\x00\\x00'\n"
        "    s.write(bytes(frame))\n"
        "    resp = s.read(10)\n"
        "    sys.exit(0 if len(resp) == 10 else 1)\n"
        "except Exception:\n"
        "    sys.exit(1)\n"
    )
    try:
        result = subprocess.run(
            [sys.executable, "-c", script],
            timeout=timeout,
            capture_output=True,
        )
        return result.returncode == 0
    except subprocess.TimeoutExpired:
        log.warning("Timed out probing %s (%.0fs) — skipping", port, timeout)
        return False


def auto_detect_display(brightness: int = 80) -> "TuringDisplay | None":
    """Probe all available COM ports and return a connected TuringDisplay,
    or None if no display responds to HELLO."""
    ports = list_serial_ports()
    if not ports:
        log.warning("No serial ports found")
        return None
    log.info("Auto-detecting display on ports: %s", ", ".join(ports))
    for port in ports:
        log.info("Probing %s...", port)
        if _probe_port(port):
            log.info("Display found on %s", port)
            disp = TuringDisplay(port=port, brightness=brightness)
            if disp.connected:
                return disp
            disp.close()
    log.warning("No display found on any port")
    return None


class TuringDisplay:
    """Driver for the Turing Smart Screen 3.5" (RevB protocol)."""

    NATIVE_W = 320
    NATIVE_H = 480
    WIDTH = 480
    HEIGHT = 320

    def __init__(self, port: str = "COM3", brightness: int = 80, auto_connect: bool = True):
        self.port = port
        self._brightness = brightness
        self._ser: serial.Serial | None = None
        self.connected = False
        self.rotation = 0  # 0, 90, 180, 270
        if auto_connect:
            self._connect()

    def _connect(self) -> None:
        try:
            self._ser = serial.Serial(
                self.port,
                baudrate=115200,
                timeout=1,
                rtscts=True,
            )
            time.sleep(0.1)
            self._hello()
            self._set_orientation(ORIENT_LANDSCAPE)
            self.set_brightness(self._brightness)
            self.connected = True
            log.info("Display connected on %s", self.port)
        except (serial.SerialException, ConnectionError) as e:
            log.error("Display connection failed: %s", e)
            self.connected = False

    def _send_cmd(self, cmd: int, payload: bytes = b"") -> None:
        """Send a 10-byte command frame: [cmd][payload padded to 8][cmd]."""
        frame = bytearray(10)
        frame[0] = cmd
        frame[9] = cmd
        for i, b in enumerate(payload[:8]):
            frame[1 + i] = b
        self._ser.write(frame)

    def _hello(self) -> bytes:
        """Handshake with the display. Returns 10-byte response."""
        self._send_cmd(CMD_HELLO, b"HELLO\x00\x00\x00")
        resp = self._ser.read(10)
        if len(resp) < 10:
            raise ConnectionError(
                f"Display did not respond to HELLO (got {len(resp)} bytes). "
                "Is Turing Smart Screen Monitor still running? Close it first."
            )
        log.info("Display HELLO response: %s", resp.hex())
        return resp

    def _set_orientation(self, orientation: int) -> None:
        self._send_cmd(CMD_SET_ORIENTATION, bytes([orientation]))

    def set_brightness(self, pct: int) -> None:
        """Set brightness 0-100 (mapped to 0-255)."""
        self._brightness = pct
        level = max(0, min(255, int(pct * 255 / 100)))
        self._send_cmd(CMD_SET_BRIGHTNESS, bytes([level]))

    def set_rotation(self, degrees: int) -> None:
        """Set software rotation (0, 90, 180, 270). The display orientation
        stays fixed; the rendered image is rotated before sending."""
        self.rotation = degrees % 360
        orient_map = {
            0: ORIENT_LANDSCAPE,
            90: ORIENT_PORTRAIT,
            180: ORIENT_REVERSE_LANDSCAPE,
            270: ORIENT_REVERSE_PORTRAIT,
        }
        if self.connected:
            self._set_orientation(orient_map.get(self.rotation, ORIENT_LANDSCAPE))
        log.info("Rotation set to %d°", self.rotation)

    @property
    def logical_size(self) -> tuple[int, int]:
        """Return (width, height) as seen by the renderer after rotation."""
        if self.rotation in (90, 270):
            return (self.NATIVE_W, self.NATIVE_H)
        return (self.NATIVE_H, self.NATIVE_W)

    def send_image(self, image: Image.Image, x: int = 0, y: int = 0) -> None:
        """Send a PIL Image to the display at position (x, y).

        The image is converted to RGB565 big-endian and transmitted via
        the DISPLAY_BITMAP command. Partial regions are supported — the
        image size determines the region extent.
        """
        if not self.connected:
            return
        w, h = image.size
        x1 = x + w - 1
        y1 = y + h - 1
        payload = struct.pack(">HHHH", x, y, x1, y1)
        try:
            self._send_cmd(CMD_DISPLAY_BITMAP, payload)
            data = _image_to_rgb565_be(image)
            self._ser.write(data)
        except serial.SerialException as e:
            log.error("Serial write error: %s", e)
            self.connected = False

    def clear(self, color: tuple[int, int, int] = (0, 0, 0)) -> None:
        """Fill the entire screen with a solid color."""
        img = Image.new("RGB", (self.WIDTH, self.HEIGHT), color)
        self.send_image(img, 0, 0)

    def reconnect(self) -> bool:
        """Attempt to reconnect to the display."""
        self.close()
        time.sleep(1)
        self._connect()
        return self.connected

    def close(self) -> None:
        if self._ser and self._ser.is_open:
            try:
                self._ser.close()
            except serial.SerialException:
                pass
        self._ser = None
        self.connected = False
