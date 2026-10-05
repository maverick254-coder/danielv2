"""
Whisper/TTS microservice for Daniel.

Endpoints:
  POST /transcribe  -> form-data file=<audio wav/ogg/webm>  => { "text": "..." }
  POST /tts         -> JSON { "text": "hello", "language": "en" } returns audio/wav bytes

Designed to be started by run_daniel.bat (python -m input_output.whisper_server).
Keeps audio_output.py logic untouched; TTS here streams bytes instead of playing.
"""

import io
import logging
import os
import tempfile
import shutil
from typing import Optional

from flask import Flask, request, jsonify, send_file
from flask_cors import CORS

# Lazy imports to avoid heavy startup
import numpy as np
import soundfile as sf

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

app = Flask(__name__)
CORS(app)

# Globals for lazy init
_asr_model = None
_tts = None
_tts_device = "cpu"
SPEAKER_PATH = os.path.join("data", "Elevenlabs.mp3")
VOICE_TIMEOUT_MESSAGE = "I didn't catch that"


def _get_whisper_model():
	global _asr_model
	if _asr_model is None:
		try:
			import whisper

			_asr_model = whisper.load_model("base")
			logger.info("Whisper model loaded successfully")
		except Exception as e:
			logger.exception("Failed to load Whisper model")
			raise
	return _asr_model


def _get_tts():
	global _tts, _tts_device
	if _tts is None:
		try:
			import torch
			from TTS.api import TTS

			_tts_device = "cuda" if torch.cuda.is_available() else "cpu"
			logger.info("Loading TTS model on %s", _tts_device)
			
			# Try to load the model with error handling for version compatibility
			try:
				_tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2").to(_tts_device)
				logger.info("TTS model loaded successfully on %s", _tts_device)
			except Exception as e:
				logger.warning("XTTS unavailable, falling back to basic TTS model: %s", e)
				_tts = TTS("tts_models/en/ljspeech/tacotron2-DDC").to(_tts_device)
				logger.info("Fallback TTS model loaded on %s", _tts_device)
		except Exception as e:
			logger.exception("Failed to load any TTS model")
			raise
	return _tts


def _transcribe_file(path: str) -> str:
	model = _get_whisper_model()
	ffmpeg_available = bool(shutil.which("ffmpeg"))
	try:
		if ffmpeg_available:
			logger.info("Using FFmpeg-backed transcription path")
			result = model.transcribe(path)
		else:
			logger.info("FFmpeg not detected; using direct audio loading")
			audio_data, sample_rate = sf.read(path)
			if hasattr(audio_data, "shape") and len(audio_data.shape) > 1:
				audio_data = audio_data.mean(axis=1)
			audio_data = audio_data.astype(np.float32)
			result = model.transcribe(audio_data, fp16=False)
	except FileNotFoundError as e:
		logger.warning("FFmpeg path failed; fallback to direct loading: %s", e)
		audio_data, sample_rate = sf.read(path)
		if hasattr(audio_data, "shape") and len(audio_data.shape) > 1:
			audio_data = audio_data.mean(axis=1)
		audio_data = audio_data.astype(np.float32)
		result = model.transcribe(audio_data, fp16=False)

	text = (result.get("text", "") if isinstance(result, dict) else str(result)).strip()
	if not text:
		return VOICE_TIMEOUT_MESSAGE
	return text


def _synthesize_to_wav_bytes(text: str, language: str = "en", speaker_wav: Optional[str] = None) -> bytes:
	tts = _get_tts()
	
	# Use speaker file if available
	if speaker_wav and os.path.exists(speaker_wav):
		logger.info(f"Using custom speaker voice: {speaker_wav}")
		with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
			tts.tts_to_file(text=text, file_path=tmp.name, speaker_wav=speaker_wav, language=language)
			with open(tmp.name, 'rb') as f:
				audio_bytes = f.read()
			os.remove(tmp.name)
			return audio_bytes
	else:
		logger.warning("No speaker file found, using default voice")
		with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
			tts.tts_to_file(text=text, file_path=tmp.name, language=language)
			with open(tmp.name, 'rb') as f:
				audio_bytes = f.read()
			os.remove(tmp.name)
			return audio_bytes


@app.route("/health", methods=["GET"])
def health():
	return jsonify({"status": "ok"})


@app.route("/transcribe", methods=["POST"])
def transcribe():
	if "file" not in request.files:
		return jsonify({"error": "No file provided"}), 400

	file = request.files["file"]
	if file.filename == "":
		return jsonify({"error": "Empty filename"}), 400

	with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
		file.save(tmp.name)
		tmp_path = tmp.name

	try:
		text = _transcribe_file(tmp_path)
		if not text:
			return jsonify({"text": "", "warning": VOICE_TIMEOUT_MESSAGE}), 200
		return jsonify({"text": text})
	except Exception as e:
		logger.exception("Transcription failed")
		return jsonify({"text": "", "warning": VOICE_TIMEOUT_MESSAGE}), 200
	finally:
		try:
			os.remove(tmp_path)
		except Exception:
			pass


@app.route("/tts", methods=["POST"])
def tts_endpoint():
	data = request.get_json(force=True, silent=True) or {}
	text = (data.get("text") or "").strip()
	language = (data.get("language") or "en").strip()

	if not text:
		return jsonify({"error": "No text provided"}), 400

	try:
		audio_bytes = _synthesize_to_wav_bytes(text, language=language, speaker_wav=SPEAKER_PATH)
		return send_file(
			io.BytesIO(audio_bytes),
			mimetype="audio/wav",
			as_attachment=False,
			download_name="daniel.wav",
		)
	except Exception as e:
		logger.error("TTS failed: %s", e, exc_info=True)
		return jsonify({"error": f"TTS synthesis failed: {str(e)}"}), 500
	except Exception as e:
		logger.exception("TTS failed")
		return jsonify({"error": str(e)}), 500


def main():
	port = int(os.environ.get("WHISPER_PORT", 5001))
	host = os.environ.get("WHISPER_HOST", "0.0.0.0")
	logger.info("Starting Whisper/TTS server on %s:%s", host, port)
	app.run(host=host, port=port, debug=False, use_reloader=False)


if __name__ == "__main__":
	main()
