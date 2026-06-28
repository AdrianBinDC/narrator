import numpy as np
from loguru import logger

_models: dict[str, object] = {}

_LANG_MAP = {
    'a': 'a',  # American English
    'b': 'b',  # British English
    'e': 'e',  # Spanish
    'f': 'f',  # French
    'h': 'h',  # Hindi
    'i': 'i',  # Italian
    'j': 'j',  # Japanese
    'p': 'p',  # Portuguese
    'z': 'z',  # Mandarin Chinese
}


def _get_model(lang_code: str):
    """Return a cached KPipeline for the given lang_code, loading if needed."""
    if lang_code not in _models:
        import torch
        from kokoro import KPipeline

        device = "cuda" if torch.cuda.is_available() else "cpu"
        logger.info(f"Loading Kokoro pipeline for lang_code='{lang_code}' on {device}...")
        _models[lang_code] = KPipeline(lang_code=lang_code)
        logger.info(f"Kokoro pipeline ready for lang_code='{lang_code}'")

    return _models[lang_code]


def generate(
    text: str,
    voice: str = "af_bella",
    speed: float = 1.0,
) -> tuple[int, np.ndarray]:
    """Generate audio from plain text. Returns (sample_rate, audio_array).

    lang_code is inferred from the voice ID prefix (e.g. 'af_bella' → 'a').
    A separate KPipeline is loaded per language and cached for reuse.
    """
    lang_code = _LANG_MAP.get(voice[0], 'a')
    model = _get_model(lang_code)

    logger.info(f"Generating TTS: voice={voice} lang={lang_code} chars={len(text)}")
    chunks = []
    for _, _, audio in model(text, voice=voice, speed=speed):
        if audio is not None:
            chunks.append(audio)

    if not chunks:
        raise RuntimeError(f"Kokoro returned no audio chunks for voice={voice}")

    return 24000, np.concatenate(chunks)
