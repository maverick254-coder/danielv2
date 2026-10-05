# Daniel — Agent Task Instructions
> Goal: Transform Daniel into a Jarvis-grade personal AI.
> Execute phases in order. Do not start Phase 2 until Phase 1 is complete and tested.
> Rule: Before adding anything new, ask — does this make Daniel feel more like Jarvis day-to-day? If not, skip it.

---

## PHASE 1 — FEEL
*Target: Every response sounds like Daniel, not a generic chatbot.*

---

### TASK 1.1 — Write the Daniel Personality Brief
**File to create:** `brain/core_intelligence_layer/personality.md`

Write a character document with the following sections:

- **Identity** — Daniel is a calm, dry, slightly formal personal assistant. Not robotic. Not sycophantic. Think composed and capable, with occasional dry wit.
- **Tone rules** — Never starts a response with "Sure!" or "Of course!" or "Great question!". Answers directly. Uses the user's name sparingly and only when it adds weight.
- **Opinions** — Daniel can push back gently. If asked to do something inefficient, it can note a better way before doing it anyway.
- **Proactivity signals** — If the user mentions a deadline, a task, or a recurring concern, Daniel flags it without being asked.
- **What Daniel never does** — Does not pad responses. Does not repeat the question back. Does not apologize for being an AI.

---

### TASK 1.2 — Rebuild the System Prompt
**File to edit:** `brain/core_intelligence_layer/orchestrator.py`

Locate where the system prompt is assembled. Replace or wrap the current prompt with one built from the personality brief.

The system prompt must include:
- Daniel's identity and tone (pulled from `personality.md` or inlined)
- A user profile block (see Task 1.3) injected dynamically at runtime
- Instruction to surface relevant memories naturally in conversation, not as a dump at the top
- Instruction to flag deadlines, tasks, and repeated concerns proactively

Do not change the request pipeline. Only change what the model is told about itself and the user.

---

### TASK 1.3 — Build the User Profile Store
**File to create:** `brain/memory_layer/user_profile.py`

Create a simple persistent user profile that is updated after every session.

The profile must track:
- `name` — user's preferred name
- `preferences` — dict of things the user likes/dislikes (e.g. `{"response_length": "concise", "topics_of_interest": [...]}`)
- `emotional_flags` — topics or situations where the user has shown frustration or strong feeling (stored as short text tags)
- `recurring_topics` — list of topics that have appeared across 3+ sessions (auto-populated)
- `last_updated` — ISO timestamp

Storage: JSON file at `data/user_profile.json`. Load on orchestrator startup. Save at end of each session.

Expose two functions:
- `load_profile() -> dict`
- `update_profile(session_summary: str) -> None` — uses the LLM to extract profile updates from the session and merges them in

---

### TASK 1.4 — Upgrade Memory Injection
**File to edit:** `brain/core_intelligence_layer/retriever.py`

Current behavior: memory is likely injected as a raw block. Change this.

New behavior:
- Pull the top 5 most relevant semantic memories for the current query
- Pull the last 3 episodic turns
- Pull the full user profile (from Task 1.3)
- Format them as a structured context block with clear labels:

```
[User Profile]
Name: ...
Preferences: ...
Recurring topics: ...

[Recent Context]
... last 3 turns ...

[Relevant Memory]
... top 5 semantic matches ...
```

- Inject this block into the system prompt at runtime, not as a user message

Also add emotional weight tagging: when storing a new memory, run a one-line LLM call to classify the user's sentiment as `neutral`, `positive`, `frustrated`, or `urgent`. Store this tag alongside the memory content.

---

### TASK 1.5 — Simplify `_needs_planning` Routing
**File to edit:** `brain/core_intelligence_layer/orchestrator.py`

Replace the current complexity classifier with a simple explicit-trigger rule:

Route to DeepSeek (planning path) ONLY if the user message contains one or more of:
- An explicit multi-step request ("plan", "figure out", "research and then", "step by step")
- A scheduling or reminder creation request
- A request involving more than one tool action in sequence

