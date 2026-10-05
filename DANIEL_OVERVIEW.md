# Daniel Overview

Daniel is a local-first AI assistant that combines:

- a Python backend for orchestration, memory, tools, model routing, file APIs, and voice services
- a React frontend for chat, dashboard views, and voice UX

The current system is designed around a deterministic request pipeline and a split two-model strategy:

- fast path for simple conversation
- deep path for complex reasoning/planning

This document is an implementation map of what Daniel does now, how requests move through the stack, and where each capability lives.

## System At A Glance

Core runtime:

- API entrypoint: [backend/runtime_layer/api_server.py](backend/runtime_layer/api_server.py)
- Main orchestrator: [brain/core_intelligence_layer/orchestrator.py](brain/core_intelligence_layer/orchestrator.py)
- Conversation interface: [brain/core_intelligence_layer/llm_interface.py](brain/core_intelligence_layer/llm_interface.py)
- Reasoning client: [brain/core_intelligence_layer/llama3_client.py](brain/core_intelligence_layer/llama3_client.py)
- Memory adapter: [brain/core_intelligence_layer/retriever.py](brain/core_intelligence_layer/retriever.py)

Data and integrations:

- Memory systems: [brain/memory_layer/](brain/memory_layer/)
- File and database layer: [brain/file_data_layer/](brain/file_data_layer/)
- Optional integrations: [brain/integration_layer/](brain/integration_layer/)

Audio path:

- Input (speech to text): [input_output/audio_input.py](input_output/audio_input.py)
- Output (text to speech): [input_output/audio_output.py](input_output/audio_output.py)
- Web voice service: [input_output/whisper_server.py](input_output/whisper_server.py)

Frontend shell:

- App shell and view routing: [Daniel-ui/src/App.jsx](Daniel-ui/src/App.jsx)
- Main chat experience: [Daniel-ui/src/components/Main/Main.jsx](Daniel-ui/src/components/Main/Main.jsx)
- Main dashboard surface: [Daniel-ui/src/components/Main/Main.jsx](Daniel-ui/src/components/Main/Main.jsx)

## What Daniel Is

Daniel is an orchestrator-first local assistant platform, not just a single chat model wrapper.

At runtime it combines:

- model routing and planning (DeepSeek + Qwen)
- tool execution (search, code, command, file, utility actions)
- memory retrieval and writeback (episodic + semantic)
- personality and emotion shaping
- file management APIs (batch + chunked uploads, metadata, sharing)
- optional browser/email/knowledge graph integrations
- optional voice service (Whisper STT + XTTS TTS)

## What Daniel Does

Core capabilities currently exposed by backend endpoints and orchestrator actions:

- chat requests through `/api/chat` with timeout-protected execution
- model and health diagnostics through `/api/llm-status`, `/api/models/status`, `/api/health`
- runtime metrics via `/api/metrics`
- environment context snapshot via `/api/context`
- system restart and model warmup via `/api/system/restart`
- action execution endpoint via `/api/execute`
- file APIs mounted at `/api/files` (upload, batch upload, resumable chunked upload, and file management operations)

Agent/tool abilities include:

- web search, summarization, and calculation
- run code and execute shell commands (guarded by tool handlers)
- file read/write/list/analyze operations
- reminders (set/list/clear)
- optional browser automation (scrape/screenshot/form/monitor)
- optional Gmail integration (read/search/summarize/send)
- optional knowledge graph operations

## Runtime Logic Flow

Daniel handles requests in this order:

1. User interacts through the frontend (text or voice).
2. Frontend sends request to Flask backend.
3. Backend routes to orchestrator-first handling in [backend/runtime_layer/api_server.py](backend/runtime_layer/api_server.py).
4. Orchestrator builds context (recent episodic memory + semantic recalls + optional external context).
5. Orchestrator classifies complexity (`_needs_planning`):
   - simple prompt: direct conversational path
   - complex prompt: planning path
6. If complex and planner enabled, DeepSeek creates structured JSON action plan.
7. Orchestrator executes plan steps through action handlers and tools.
8. Orchestrator sanitizes and composes the final spoken/user-facing response.
9. Personality/emotion styling is applied before returning text.
10. Backend returns final response to UI.
11. If voice output is enabled, the response is spoken.

