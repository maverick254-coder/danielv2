# input_output/audio_input.py
import os
import tempfile
import threading
import time
import sounddevice as sd
import numpy as np
import scipy.io.wavfile as wav
import logging
import shutil

try:
    from pynput import keyboard as pynput_keyboard
except Exception:
    pynput_keyboard = None

# Suppress verbose model loading logs
for lib in ["sentence_transformers", "whisper", "transformers"]:
    logging.getLogger(lib).setLevel(logging.WARNING)

logger = logging.getLogger(__name__)

# Lazy-load Whisper model to avoid blocking on import
_asr_model = None
VOICE_TIMEOUT_MESSAGE = "I didn't catch that"

def _get_whisper_model():
    global _asr_model
    if _asr_model is None:
        try:
            import whisper
            _asr_model = whisper.load_model("base")
            logger.info("Whisper model loaded successfully")
        except Exception as e:
            logger.error(f"Failed to load Whisper model: {e}")
            raise
    return _asr_model

def print_banner(mode):
    print("\n" + "=" * 40)
    if mode == "text":
        print("⌨️  DANIEL IS IN TEXT MODE")
        print("💡 Type your messages. Type 'voice mode' to switch back.")
    else:
        print("🎙️  DANIEL IS IN VOICE MODE")
        if pynput_keyboard is None:
            print("💡 Speak normally. Say 'text mode' to switch.")
        else:
            print("💡 Hold Right Ctrl to talk. Say 'text mode' to switch.")
    print("=" * 40 + "\n")


def select_start_mode():
    """Ask user what mode to start with (text or voice)."""
    print("\n--- Startup Mode Selection ---")
    print("1. Text Mode (keyboard input)")
    print("2. Voice Mode (microphone input)")
    print("Press 1 or 2 to choose (default = Text).")
    choice = input("➡️ Select mode: ").strip()
    return "voice" if choice == "2" else "text"


def record_audio(duration=5, samplerate=16000):
    print("\n" + "="*50)
    print("🎙️  LISTENING - Speak now!")
    print(f"⏱️  Recording for {duration} seconds...")
    print("="*50)
    
    start_time = time.time()
    recording = sd.rec(int(duration * samplerate), samplerate=samplerate, channels=1, dtype='float32')
    
    # Show countdown
    for i in range(duration):
        remaining = duration - i
        print(f"⏳ {remaining} seconds remaining...", end='\r')
        time.sleep(1)
    
    sd.wait()
    print("\n✓ Recording complete!                    ")
    
    temp_wav = os.path.join(tempfile.gettempdir(), "daniel_input.wav")
    wav.write(temp_wav, samplerate, np.int16(recording * 32767))
    return temp_wav


def record_audio_push_to_talk(samplerate=16000, max_hold_seconds=30):
    """Record audio while the user holds Right Ctrl, with a timed fallback if unavailable."""
    if pynput_keyboard is None:
        logger.warning("pynput is unavailable; falling back to timed recording")
        return record_audio(duration=5, samplerate=samplerate)

    print("\n" + "=" * 50)
    print("🎙️  PUSH-TO-TALK")
    print("💡 Hold Right Ctrl to speak. Release to stop.")
    print("=" * 50)

    recording_started = threading.Event()
    recording_stopped = threading.Event()
    capture_active = threading.Event()
    frames = []

    def _callback(indata, frame_count, time_info, status):
        if capture_active.is_set():
            frames.append(indata.copy())

    def _on_press(key):
        if key == pynput_keyboard.Key.ctrl_r:
            capture_active.set()
            recording_started.set()
            print("🎙️  Listening...", end="\r")

    def _on_release(key):
        if key == pynput_keyboard.Key.ctrl_r and capture_active.is_set():
            recording_stopped.set()
            return False

    listener = pynput_keyboard.Listener(on_press=_on_press, on_release=_on_release)
    listener.start()

    start_wait = time.time()
    try:
        with sd.InputStream(samplerate=samplerate, channels=1, dtype="float32", callback=_callback):
            while not recording_started.wait(timeout=0.05):
                if time.time() - start_wait > 8:
                    listener.stop()
                    print("⚠️  No push-to-talk input detected. Falling back to timed recording.")
                    return record_audio(duration=5, samplerate=samplerate)

            hold_start = time.time()
            while not recording_stopped.wait(timeout=0.05):
                if time.time() - hold_start > max_hold_seconds:
                    print("⚠️  Maximum hold time reached; stopping recording.")
                    recording_stopped.set()
                    break
    finally:
        try:
            listener.stop()
        except Exception:
            pass

    if not frames:
        print("⚠️  No audio captured. Please try again.")
        return ""

    audio = np.concatenate(frames, axis=0)
    temp_wav = os.path.join(tempfile.gettempdir(), "daniel_input.wav")
    wav.write(temp_wav, samplerate, np.int16(audio * 32767))
    print("✓ Recording complete!                    ")
    return temp_wav


def transcribe_audio(file_path):
    print("\n🔄 Processing your voice input...")
    try:
        model = _get_whisper_model()
        print("   (Transcribing with Whisper AI...)")

        # Prefer FFmpeg path when available; else use soundfile direct loading
        ffmpeg_available = bool(shutil.which("ffmpeg"))
        try:
            if ffmpeg_available:
                logger.info("Using FFmpeg-backed transcription path")
                result = model.transcribe(file_path)
            else:
                logger.info("FFmpeg not detected; using direct audio loading")
                import soundfile as sf
                audio_data, sample_rate = sf.read(file_path)
                # Convert to mono if stereo
                if hasattr(audio_data, "shape") and len(audio_data.shape) > 1:
                    audio_data = audio_data.mean(axis=1)
                # Whisper expects float32 normalized to [-1, 1]
                audio_data = audio_data.astype(np.float32)
                result = model.transcribe(audio_data, fp16=False)
        except FileNotFoundError as e:
            # If FFmpeg path fails, fallback to direct audio loading
            logger.warning("FFmpeg path failed; falling back to direct loading: %s", e)
            import soundfile as sf
            audio_data, sample_rate = sf.read(file_path)
            if hasattr(audio_data, "shape") and len(audio_data.shape) > 1:
                audio_data = audio_data.mean(axis=1)
            audio_data = audio_data.astype(np.float32)
            result = model.transcribe(audio_data, fp16=False)

        text = (result.get("text", "") if isinstance(result, dict) else str(result)).strip()
        if not text:
            logger.warning("Whisper returned empty transcription")
            print(f"⚠️  {VOICE_TIMEOUT_MESSAGE}.")
            return ""
        print("✓ Transcription complete!")
        return text
    except Exception as e:
        logger.error("Transcription failed: %s", e)
        print(f"⚠️  {VOICE_TIMEOUT_MESSAGE}.")
        return ""


def get_user_input(mode="text"):
    """
    Get input from the user based on current mode.
    Can switch between text and voice.
    """
    while True:
        if mode == "text":
            user_text = input("You: ").strip()
            if user_text.lower() == "voice mode":
                mode = "voice"
                print_banner(mode)
                continue
            return user_text, mode

        else:
            audio_path = record_audio_push_to_talk()
            text = transcribe_audio(audio_path)
            if not text:
                print_banner(mode)
                continue
            print(f"You said: {text}")
            if "text mode" in text.lower():
                mode = "text"
                print_banner(mode)
                continue
            return text, mode
