import logging
from brain.core_intelligence_layer.orchestrator import Orchestrator
from datetime import datetime


def test_provider_switching():
    log_path = "brain/providers/test_provider_switching.log"
    def log(msg):
        print(msg)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now()}] {msg}\n")

    orch = Orchestrator()
    log(f"Initial provider: {orch.get_provider_status()}")
    # Switch to local
    orch.set_provider("local")
    log(f"After switch to local: {orch.get_provider_status()}")
    # Switch to fallback
    orch.set_provider("fallback")
    log(f"After switch to fallback: {orch.get_provider_status()}")
    # Try invalid
    orch.set_provider("invalid")
    log(f"After invalid switch: {orch.get_provider_status()}")
    print("Provider switching test complete. See brain/providers/test_provider_switching.log for details.")

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    test_provider_switching()
