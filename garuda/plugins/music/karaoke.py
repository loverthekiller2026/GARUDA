from __future__ import annotations

import asyncio
from pathlib import Path


async def make_karaoke(source: str) -> str:
    """Create an approximate instrumental by attenuating center-panned vocals.

    This is classic center-channel cancellation, not AI stem separation.
    It works best when the lead vocal is mixed in the stereo center.
    """
    source_path = Path(source)
    output_path = source_path.with_name(f"{source_path.stem}.karaoke.mp3")
    if output_path.is_file() and output_path.stat().st_size:
        return str(output_path)

    process = await asyncio.create_subprocess_exec(
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(source_path),
        "-af", "pan=stereo|c0=0.5*c0-0.5*c1|c1=0.5*c1-0.5*c0",
        "-codec:a", "libmp3lame", "-q:a", "3",
        str(output_path),
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, stderr = await asyncio.wait_for(process.communicate(), timeout=600)
    except asyncio.TimeoutError:
        process.kill()
        await process.communicate()
        output_path.unlink(missing_ok=True)
        raise RuntimeError("Karaoke processing timed out (10 minutes).")

    if process.returncode != 0 or not output_path.is_file() or not output_path.stat().st_size:
        output_path.unlink(missing_ok=True)
        detail = (stderr or b"").decode("utf-8", "replace")[-500:]
        raise RuntimeError(f"FFmpeg karaoke processing failed: {detail}")
    return str(output_path)
