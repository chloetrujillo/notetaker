# Class Notes Studio

A simple polished app to upload lecture audio, generate turn-by-turn transcript notes, and build source-grounded essay draft blocks from your own notes.

## Features

- Upload audio recordings (`.mp3`, `.m4a`, `.wav`, `.mp4`) with optional raw notes.
- Process recordings with Gemini into conversation turns.
- Use Gemma specifically for text tasks (turn summaries, key concepts, and draft blocks).
- Save full transcript and turn summaries with key concepts and timestamps.
- Open a "Draft Board" tab and generate writing blocks from your notes only.
- Edit and reorganize generated blocks before turning them into an essay.

## Stack

- FastAPI backend
- SQLite database (local, file-based)
- Vanilla JS + simple polished CSS frontend
- Gemini API (`google-genai`) with split-model setup:
  - Gemini for audio transcription
  - Gemma for text generation

## Setup

1. Create and activate a Python environment:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
```

2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Configure environment variables:

```bash
cp .env.example .env
```

Then set `GEMINI_API_KEY` in `.env`.

Default models:

- `TRANSCRIBE_MODEL=gemini-2.0-flash`
- `TEXT_MODEL=gemma-3-27b-it`

4. Run the app:

```bash
uvicorn app.main:app --reload --port 8000
```

5. Open:

- [http://localhost:8000](http://localhost:8000)

## Notes

- Audio chunking is time-window based (10-minute windows) using `pydub`.
- If ffmpeg is not installed, the app will gracefully fall back to single-chunk processing.
- Draft generation is explicitly constrained to transcript turn notes.

## GitHub Push

From project root:

```bash
git init
git add .
git commit -m "Initial Class Notes Studio MVP"
git branch -M main
git remote add origin <your-repo-url>
git push -u origin main
```