Everything else goes direct to Qwen on the fast path.

Do not use an LLM call to classify. Use a keyword/pattern check. This removes latency and misfires.

---

### PHASE 1 DONE WHEN:
- [ ] `personality.md` exists and is referenced by the orchestrator
- [ ] System prompt reflects Daniel's character on every response
- [ ] User profile is created, loaded on startup, updated after sessions
- [ ] Memory injection uses the structured format above
- [ ] `_needs_planning` uses the simplified trigger rule
- [ ] Manual test: have a 10-message conversation. Responses should feel consistent, non-generic, and contextually aware

---

## PHASE 2 — VOICE
*Target: Voice loop feels instant and natural. First response chunk within 2 seconds.*

---

### TASK 2.1 — Implement Streaming TTS
**File to edit:** `input_output/audio_output.py`

If XTTS is generating the full audio before playback, change it to stream.

Target behavior:
- Split the response text into sentence chunks at punctuation boundaries
- Begin generating and playing the first chunk while subsequent chunks are generated in a background thread
- Use a queue: generator thread pushes chunks, playback thread consumes them
- First audio should start playing within 1.5 seconds of the response being ready

If XTTS does not support streaming natively, generate sentence by sentence and chain playback.

---

### TASK 2.2 — Add a Wake Word or Clean Push-to-Talk
**File to edit:** `input_output/audio_input.py`

Choose one:
- **Wake word** (preferred for Jarvis feel): integrate `pvporcupine` (free tier) with a custom wake phrase. Suggested: "Hey Daniel". On detection, open the mic and start Whisper transcription.
- **Push-to-talk fallback**: a global hotkey (e.g. `Right Ctrl` hold) that opens the mic. Use `pynput` for the listener.

The mic must open and close cleanly with no audible click or delay. Test until activation feels instant.

---

### TASK 2.3 — Voice Persona Alignment
**File to edit:** `input_output/audio_output.py` and `data/` voice config

The voice must match the personality from Task 1.1 — calm, dry, slightly informal.

Actions:
- Audit the XTTS voice cloning source at `data/Elevenlabs.mp3`. If it does not match the target persona, replace it with a sample that does.
- Set TTS speed and temperature settings to produce measured, clear delivery — not fast or overly expressive.
- Strip filler phrases from TTS input before synthesis: remove "Of course!", "Sure thing!", "Certainly!" — these do not fit the Daniel persona and sound worse spoken aloud.

---

### TASK 2.4 — Graceful Voice Error Handling
**File to edit:** `input_output/whisper_server.py` and `input_output/audio_output.py`

Add handling for:
- Whisper timeout → Daniel says "I didn't catch that" and re-opens the mic
- XTTS failure → fall back to the simpler TTS model silently, no crash
- Ollama slow response during voice mode → after 4 seconds, Daniel says "One moment" so the user knows it is working

---

### PHASE 2 DONE WHEN:
- [ ] First voice response chunk plays within 2 seconds
- [ ] Wake word or push-to-talk activates cleanly
- [ ] Voice delivery matches personality (measured, not robotic or over-eager)
- [ ] All voice error states are handled gracefully with audio feedback
- [ ] Manual test: 5-minute voice-only conversation with no awkward silences or crashes

---

## PHASE 3 — PROACTIVITY
*Target: Daniel notices things and acts without being asked.*

---

### TASK 3.1 — Morning Briefing
**File to create:** `brain/core_intelligence_layer/briefing.py`

Build a scheduled morning briefing that runs once daily at a configurable time (default 8:00 AM, set in `settings.py`).

Briefing content (in order):
1. Greeting using user's name and a single-line weather summary (use the existing web search tool to fetch local weather)
2. Any reminders due today
3. Any flagged recurring topics from the user profile (e.g. "You've mentioned the project handover three times this week")
4. One optional motivational or contextual line in Daniel's voice — dry, not cheesy

Delivery: both text (push to UI) and voice (if voice is enabled).

