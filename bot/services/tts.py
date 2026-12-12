from __future__ import annotations

import tempfile
from pathlib import Path

import edge_tts

from bot.config import get_settings


async def synthesize(text: str, directory: Path | None = None, voice: str | None = None) -> Path:
    """Synthesize speech into a temporary .mp3. Caller deletes or moves the file."""
    chosen = voice or get_settings().tts_voice
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False, dir=directory) as tmp:
        path = Path(tmp.name)
    try:
        await edge_tts.Communicate(text=text, voice=chosen).save(str(path))
        if path.stat().st_size == 0:
            raise RuntimeError("edge-tts returned empty audio")
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return path
