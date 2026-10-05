# core/emotion.py
import os
import json
import time
from typing import Dict

# lazy import heavy model
_EMO_ANALYZER = None

def _get_analyzer():
    global _EMO_ANALYZER
    if _EMO_ANALYZER is None:
        try:
            from transformers import pipeline
            # model is small and effective for emotion classification
            _EMO_ANALYZER = pipeline(
                "text-classification",
                model="j-hartmann/emotion-english-distilroberta-base",
                return_all_scores=False
            )
        except Exception as e:
            # fallback: no model available
            _EMO_ANALYZER = None
    return _EMO_ANALYZER

# files
EMO_HISTORY = os.path.join("data", "logs", "emotions.json")
EMO_STATE_FILE = os.path.join("data", "memory_store", "emotional_state.json")

# safe file helpers
def _safe_append_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")
    except Exception:
        pass

def _safe_write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2, ensure_ascii=False)
    except Exception:
        pass

def detect_user_emotion(text: str) -> Dict:
    """
    Returns: { label: str, score: float }
    Falls back to {'label': 'neutral', 'score': 1.0} if model missing.
    """
    analyzer = _get_analyzer()
    if not analyzer or not text or not text.strip():
        return {"label": "neutral", "score": 1.0}

    try:
        res = analyzer(text)
        # pipeline returns list-of-dicts depending on config, normalize
        if isinstance(res, list):
            r = res[0]
        else:
            r = res
        label = r.get("label", "neutral").lower()
        score = float(r.get("score", 1.0))
        return {"label": label, "score": score}
    except Exception:
        return {"label": "neutral", "score": 1.0}

# a small mapping to mood categories your personality system can use
_EMOTION_TO_MOOD = {
    "joy": "warm",
    "love": "warm",
    "surprise": "curious",
    "anger": "calm",
    "sadness": "calm",
    "fear": "reassuring",
    "neutral": "neutral"
}

def map_emotion_to_mood(emotion_label: str) -> str:
    return _EMOTION_TO_MOOD.get(emotion_label.lower(), "neutral")

def update_emotional_state(user_input: str, user_id: str = "user") -> Dict:
    """
    Detect emotion, persist an episodic emotion event, update a small persistent emotional_state.
    Returns: { mood: str, label: str, score: float, ts: float }
    """
    emo = detect_user_emotion(user_input)
    mood = map_emotion_to_mood(emo["label"])

    event = {
        "ts": time.time(),
        "user_id": user_id,
        "text_snapshot": (user_input[:1000] + "...") if len(user_input) > 1000 else user_input,
        "emotion": emo["label"],
        "score": emo["score"],
        "mood": mood
    }
    # append episodic emotion log (append-only)
    _safe_append_json(EMO_HISTORY, event)

    # write small current state
    state = {
        "last_update": event["ts"],
        "user_id": user_id,
        "last_emotion": emo["label"],
        "last_score": emo["score"],
        "current_mood": mood
    }
    _safe_write_json(EMO_STATE_FILE, state)
    
    

    return {"mood": mood, "label": emo["label"], "score": emo["score"], "ts": event["ts"]}

