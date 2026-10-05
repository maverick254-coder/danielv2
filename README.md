# Daniel AI

Daniel AI is a local AI assistant project with a Python backend, memory/retrieval modules, voice I/O helpers, and a React/Vite frontend in `daniel-ui/`.

This repository contains the source code and setup files. Large local runtime artifacts are intentionally not stored in GitHub.

## What Is In This Repo

- `backend/` - Flask API server and runtime setup.
- `brain/` - provider, reasoning, memory, integration, and file/data layers.
- `core/` - local Daniel entry points and personality/emotion helpers.
- `input_output/` - audio input, audio output, and Whisper server helpers.
- `scripts/launchers/` - Windows and shell launch scripts.
- `daniel-ui/` - React/Vite frontend.
- `.env.example` - template for local secrets and storage/database settings.

## What Is Not In This Repo

These are ignored to keep the GitHub repo small and safe:

- `.env` and other local secrets.
- `.venv/` and `daniel_env.backup/`.
- `models/`, including XTTS model weights.
- `data/` and `memory/`, including local vector stores and runtime memories.
- `node_modules/` and frontend build output.
- `daniel-ui/.git.local-backup/`, the old nested frontend git metadata backup.

Before deleting this local project folder, copy anything from those ignored folders that you cannot recreate, especially `.env`, `models/`, `data/`, and `memory/`.

## Restore From GitHub Later

Clone the project:

```powershell
git clone https://github.com/maverick254-coder/danielv2.git
cd danielv2
```

Create and activate a Python environment:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

For a lighter backend-only install, try:

```powershell
pip install -r requirements.runtime.txt
```

Create your local environment file:

```powershell
Copy-Item .env.example .env
```

Then edit `.env` with your real local database, storage, and credential values.

Install frontend dependencies:

```powershell
cd daniel-ui
npm install
cd ..
```

## Running Daniel

Start the backend API:

```powershell
.\.venv\Scripts\Activate.ps1
python -m backend.runtime_layer.api_server
```

Start the frontend in another terminal:

```powershell
cd daniel-ui
npm run dev
```

Open the local Vite URL shown in the terminal, usually:

```text
http://localhost:5173
```

Some older project notes mention port `3090`; use whatever `npm run dev` prints.

## Optional Local Launcher

The local assistant launcher is:

```powershell
scripts\launchers\run_daniel.bat
```

It expects `.venv` to exist and starts the optional Whisper server before running `python -m core.main`.

## Restoring Models And Runtime Data

The original local project had several gigabytes in `models/`, `.venv/`, and backup environments. Those were not pushed.

If voice output depends on XTTS, restore or redownload the model into:

```text
models/XTTS-v2/
```

If you want the same local memories, restore your backed-up `data/` and `memory/` folders into the project root. If you do not restore them, Daniel can recreate some runtime files, but previous local memory/vector data may be gone.

## Useful Checks

Check the API:

```powershell
python scripts\check_endpoints.py
```

Validate launch assumptions:

```powershell
python scripts\validate_launch.py
```

Check git sync:

```powershell
git status --short --branch
```

## Storage Cleanup Note

After confirming the GitHub repo has the latest commit and you have backed up ignored local-only folders you care about, you can remove the local folder to save space. The largest local folders at the time this repo was first pushed were `models/`, `.venv/`, and `daniel_env.backup/`.