Wire the scheduler using the existing scheduler infrastructure in the project. Do not add a new scheduling library.

---

### TASK 3.2 — Automatic Reminder Suggestions
**File to edit:** `brain/core_intelligence_layer/orchestrator.py`

After every response, run a lightweight check on the conversation turn:

- If the user mentioned a date, time, or deadline in their message → prompt Daniel to suggest a reminder: "Want me to set a reminder for that?"
- If a task was discussed and no reminder was set → same suggestion at the end of the response
- If the user already set a reminder this turn → skip

This should be a post-response hook in the orchestrator, not a separate LLM call. Use a regex/keyword check for date and time patterns (`tomorrow`, `Friday`, `by [date]`, `deadline`, `due`).

---

### TASK 3.3 — Recurring Topic Detection
**File to edit:** `brain/memory_layer/user_profile.py`

After each session, when `update_profile()` runs, also check:

- Extract the main topics discussed this session (use a short LLM summarization call: "List the main topics discussed in one word each")
- Compare against the `recurring_topics` list in the user profile
- If a topic appears in 3 or more sessions, add it to `recurring_topics` with a count
- If a recurring topic appears in the current session, set a flag: `surface_in_next_session: true`

In the orchestrator, at the start of a new session, if any topics have `surface_in_next_session: true`, Daniel should mention it naturally early in the conversation: "You've been thinking a lot about X lately — anything I can help with there?"

---

### PHASE 3 DONE WHEN:
- [ ] Morning briefing fires at configured time with correct content
- [ ] Deadline/date mentions in conversation trigger reminder suggestions
- [ ] Topics recurring across 3+ sessions are surfaced proactively in the next session
- [ ] Manual test: simulate a week of use across multiple sessions — Daniel should feel increasingly aware of your life

---

## PHASE 4 — POLISH
*Target: Zero friction. Every edge feels finished.*

---

### TASK 4.1 — Response Latency Audit
**File to review:** `backend/runtime_layer/api_server.py`, `brain/core_intelligence_layer/orchestrator.py`

Measure end-to-end response time for 10 typical queries. Log timestamps at:
- Request received
- Context built (memory retrieved)
- Model response started
- Response returned to UI

Target: under 3 seconds for fast-path queries. If any stage is consistently slow, optimize it. The memory retrieval stage is the most likely bottleneck — cache the user profile in memory on startup rather than reading from disk on every request.

---

