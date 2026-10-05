
import logging
from datetime import datetime
log_path = "test_fallback_provider.log"

def log(msg):
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(f"[{datetime.now()}] {msg}\n")

try:
    from brain.providers.fallback_provider import FallbackProvider
    log("Imported FallbackProvider successfully.")
except Exception as import_err:
    log(f"ImportError: {import_err}")
    raise

def test_fallback_provider():
    provider = FallbackProvider()
    prompt = "What is the capital of France?"
    try:
        response = provider.generate(prompt)
        log(f"Response: {response}")
        assert isinstance(response, str) and len(response) > 0, "No response from provider."
        log("FallbackProvider test passed.")
    except Exception as e:
        log(f"FallbackProvider test failed: {e}")
        raise

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        test_fallback_provider()
    except Exception as main_err:
        log(f"Test run failed: {main_err}")
