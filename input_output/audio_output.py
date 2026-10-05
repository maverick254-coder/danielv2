# input_output/audio_output.py
import inspect
import os
import logging
import queue
import re
import tempfile
import threading

import torch
import sounddevice as sd
import soundfile as sf

logger = logging.getLogger(__name__)

device = "cuda" if torch.cuda.is_available() else "cpu"
SPEAKER_PATH = os.path.join("data", "Elevenlabs.mp3")
PRIMARY_TTS_MODEL = "tts_models/multilingual/multi-dataset/xtts_v2"
FALLBACK_TTS_MODEL = "tts_models/en/ljspeech/tacotron2-DDC"
TTS_SPEED = 0.92
TTS_TEMPERATURE = 0.55

_tts_primary = None
_tts_fallback = None


def _load_tts_model(model_name: str):
    from TTS.api import TTS

    return TTS(model_name).to(device)


def _get_tts(prefer_fallback: bool = False):
    global _tts_primary, _tts_fallback
    if prefer_fallback:
        if _tts_fallback is None:
            _tts_fallback = _load_tts_model(FALLBACK_TTS_MODEL)
        return _tts_fallback

    if _tts_primary is None:
        _tts_primary = _load_tts_model(PRIMARY_TTS_MODEL)
    return _tts_primary


def _clean_tts_text(text: str) -> str:
    cleaned = str(text or "").strip()
    replacements = ["Of course!", "Sure thing!", "Certainly!", "Sure!", "Of course", "Certainly"]
    for phrase in replacements:
        cleaned = re.sub(rf"^\s*{re.escape(phrase)}\s*,?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(rf"\b{re.escape(phrase)}\b[\s,]*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned


def _split_sentences(text: str):
    chunks = [chunk.strip() for chunk in re.split(r"(?<=[.!?])\s+", text or "") if chunk.strip()]
    return chunks if chunks else ([text.strip()] if text and text.strip() else [])


def _call_tts_to_file(tts_model, *, text: str, file_path: str, speaker_wav=None, language: str | None = "en"):
    kwargs = {
        "text": text,
        "file_path": file_path,
    }
    if language:
        kwargs["language"] = language
    if speaker_wav:
        kwargs["speaker_wav"] = speaker_wav
    supported = inspect.signature(tts_model.tts_to_file).parameters
    if "speed" in supported:
        kwargs["speed"] = TTS_SPEED
    if "temperature" in supported:
        kwargs["temperature"] = TTS_TEMPERATURE
    return tts_model.tts_to_file(**kwargs)


def _speak_chunk(chunk: str, speaker_wav: str | None, language: str, prefer_fallback: bool = False):
    tts_model = _get_tts(prefer_fallback=prefer_fallback)
    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
        wav_path = tmp.name
    try:
        effective_speaker = speaker_wav if speaker_wav and os.path.exists(speaker_wav) else None
        fallback_language = None if prefer_fallback else language
        _call_tts_to_file(tts_model, text=chunk, file_path=wav_path, speaker_wav=effective_speaker, language=fallback_language)
        data, samplerate = sf.read(wav_path)
        sd.play(data, samplerate)
        sd.wait()
    finally:
        try:
            os.remove(wav_path)
        except Exception:
            pass


def speak(text, speaker_wav=SPEAKER_PATH, language="en"):
    """Generate and play speech directly from memory."""
    cleaned_text = _clean_tts_text(text)
    if not cleaned_text:
        logger.warning("Empty text provided to speak()")
        return
    
    try:
        chunks = _split_sentences(cleaned_text)
        if not chunks:
            return

        work_queue: queue.Queue[str | None] = queue.Queue(maxsize=4)
        sentinel = None

        def _consumer():
            while True:
                chunk = work_queue.get()
                if chunk is sentinel:
                    break
                try:
                    _speak_chunk(chunk, speaker_wav, language)
                except Exception as primary_error:
                    logger.warning("XTTS failed for chunk; retrying with fallback model: %s", primary_error)
                    try:
                        _speak_chunk(chunk, speaker_wav, language, prefer_fallback=True)
                    except Exception as fallback_error:
                        logger.error("Text-to-speech failed: %s", fallback_error)
                        print(f"[TTS Error] {fallback_error}")
                        break

        consumer = threading.Thread(target=_consumer, daemon=True)
        consumer.start()

        for chunk in chunks:
            work_queue.put(chunk)
        work_queue.put(sentinel)

        consumer.join()
        logger.info("Speech synthesis complete: '%s...'", cleaned_text[:50])
    except Exception as e:
        logger.error(f"Text-to-speech failed: {e}")
        print(f"[TTS Error] {e}")