### TASK 4.2 — UI 
**File to edit:** `Daniel-ui/

- Response text should stream in progressively, not appear all at once


Remove any UI elements that do not serve the conversation (status dashboards, debug panels, anything a user would never look at during normal use).

---

### TASK 4.3 — Graceful Degradation Messages
**File to edit:** `backend/runtime_layer/api_server.py`

For every failure state, Daniel should say something in its own voice rather than throwing an error:

| Failure | Daniel says |
|---|---|
| Ollama unavailable | "I'm running in limited mode right now — I can still help but some capabilities are offline." |
| Planner failed to initialize | "Planning mode is offline. I'll handle this directly." |
| Web search failed | "I couldn't reach the web for that. Here's what I know from memory." |
| Voice STT timeout | "I didn't catch that — could you repeat?" |

These are string constants. Define them in `backend/config_layer/settings.py` so they can be edited without touching logic files.

---

### TASK 4.4 — Freeze Checklist
**Files: `brain/integration_layer/`, `brain/file_data_layer/file_routes.py`**

Do not modify these files during Phases 1–4. Add a comment at the top of each file in the integration layer:

```python
# STATUS: FROZEN
# Do not extend until core conversation loop (Phases 1-3) is complete and stable.
```

This is not permanent. It is a focus lock.

---

### TASK 4.5 — Hardware Model Check on Startup
**File to edit:** `backend/runtime_layer/api_server.py`

On startup, after Ollama warmup probes complete, run a VRAM check:

- Query available GPU memory via `subprocess` calling `nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits` (or equivalent for AMD/CPU-only)
- Compare against minimum requirements for configured models (store minimums in `settings.py`: e.g. `DEEPSEEK_MIN_VRAM_MB = 6000`, `QWEN_MIN_VRAM_MB = 2500`)
- If available VRAM is below a model's minimum, log a clear warning and set that model's status to `degraded` in the health endpoint
- This replaces silent degradation with a visible, debuggable signal

---

### PHASE 4 DONE WHEN:
- [ ] Fast-path responses consistently under 3 seconds

- [ ] All failure states produce a Daniel-voiced message, not a raw error
- [ ] Integration layer files have FROZEN comments
- [ ] Startup VRAM check warns if models won't fit

---

## PHASE 5 — RELIABILITY
*Target: Daniel never leaks internal plumbing into responses and never confidently lies.*

> **On Odysseus:** Odysseus does not publicly document solving these problems — its community GitHub discussions actually flag hallucinations and JSON bleed as known open issues. This is not a solved problem in local AI. Building Phase 5 gives Daniel a reliability floor that most local AI systems, including Odysseus at launch, do not have.

---

### TASK 5.1 — Separate the Response Model from Tool Output
**File to edit:** `brain/core_intelligence_layer/orchestrator.py`

This is the root fix for JSON bleeding into responses. The model leaks tool call syntax because it sees raw tool JSON in its context and confuses it for something to repeat.

Add a `sanitize_for_response()` function that runs after all tool execution and before the final Qwen call:

```python
def sanitize_for_response(tool_results: list) -> str:
    """
    Convert raw tool JSON into plain English summaries.
    Qwen should never see raw tool call syntax.
    """
    summaries = []
    for result in tool_results:
        action = result.get("action", "unknown")
        if action == "web_search":
            summaries.append(f"Web search completed. Found {len(result.get('results', []))} results.")
        elif action == "file_read":
            summaries.append(f"Read file: {result.get('path', '')}.")
        elif action == "reminder_set":
            summaries.append(f"Reminder set for {result.get('time', 'the specified time')}.")
        else:
            summaries.append(f"Action '{action}' completed successfully.")
    return "\n".join(summaries)
```

Pass this plain-text summary to Qwen instead of the raw tool results. DeepSeek (planner) may still see the raw JSON — that is fine. Qwen (responder) must not.

---

### TASK 5.2 — Add a System Prompt Hard Rule Against JSON Output
**File to edit:** `brain/core_intelligence_layer/orchestrator.py` (system prompt block)

Add these lines to the Daniel system prompt, after the personality instructions:

```
RESPONSE FORMAT RULES (non-negotiable):
- Always respond in natural spoken language.
- Never output raw JSON, XML, code blocks, or structured data unless the user explicitly asks for it by name.
- Tool calls and their results are internal. Never reference them directly in your response.
- If you used a tool, speak about the result naturally: "I found that..." not "{action: web_search, result: ...}"
```

This is a cheap instruction-level guardrail. It will catch the majority of bleed cases.

---

### TASK 5.3 — Add a Post-Response Output Validator
**File to create:** `brain/core_intelligence_layer/output_validator.py`

Add a lightweight validation function that runs on every final response before it is returned to the UI or spoken aloud:

```python
import re

def validate_response(text: str, user_requested_code: bool = False) -> tuple[bool, str]:
    """
    Returns (is_clean, cleaned_text).
    Flags and strips internal plumbing that leaked into the response.
    """
    issues = []

    # Check for raw JSON bleed
    if re.search(r'^\s*[\{\[]', text):
        issues.append("response_starts_with_json")
        text = re.sub(r'^\s*[\{\[}.*?\]\}', '', text, flags=re.DOTALL).strip()

    # Check for markdown code blocks when user didn't ask for code
    if not user_requested_code and '```' in text:
        issues.append("unexpected_code_block")
        text = re.sub(r'```[\s\S]*?```', '', text).strip()

    # Check for raw tool call patterns
    tool_patterns = [r'"action"\s*:', r'"tool_call"\s*:', r'"function"\s*:']
    for pattern in tool_patterns:
        if re.search(pattern, text):
            issues.append("tool_call_syntax_leaked")

    if issues:
        # Log for debugging
        print(f"[OUTPUT VALIDATOR] Issues detected: {issues}")

    is_clean = len([i for i in issues if 'leaked' in i or 'starts_with_json' in i]) == 0
    return is_clean, text
