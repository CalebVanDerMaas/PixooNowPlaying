"""Client for communicating with the Divoom Pixoo 64 device."""

import base64
import json
import logging

import requests
from PIL import Image
from io import BytesIO

logger = logging.getLogger(__name__)

DIVOOM_DISCOVERY_URL = "https://app.divoom-gz.com/Device/ReturnSameLANDevice"


def discover_pixoo(device_name: str = "Pixoo64") -> str | None:
    """Discover a Pixoo device on the LAN via Divoom's cloud API."""
    try:
        resp = requests.post(DIVOOM_DISCOVERY_URL, timeout=5)
        resp.raise_for_status()
        data = resp.json()
        for device in data.get("DeviceList", []):
            if device.get("DeviceName", "").lower() == device_name.lower():
                ip = device["DevicePrivateIP"]
                logger.info(f"Discovered {device_name} at {ip}")
                return ip
        logger.warning(f"No device named '{device_name}' found in discovery response")
    except Exception as e:
        logger.warning(f"Pixoo discovery failed: {e}")
    return None


class PixooClient:
    def __init__(self, host: str, size: int = 64):
        self.host = host
        self.size = size
        self.url = f"http://{host}/post"
        self._pic_id = 0

    def _send_command(self, payload: dict) -> dict | None:
        try:
            resp = requests.post(self.url, json=payload, timeout=5)
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            logger.error(f"Failed to send command to Pixoo: {e}")
            return None

    def send_image(self, image: Image.Image) -> bool:
        """Send a PIL Image to the Pixoo display."""
        # Ensure 64x64 RGB
        image = image.convert("RGB").resize((self.size, self.size), Image.NEAREST)

        # Convert to raw RGB bytes and base64 encode
        pixels = []
        for y in range(self.size):
            for x in range(self.size):
                r, g, b = image.getpixel((x, y))
                pixels.extend([r, g, b])

        encoded = base64.b64encode(bytes(pixels)).decode("ascii")

        payload = {
            "Command": "Draw/SendHttpGif",
            "PicNum": 1,
            "PicWidth": self.size,
            "PicOffset": 0,
            "PicID": self._pic_id,
            "PicSpeed": 1000,
            "PicData": encoded,
        }

        result = self._send_command(payload)
        if result:
            self._pic_id = (self._pic_id + 1) % 1000
            logger.info("Image sent to Pixoo successfully")
            return True
        return False

    def send_base64_png(self, b64_data: str) -> bool:
        """Decode a base64-encoded PNG and send it to the display."""
        try:
            image_data = base64.b64decode(b64_data)
            image = Image.open(BytesIO(image_data))
            return self.send_image(image)
        except Exception as e:
            logger.error(f"Failed to decode base64 image: {e}")
            return False

    def send_image_from_url(self, url: str) -> bool:
        """Download an image from a URL and send it to the display."""
        try:
            resp = requests.get(url, timeout=10)
            resp.raise_for_status()
            image = Image.open(BytesIO(resp.content))
            return self.send_image(image)
        except Exception as e:
            logger.error(f"Failed to download image from URL: {e}")
            return False

    def set_brightness(self, brightness: int) -> bool:
        return self._send_command({
            "Command": "Channel/SetBrightness",
            "Brightness": max(0, min(100, brightness)),
        }) is not None

    def clear(self) -> bool:
        """Clear the display by sending a black image."""
        black = Image.new("RGB", (self.size, self.size), (0, 0, 0))
        return self.send_image(black)
