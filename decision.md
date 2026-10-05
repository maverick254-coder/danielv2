# Decision Log

## 2026-04-01: LLM Provider Abstraction and Modularization

### Context
- Daniel is evolving to support both local and (future) cloud LLMs, with a hybrid/fallback strategy.
- Hardware: 16GB RAM, GTX 1660 Ti GPU. Optimize for local/hybrid, avoid squeezing resources.
- No paid APIs for now; focus on best free/local options.

### Decisions
- Maintain this decision.md as a living log for all major architecture/planning/results.
- Start modularization with the LLM provider abstraction (base_provider.py, local_provider.py, cloud_provider.py, fallback_provider.py).
- Design for hybrid intelligence: local-first, fallback to cloud (when available), with explicit backend API.
- Scaffold provider interface and concrete classes for immediate use, keeping cloud hooks ready for future.
- Prioritize backend modularity and explicitness for current expansion phase.



### Progress Update (2026-04-01)
- Execution blueprint created and approved.
- Provider abstraction files scaffolded:
	- brain/providers/base_provider.py
	- brain/providers/local_provider.py
	- brain/providers/cloud_provider.py
	- brain/providers/fallback_provider.py
- Provider abstraction integrated with orchestrator (brain/core_intelligence_layer/orchestrator.py):
	- Orchestrator now uses provider interface for LLM calls (local/hybrid ready).
- LocalProvider.generate() implemented: uses local LLM (ChatOllama or ollama CLI) with memory context and indexing.
- Next: Test provider-based orchestrator flow and validate fallback logic.

### Next Steps
1. Integrate provider abstraction with orchestrator (brain/core_intelligence_layer/orchestrator.py).
2. Update runtime logic to use BaseProvider interface.
3. Test local and fallback logic.
4. Update this log with each major build/change.

---

## [Add new entries above this line with date, context, decisions, and results]

## 2026-04-30: Daniel Runtime Stabilization and UI Entry Point

### Context
- Daniel now has a consolidated Python runtime under `.venv` and the backend is running from `backend/runtime_layer/api_server.py`.
- The main runtime focus is hardening the staged chat path, memory handling, metrics, and unload behavior before expanding features.
- `new-ui/LibreChat` is the active UI candidate for Daniel; it can run locally, but the first startup check showed a port collision on `3090`, so Vite moved to `3091`.
- The full LibreChat backend path currently needs MongoDB on `127.0.0.1:27017`; without it, the backend crashes before the UI can fully connect.
- LibreChat also expects a `librechat.yaml` config file; for this local setup, `CONFIG_PATH` now points to `librechat.example.yaml` so the backend can boot.

### What We Have
- Backend runtime hardening:
	- bounded staged queue and worker concurrency
	- memory soft/critical gating
	- unload attempt path with orchestrator-first behavior and Ollama fallback
	- split latency metrics for simple vs deep chat paths
	- metrics endpoint and Prometheus scrape support
- Launcher and health support:
	- `.venv`-based startup flow
	- headless health checks for Windows and Unix
	- preflight alignment for launch scripts
- UI status:
	- LibreChat frontend starts locally
	- default dev port `3090` was busy, so the app is reachable on `http://localhost:3091/`
	- LibreChat backend now reaches `Server listening at http://localhost:3080`
	- remaining startup noise is Meilisearch fetch failures and default secret warnings, but they do not stop the backend from listening

### Main Scope
1. Keep Daniel stable and observable on the current local stack.
2. Finish the `LibreChat` adaptation path so Daniel can use it as the UI layer.
3. Remove unused files, dead test artifacts, and unused imports only after verifying they are not part of the active startup path.
4. Add focused tests for staged queue behavior, metrics, and memory-triggered unload behavior.

### UI Direction
- Keep `LibreChat` as the base interface rather than building a second UI from scratch.
- Brand the auth and startup surfaces around Daniel first, then extend into chat chrome and layout polish.
- Prefer existing hooks and config-driven title/theme settings before adding custom runtime logic.
- Treat `client/src/App.jsx`, `client/src/components/Auth/AuthLayout.tsx`, and `client/src/routes/Layouts/Startup.tsx` as the first UI control points.