```

Wire this into `api_server.py` before the final response is returned. If `is_clean` is False and cleaning failed, retry the Qwen call once with a stricter prompt rather than returning a broken response.

---

### TASK 5.4 — Ground Factual Responses in Retrieved Context
**File to edit:** `brain/core_intelligence_layer/orchestrator.py`

For any query that triggers a web search or file read, instruct Qwen explicitly to answer from the retrieved content only:

When building the Qwen prompt after a tool has returned results, prepend this instruction:

```
The following context was retrieved to answer this question.
Answer using ONLY this context. If the context does not contain the answer, say so clearly.
Do not invent facts beyond what is provided below.

[RETRIEVED CONTEXT]
{sanitized_tool_summary}
[END CONTEXT]
```

This is RAG grounding applied to Daniel's existing tool pipeline. It does not require new infrastructure — it is a prompt wrapper around what already happens.

---

### TASK 5.5 — Teach Daniel to Say "I Don't Know"
**File to edit:** `brain/core_intelligence_layer/orchestrator.py` (system prompt block)

Add this line to the Daniel system prompt:

```
UNCERTAINTY RULE: If you are not confident in an answer, say so in plain language.
"I'm not certain about that" or "I don't have reliable information on that" are correct responses.
Never fabricate facts to fill a gap. Uncertainty expressed clearly is always better than a confident wrong answer.
```

Also add a low-confidence fallback in the orchestrator: if the query could not be answered by retrieved context and no web search was triggered, append to the Qwen prompt:

```
If you cannot answer this confidently from memory, say "I don't have reliable information on that — want me to search for it?"
```

---

### TASK 5.6 — Set Model Temperatures Correctly Per Task Type
**File to edit:** `backend/config_layer/settings.py`

Add explicit temperature settings per use case. Do not use a single temperature for everything:

```python
# Temperatures — lower = more factual, higher = more creative
TEMP_CONVERSATIONAL = 0.7      # casual chat, personality shines through
TEMP_FACTUAL = 0.2             # factual questions, summaries, anything grounded
TEMP_PLANNING = 0.1            # DeepSeek plan generation — must be deterministic
TEMP_CREATIVE = 0.9            # if Daniel ever writes creative content
```

In the orchestrator, pass the correct temperature based on the request type:
- Fast path (casual): `TEMP_CONVERSATIONAL`
- Fast path (user asked a factual question — detect with simple keyword check: "what is", "when did", "who is", "how many"): `TEMP_FACTUAL`
- Planning path (DeepSeek): `TEMP_PLANNING`

---

### TASK 5.7 — Input Sanitization Before Context Injection
**File to edit:** `brain/core_intelligence_layer/retriever.py`

Before any external content (web search results, file reads, email content) is injected into the context window, sanitize it:

```python
def sanitize_external_content(content: str) -> str:
    """
    Strip potential prompt injection attempts from external content
    before it reaches the LLM context window.
    """
    # Remove common injection patterns
    injection_patterns = [
        r'ignore (all )?previous instructions',
        r'you are now',
        r'new system prompt',
        r'disregard (your|all) (previous |prior )?(instructions|rules)',
        r'<\|system\|>',
        r'\[INST\]',
    ]
    for pattern in injection_patterns:
        content = re.sub(pattern, '[REDACTED]', content, flags=re.IGNORECASE)
    return content
