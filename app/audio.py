import os
import struct

from loguru import logger


def strip_markdown(text: str) -> str:
    """Convert markdown to clean plain text using pandoc."""
    import pypandoc
    return pypandoc.convert_text(text, 'plain', format='md', extra_args=['--wrap=none'])

def _encode_wav(audio_array, sample_rate: int) -> bytes:
    """Encode raw audio array to WAV bytes using ffmpeg."""
    import subprocess

    import numpy as np

    # Clamp to 16-bit range and convert
    audio_clamped = np.clip(audio_array, -1.0, 1.0)
    pcm_data = (audio_clamped * 32767).astype("int16")
    pcm_bytes = pcm_data.tobytes()

    # Use ffmpeg to create WAV headers
    import tempfile

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        wav_path = f.name

    try:
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-f",
                "s16le",
                "-ar",
                str(sample_rate),
                "-ac",
                "1",
                "-i",
                "pipe:0",
                wav_path,
            ],
            input=pcm_bytes,
            capture_output=True,
            check=True,
        )

        with open(wav_path, "rb") as f:
            return f.read()
    finally:
        if os.path.exists(wav_path):
            os.unlink(wav_path)


def encode_mp3(
    audio_array,
    sample_rate: int,
    title: str,
    description: str,
    artist: str = "Narrator",
    album: str | None = None,
) -> bytes:
    """Convert raw PCM audio to MP3 using ffmpeg with ID3 metadata tags.
    Returns the MP3 as bytes.
    """
    import subprocess
    import tempfile

    wav_bytes = _encode_wav(audio_array, sample_rate)

    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
        mp3_path = f.name

    try:
        cmd = [
            "ffmpeg",
            "-y",
            "-loglevel", "error",
            "-i", "pipe:0",
            "-metadata", f"title={title}",
            "-metadata", f"description={description}",
            "-metadata", f"artist={artist}",
            "-metadata", "genre=Speech",
        ]

        if album:
            cmd += ["-metadata", f"album={album}"]

        cmd += ["-b:a", "320k", mp3_path]

        subprocess.run(cmd, input=wav_bytes, capture_output=True, check=True)

        with open(mp3_path, "rb") as f:
            mp3_data = f.read()

        return mp3_data

    finally:
        if os.path.exists(mp3_path):
            os.unlink(mp3_path)