This design keeps behavior deterministic and easier to debug: input -> route -> decide -> execute -> respond.

## Two-LLM Design

Daniel uses two local LLM roles:

- DeepSeek (`deepseek-r1:8b`): reasoning/planning model
- Qwen (`qwen2.5:3b`): conversational execution/response model

Why this split:

- better responsiveness for normal conversation
- deeper reasoning when tasks are complex
- cleaner separation of planning vs. dialogue

Current model behavior:

- planner path uses the reasoning client in [brain/core_intelligence_layer/llama3_client.py](brain/core_intelligence_layer/llama3_client.py)
- response path uses [brain/core_intelligence_layer/llm_interface.py](brain/core_intelligence_layer/llm_interface.py)
- both are backed by local Ollama

Availability and fallback behavior:

- if Ollama is unavailable, backend falls back to mock mode
- if planner cannot initialize, orchestrator continues in direct response mode
- warmup probes validate both model tags before reporting optimal status

## Brain Architecture

Daniel’s “brain” is a layered pipeline, not a single file:

- Orchestrator chooses the path for each request.
- LLM interfaces generate plans or responses.
- Memory layer injects and stores relevant context.
- Tool layer executes concrete actions.
- Integrations add optional capabilities such as browser, email, or knowledge graph operations.

In practical terms:

- simple prompts stay fast
- complex prompts use deeper reasoning
- actionable prompts can trigger tools
- memory improves continuity over time

## Memory System

Memory is split by role:

- episodic memory stores recent events and exchanges
- semantic memory stores indexed snippets for retrieval

The adapter in [brain/core_intelligence_layer/retriever.py](brain/core_intelligence_layer/retriever.py) exposes both function-style helpers and a `MemoryRetriever` class for orchestrator compatibility.

## Voice System

There are two voice paths:

- local interactive path through [input_output/audio_input.py](input_output/audio_input.py) and [input_output/audio_output.py](input_output/audio_output.py)
- HTTP voice microservice through [input_output/whisper_server.py](input_output/whisper_server.py)

Voice service details:

- STT: Whisper base model
- TTS: XTTS v2 with fallback to a simpler model when necessary
- custom voice cloning source file: `data/Elevenlabs.mp3`

## File Platform

File APIs in [brain/file_data_layer/file_routes.py](brain/file_data_layer/file_routes.py) provide:

- single and batch uploads
- resumable chunked uploads for large/unreliable transfers
- validation, extension filtering, and size guardrails
- integration with file manager/storage backend

This makes Daniel usable as both an assistant and a local file workflow backend.

## Configuration Surface

Primary runtime knobs are in [backend/config_layer/settings.py](backend/config_layer/settings.py):

- planner enable/disable
- planner and chat model tags
- model temperatures
- memory limits
- audio settings
- storage/database settings
- debug/dry-run flags

## Build And Launch

Quick start:

1. Start backend:
   - `python -m backend.runtime_layer.api_server`
2. Start frontend from [Daniel-ui/](Daniel-ui/):
   - `npm run dev`
3. Open the UI in browser at http://localhost:3090.

Launcher scripts are in [scripts/launchers/](scripts/launchers/).

## Current Product Direction

The monitor-centric UI/core path has been removed from active runtime. Daniel is now focused on the local assistant experience:

- conversation
- reasoning
- memory
- tool use
- voice I/O
- file intelligence and upload workflows

This reduces complexity and makes iteration safer while the core agent behavior is stabilized.

## Related Docs

- [START_HERE.md](START_HERE.md)
- [Daniel-ui/README.md](Daniel-ui/README.md)
- [Daniel-ui/DOCUMENTATION_INDEX.md](Daniel-ui/DOCUMENTATION_INDEX.md)
- [backend/runtime_layer/api_server.py](backend/runtime_layer/api_server.py)
- [brain/core_intelligence_layer/orchestrator.py](brain/core_intelligence_layer/orchestrator.py)

Use this file as the top-level architecture map, then drill into code and component docs for implementation detail.