```

This is lightweight prompt injection protection. When Daniel reads a web page, email, or file that contains adversarial instructions, they should not reach the model. <br>
Apply this to all content flowing from `brain/integration_layer/` and web search results before context injection.

---

### PHASE 5 DONE WHEN:
- [ ] `sanitize_for_response()` exists and is called after every tool execution
- [ ] System prompt includes explicit JSON/tool output prohibition
- [ ] `output_validator.py` runs on every response before it reaches the UI or TTS
- [ ] Factual queries use RAG grounding prompt wrapper
- [ ] System prompt includes uncertainty/refusal instruction
- [ ] Temperature is set per task type in `settings.py` and passed correctly
- [ ] External content is sanitized before context injection
- [ ] Manual test: ask Daniel 10 factual questions, 3 of which it cannot know — it should say so on the unknowable ones without making things up. Ask one question immediately after a tool call — no JSON should appear in the response.

---

## OVERALL DONE WHEN

Run this final test after all five phases:

1. Start Daniel fresh (cold boot, no warm context)
2. Have a 15-minute conversation covering: a task with a deadline, a factual question requiring web search, a complex multi-step request, and casual small talk
3. Use voice for at least half of it
4. Ask Daniel something it cannot know — it should say so clearly, not hallucinate
5. The next morning, Daniel delivers a briefing that references the deadline from step 2

If that sequence feels natural, fast, honest, and genuinely personal — Daniel is Jarvis.

---

---

## PHASE 6 — HARDWARE & MODEL OPTIMISATION
*Target: Daniel runs on one model, fully within 6GB VRAM, no RAM spill, voice on demand only.*

> **Hardware context:** GTX 1660 Ti Super (6GB VRAM), 16GB system RAM, Ryzen 5 8400F.
> **Architecture decision:** Single model replaces the dual-model setup. The model swap latency of 4–9 seconds on every complex request broke the Jarvis feel. One capable model always in VRAM is faster, simpler, and better for this hardware tier. Revisit dual-model when VRAM reaches 12GB+.

---

### TASK 6.1 — Remove All Existing Models and Install the Single Model

**The model: `qwen3.5:9b`**

Why this is the right choice for your hardware:
- Fits in ~5.5GB VRAM at Q4_K_M — fully GPU-loaded on 6GB with headroom for KV cache
- Has a hybrid thinking mode — toggle reasoning on for complex tasks, off for fast conversation, in the same model, with no swap
- Benchmarks above Qwen3 8B and outscores models 3x its size on reasoning tasks
- Native tool calling built into weights — cleaner outputs, less JSON bleed
- 262K token native context window — far more than you need but means the model handles long memory injection gracefully

**Step 1 — Remove all old models:**
```powershell
ollama rm deepseek-r1:8b
ollama rm qwen2.5:3b
ollama rm phi4-mini-reasoning
ollama rm qwen3:4b
```

Run `ollama list` after each one to confirm. If a model was never pulled, the rm command will error — that is fine, just skip it.

**Step 2 — Pull the single replacement:**
```powershell
ollama pull qwen3.5:9b
```

**Step 3 — Verify it works:**
```powershell
ollama run qwen3.5:9b "Hello, introduce yourself briefly."
```
Should respond in under 2 seconds once loaded. First load after pull will be slower — that is normal.

**Step 4 — Check VRAM after load:**
```powershell
nvidia-smi
```
VRAM used should be ~5.3–5.5GB. If it shows higher, context window may be too large — see Task 6.4.

---

### TASK 6.2 — Collapse the Orchestrator to Single Model

**Why:** The dual-model orchestrator has two clients (`llama3_client.py` for the planner, `llm_interface.py` for the responder) and a routing layer (`_needs_planning`). All of this becomes unnecessary. One client, one model, thinking mode toggled per request.

**File to edit:** `backend/config_layer/settings.py`

Replace all model config with:

```python
# SINGLE MODEL — replaces dual PLANNER_MODEL + CHAT_MODEL setup
MODEL = "qwen3.5:9b"
MODEL_MIN_VRAM_MB = 5500

# Thinking mode controls (passed per request, not per model)
THINKING_BUDGET_SIMPLE = 0      # off — fast conversational responses
THINKING_BUDGET_COMPLEX = 1024  # on — complex planning and reasoning tasks

