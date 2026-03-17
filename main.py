"""PixooNowPlaying — webhook service that displays album art on a Divoom Pixoo 64."""

import logging
import os

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from pixoo_client import PixooClient, discover_pixoo

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# --- Pixoo setup ---

def get_pixoo_client() -> PixooClient:
    host = os.getenv("PIXOO_HOST")
    size = int(os.getenv("PIXOO_SCREEN_SIZE", "64"))

    if not host:
        logger.info("PIXOO_HOST not set, attempting auto-discovery...")
        host = discover_pixoo("Pixoo64")

    if not host:
        logger.error("Could not find Pixoo device. Set PIXOO_HOST in .env")
        raise RuntimeError("Pixoo device not found")

    logger.info(f"Using Pixoo at {host} ({size}x{size})")
    return PixooClient(host, size)


pixoo = get_pixoo_client()

# --- FastAPI app ---

app = FastAPI(title="PixooNowPlaying", version="1.0.0")


class NowPlayingPayload(BaseModel):
    title: str = ""
    artist: str = ""
    album: str = ""
    artworkUrl: str | None = None
    artworkBase64: str | None = None
    duration: float = 0
    elapsed: float = 0
    isPlaying: bool = False
    timestamp: str = ""


@app.post("/webhook")
def webhook(payload: NowPlayingPayload):
    """Receive now-playing data and display album art on the Pixoo."""
    if not payload.isPlaying:
        logger.info("Playback stopped, clearing display")
        pixoo.clear()
        return {"status": "ok", "action": "cleared"}

    logger.info(f"Now playing: {payload.artist} — {payload.title}")

    # Prefer the pre-encoded base64 artwork (already 64x64 from the relay app)
    if payload.artworkBase64:
        success = pixoo.send_base64_png(payload.artworkBase64)
    elif payload.artworkUrl:
        success = pixoo.send_image_from_url(payload.artworkUrl)
    else:
        logger.warning("No artwork provided in payload")
        return {"status": "ok", "action": "no_artwork"}

    if not success:
        raise HTTPException(status_code=502, detail="Failed to send image to Pixoo device")

    return {"status": "ok", "action": "displayed", "track": f"{payload.artist} — {payload.title}"}


@app.get("/health")
def health():
    return {"status": "ok", "pixoo_host": pixoo.host}


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", "9876"))
    uvicorn.run(app, host="0.0.0.0", port=port)
