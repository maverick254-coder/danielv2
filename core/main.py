# core/main.py

import sys
import logging
import io
import concurrent.futures
from typing import Callable, Any

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

# Consolidated logging setup
logging.basicConfig(level=logging.INFO)
for logger_name in ["sentence_transformers", "TTS", "faiss", "transformers", "httpx", "ollama"]:
    logging.getLogger(logger_name).setLevel(logging.WARNING)
logger = logging.getLogger("main")
logging.getLogger("orchestrator").setLevel(logging.INFO)

from input_output.audio_input import get_user_input, select_start_mode, print_banner
from input_output.audio_output import speak
from brain.core_intelligence_layer.orchestrator import Orchestrator
from brain.core_intelligence_layer.briefing import start_morning_briefing_scheduler
from brain.core_intelligence_layer.retriever import MemoryRetriever, recall as recall_fn
from brain.memory_layer.episodic_store import EpisodicStore

# at module level
retriever = MemoryRetriever()
episodic = EpisodicStore()
EXECUTION_TIMEOUT_SEC = 60  # Increased for LLM operations
_executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
VOICE_PROGRESS_CUE_SEC = 4


def run_with_timeout(fn: Callable[..., Any], *args, timeout: int = EXECUTION_TIMEOUT_SEC, **kwargs):
    future = _executor.submit(fn, *args, **kwargs)
    try:
        return future.result(timeout=timeout)
    except concurrent.futures.TimeoutError:
        future.cancel()
        raise TimeoutError(f"Operation timed out after {timeout}s")


def startup():
    print("--- Startup Mode Selection ---")
    print("1. Text Mode (keyboard input)")
    print("2. Voice Mode (microphone input)")
    choice = input("âž¡ï¸ Select mode: ").strip() or "1"

    orch = Orchestrator()
    print("\nðŸ§  Daniel is online and fully operational.\n")

    try:
        speak("Initializing systems...")
    except Exception:
        logger.exception("Warmup speak failed")

    try:
        start_morning_briefing_scheduler(
            lambda briefing: print(f"\n📣 Morning briefing: {briefing}\n"),
            voice_enabled=False,
        )
    except Exception:
        logger.exception("Failed to start morning briefing scheduler")

    return orch, choice


def process_message(orch: Orchestrator, user_input: str, memory_context=None):
    if not user_input:
        return ""
    episodic.add_event(user_input)
    memory_context = memory_context or retriever.recall(user_input)
    return run_with_timeout(orch.run_mission, user_input, memory_context=memory_context)


def process_voice_message(orch: Orchestrator, user_input: str, memory_context=None):
    if not user_input:
        return ""
    episodic.add_event(user_input)
    memory_context = memory_context or retriever.recall(user_input)
    future = _executor.submit(orch.run_mission, user_input, memory_context=memory_context)

    done, _ = concurrent.futures.wait({future}, timeout=VOICE_PROGRESS_CUE_SEC, return_when=concurrent.futures.FIRST_COMPLETED)
    if future not in done:
        try:
            speak("One moment.")
        except Exception:
            logger.exception("Voice progress cue failed")

    return future.result(timeout=EXECUTION_TIMEOUT_SEC)


def text_mode(orch: Orchestrator):
    print("\n========================================")
    print("âŒ¨ï¸  DANIEL IS IN TEXT MODE")
    print("ðŸ’¡ Type your messages. Type 'exit' to quit.")
    print("========================================\n")

    while True:
        try:
            user_input = input("You: ").strip()
            if user_input.lower() in ["exit", "quit"]:
                speak("ðŸ‘‹ Goodbye, friend.")
                print("\nExiting...\n")
                sys.exit()

            if not user_input:
                continue

            print("\nðŸ§  Daniel is thinking...")
            reply = process_voice_message(orch, user_input)

            print(f"\nðŸ’¬ Daniel: {reply}\n")
            speak(reply)
            print("-"*60 + "\n")
            
        except concurrent.futures.TimeoutError as e:
            logger.error("Text mode timed out", exc_info=True)
            print(f"â±ï¸  {e}\n")
            continue

        except KeyboardInterrupt:
            print("\n\nðŸ‘‹ Interrupted. Goodbye!")
            sys.exit()
            
        except Exception:
            logger.exception("Text mode error")
            print("âŒ An error occurred. Continuing...\n")
            continue


def main():
    orch, choice = startup()

    # TEXT MODE
    if choice == "1":
        text_mode(orch)
        return

    # VOICE MODE
    mode = "voice"
    print_banner(mode)
    print("\nðŸ‘‚ Ready for voice input! Speak clearly when prompted.\n")

    while True:
        try:
            user_input, mode = get_user_input(mode)

            if not user_input:
                print("âš ï¸  No input detected. Let's try again.\n")
                continue

            if user_input.lower() in ["exit", "quit"]:
                speak("Goodbye!")
                break
            
            print(f"\nðŸ“ You said: \"{user_input}\"\n")

            print("ðŸ§  Daniel is thinking...")
            reply = process_message(orch, user_input)

            print(f"\nðŸ’¬ Daniel: {reply}\n")
            speak(reply)
            
            print("\n" + "-"*60 + "\n")

        except concurrent.futures.TimeoutError as e:
            logger.error("Voice mode timed out", exc_info=True)
            print(f"â±ï¸  {e}")
            continue

        except KeyboardInterrupt:
            print("\n\nðŸ‘‹ Interrupted. Goodbye!")
            break

        except FileNotFoundError as e:
            if "ffmpeg" in str(e).lower() or "WinError 2" in str(e):
                print("\n" + "="*60)
                print("âš ï¸  FFmpeg Not Found")
                print("="*60)
                print("Daniel AI has been updated to work WITHOUT FFmpeg.")
                print("If you're seeing this, please restart Daniel AI.")
                print("\nAlternatively, install FFmpeg (optional):")
                print("  choco install ffmpeg")
                print("="*60 + "\n")
            logger.exception("File not found error")
            print("âŒ An error occurred. Continuing...")
            continue

        except TimeoutError as e:
            logger.error("Processing timed out", exc_info=True)
            print(f"â±ï¸  {e}")
            continue

        except Exception:
            logger.exception("Main loop error")
            print("âŒ An error occurred. Continuing...")
            continue


if __name__ == "__main__":
    main()