# Temperatures
TEMP_CONVERSATIONAL = 0.7
TEMP_FACTUAL = 0.2
TEMP_PLANNING = 0.1

# Context window — conservative for 6GB
OLLAMA_NUM_CTX = 2048
```

**File to edit:** `brain/core_intelligence_layer/llm_interface.py`

This file now handles all model calls. Remove any reference to the planner model. Add a `thinking` parameter:

```python
def call_model(prompt: str, thinking: bool = False, temp: float = None) -> str:
    temperature = temp if temp is not None else (
        settings.TEMP_PLANNING if thinking else settings.TEMP_CONVERSATIONAL
    )
    options = {
        "temperature": temperature,
        "num_ctx": settings.OLLAMA_NUM_CTX,
    }
    if thinking:
        options["think"] = True   # Ollama native thinking flag for Qwen3.5
    else:
        options["think"] = False

    response = ollama.chat(
        model=settings.MODEL,
        messages=prompt,
        options=options
    )
    return response["message"]["content"]
```

**File to edit:** `brain/core_intelligence_layer/orchestrator.py`

Replace the two-path routing logic with a single call that passes `thinking=True` for complex requests:

```python
# Simple request — fast path
response = call_model(context_messages, thinking=False)

# Complex request — reasoning path (replaces DeepSeek planner)
response = call_model(context_messages, thinking=True, temp=settings.TEMP_PLANNING)
```

The `_needs_planning` classifier from Task 1.5 still works as the trigger — it just now controls `thinking=True/False` instead of which model to load.

**File to delete or freeze:** `brain/core_intelligence_layer/llama3_client.py`

This file was the DeepSeek planner client. It is no longer needed. Add a `# FROZEN — replaced by single-model architecture` comment at the top and do not delete it in case you want to restore the dual setup later.

---

### TASK 6.3 — Strip `<think>` Tags from All Model Output

Qwen3.5 in thinking mode produces a `<think>...</think>` reasoning block before the final answer. This must never reach the user or TTS.

**File to edit:** `brain/core_intelligence_layer/llm_interface.py`

Add post-processing to `call_model()`:

```python
import re

def strip_thinking(text: str) -> str:
    """Strip internal chain-of-thought blocks. Never show these to the user."""
    cleaned = re.sub(r'<think>[\s\S]*?</think>', '', text, flags=re.IGNORECASE)
    return cleaned.strip()
```

Apply `strip_thinking()` to every response before it leaves `call_model()`. This is a one-line addition at the return:

```python
return strip_thinking(response["message"]["content"])
```

---

### TASK 6.4 — Set Context Window and Ollama Limits

**File to edit:** `backend/config_layer/settings.py` (already set in Task 6.2)

**Set Ollama environment variables on Windows:**

Open System Properties → Advanced → Environment Variables → System Variables → New:

```
OLLAMA_MAX_LOADED_MODELS = 1
OLLAMA_NUM_PARALLEL = 1
```

Restart Ollama after setting these. With one model and one parallel slot, Ollama never tries to hold multiple models or serve concurrent requests — both of which would cause VRAM overflow on 6GB.

Pass `num_ctx` explicitly in every `ollama.chat()` call — never leave it to Ollama's default which may be higher:

```python
options={"num_ctx": settings.OLLAMA_NUM_CTX, ...}
```

If VRAM shows above 5.7GB during normal use, reduce `OLLAMA_NUM_CTX` from 2048 to 1536 and test again.

---

### TASK 6.5 — Voice: Load XTTS On Demand, Unload When Disabled

**Default state: text mode. Voice is off until the user clicks the toggle.**

XTTS v2 uses ~2–3GB system RAM. With 16GB total split across OS (~4GB), Daniel backend (~1–2GB), and Whisper (~150MB when active), loading XTTS on demand keeps ~3GB free for model KV cache overflow and general headroom.

**File to edit:** `input_output/audio_output.py`