### Todo List
1. Update this decision log with the current state and active scope.
2. Customize LibreChat for Daniel's branding and runtime integration.
3. Run a targeted cleanup pass for unused test files and stale markdown files.
4. Remove unused imports and dead code only where verified by usage.
5. Add or extend tests for the runtime guards and metrics.

### Next Steps
1. Verify the LibreChat backend/startup dependencies so the UI can connect to Daniel cleanly.
2. Identify repo files that are clearly unused before deleting anything.
3. Make the first small UI customization pass after the startup path is stable.
4. Decide whether to run LibreChat through Docker Compose or provide a local MongoDB instance for the dev backend.
5. Replace placeholder secrets and decide whether to add a real `librechat.yaml` instead of relying on the example config.

---

## 2026-04-30: LibreChat → Daniel UI Conversion & Stable Dev Stack

### Context
- Copied `new-ui/LibreChat` → `Daniel-ui/` at repository root (non-destructive copy, original remains for rollback).
- Updated branding: package names, PWA manifest, `.env` titles, and vite config for minimal Daniel identity.
- All three dev servers boot cleanly:
  - Daniel Python backend: `http://localhost:5000` (Flask, Ollama integration, memory monitoring)
  - ui Node backend: `http://localhost:3080` (LibreChat/Express, MongoDB-backed, config from `librechat.example.yaml`)
  - ui frontend: `http://localhost:3090` (Vite dev server, responsive)
- Smoke tests pass:
  - `/api/health` on Daniel backend: 200 OK
  - `/api/endpoints` on ui backend: 401 Unauthorized (endpoint exists, auth active)
  - Frontend boots without errors and is accessible

### Decisions
1. Keep package scopes (`@librechat/*`, `librechat-data-provider`) unchanged for now—focus on folder/name and visible branding.
2. Disable Meili sync by default (`MEILI_NO_SYNC=true` in env) but do not delete code; keeps rollback easier.
3. Hide multi-LLM UI components behind feature flags (non-destructive first pass) before destructive pruning.
4. MongoDB is running locally; use it for dev testing until a streamlined local or Docker setup is finalized.
5. LibreChat backend is a stable dev server; do not prune features until UI branding is complete and feature flags are in place.

### Progress
✅ Copied `LibreChat` to top-level `Daniel-ui` folder  
✅ Updated branding (package name, manifest, env titles)  
✅ Started Daniel Python backend successfully  
✅ Started Daniel-ui backend successfully (cleared port conflict, nodemon watching)  
✅ Started Daniel-ui frontend successfully  
✅ Verified all three servers responsive and stable  

### Stable Dev Stack State
- All processes running independently in background terminals
- MongoDB service running locally (status: Running)
- Daniel-ui backend serving on `:3080` with express routes
- Daniel-ui frontend serving on `:3090` with Vite HMR
- Daniel backend serving on `:5000` with Flask routes
- No port conflicts or crashes observed
- Ready for UI-level smoke tests and feature flag implementation

### Next Steps (Priority Order)
1. **Browser smoke test**: Navigate to `http://localhost:3090/`, verify login page loads with Daniel branding.
2. **Hide multi-LLM UI**: Conditionally render Endpoints selector and Marketplace links behind feature flags.
3. **Replace logo/favicon**: Swap assets in `Daniel-ui/src/assets/` and update manifest references.
4. **Test auth flow**: Register/login user and verify chat UI loads without model-switcher crashes.
5. **Integrate Daniel backend**: Update Daniel-ui backend routes to forward chat requests to Daniel backend (`:5000`) for inference.

### Known Non-Blockers
- Meili (search) is unreachable but non-fatal; disabled at startup
- RAG API (file uploads) is unreachable but non-fatal when not used
- Default secrets (CREDS_KEY, JWT_SECRET) should be replaced in production
- Multi-LLM endpoint config is loaded but can be hidden in UI