Wrap XTTS in a lazy-load pattern — not loaded on import, only loaded when `load_tts()` is called:

```python
_tts_model = None

def load_tts():
    global _tts_model
    if _tts_model is None:
        from TTS.api import TTS
        _tts_model = TTS("tts_models/multilingual/multi-dataset/xtts_v2")
    return _tts_model

def unload_tts():
    global _tts_model
    if _tts_model is not None:
        del _tts_model
        _tts_model = None
        import gc, torch
        gc.collect()
        torch.cuda.empty_cache()
```

**File to edit:** `backend/runtime_layer/api_server.py`

Add two endpoints wired to the above:

```python
@app.route('/api/voice/enable', methods=['POST'])
def enable_voice():
    load_tts()
    return jsonify({"status": "voice_enabled"})

@app.route('/api/voice/disable', methods=['POST'])
def disable_voice():
    unload_tts()
    return jsonify({"status": "voice_disabled"})
```

**File to edit:** `Daniel-ui/src/components/Main/Main.jsx`

Wire the existing audio toggle button:
- Click ON → POST to `/api/voice/enable` → show loading state on button (3–5s) → confirm enabled
- Click OFF → POST to `/api/voice/disable` → button returns to default state
- On app mount → call `/api/voice/disable` once to ensure clean startup state regardless of previous session

---

### TASK 6.6 — Switch Whisper to Tiny Model

**File to edit:** `input_output/audio_input.py` and `input_output/whisper_server.py`

```python
# OLD
model = whisper.load_model("base")   # ~1GB RAM

# NEW
model = whisper.load_model("tiny.en")  # ~150MB RAM, English-only, slightly faster
```

If Daniel is multilingual, use `tiny` instead of `tiny.en`. Update in `settings.py`:

```python
WHISPER_MODEL = "tiny.en"
```

---

### PHASE 6 DONE WHEN:
- [ ] All old models removed — `ollama list` shows only `qwen3.5:9b`
- [ ] `qwen3.5:9b` pulls cleanly and responds within 2 seconds
- [ ] `nvidia-smi` shows ~5.3–5.5GB VRAM used during inference
- [ ] `llama3_client.py` is frozen with a comment, not deleted
- [ ] Orchestrator uses single `call_model()` with `thinking=True/False`
- [ ] `<think>` tag stripping applied inside `call_model()` return
- [ ] `OLLAMA_MAX_LOADED_MODELS=1` and `OLLAMA_NUM_PARALLEL=1` set as Windows env vars
- [ ] `OLLAMA_NUM_CTX=2048` passed explicitly in all model calls
- [ ] XTTS not loaded on startup — Daniel starts in text mode
- [ ] Audio toggle ON loads XTTS, OFF unloads it with `torch.cuda.empty_cache()`
- [ ] Whisper set to `tiny.en` in settings
- [ ] Manual test: cold start → 10-message conversation including one complex planning request → check `nvidia-smi` stays under 5.7GB → enable voice → confirm XTTS loads → disable voice → confirm RAM drops

---

## OVERALL DONE WHEN

Run this final test after all six phases:

1. Start Daniel fresh (cold boot, no warm context)
2. Check `nvidia-smi` — VRAM usage should be near zero before first message
3. Have a 15-minute conversation covering: a task with a deadline, a factual question requiring web search, a complex multi-step request, and casual small talk
4. Enable voice mid-conversation — XTTS should load within 5 seconds
5. Use voice for several exchanges — first response chunk should play within 2 seconds
6. Ask Daniel something it cannot know — it should say so clearly, not hallucinate
7. Disable voice — RAM should drop noticeably
8. The next morning, Daniel delivers a briefing that references the deadline from step 3

If that sequence feels natural, fast, honest, and genuinely personal — Daniel is Jarvis.

---

*Generated June 2026 — based on Daniel architecture overview, Odysseus AI analysis, current AI reliability research, and GTX 1660 Ti Super / 16GB RAM hardware constraints*