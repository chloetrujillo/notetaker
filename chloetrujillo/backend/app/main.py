import shutil
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.requests import Request

from .config import get_settings
from .database import Database
from .services import AIService


settings = get_settings()
settings.upload_dir.mkdir(parents=True, exist_ok=True)
db = Database(settings.db_path)
ai = AIService(settings)

app = FastAPI(title="Class Notes Studio")
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))
app.mount("/static", StaticFiles(directory=str(Path(__file__).resolve().parent.parent / "static")), name="static")


def _seconds_to_mmss(seconds: float) -> str:
    val = max(0, int(seconds))
    minutes = val // 60
    rem = val % 60
    return f"{minutes:02d}:{rem:02d}"


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/api/recordings")
def list_recordings():
    return {"recordings": db.list_recordings()}


@app.get("/api/recordings/{recording_id}")
def get_recording_detail(recording_id: int):
    recording = db.get_recording(recording_id)
    if not recording:
        raise HTTPException(status_code=404, detail="Recording not found")
    turns = db.get_recording_turns(recording_id)
    for turn in turns:
        turn["time_label"] = f"{_seconds_to_mmss(turn['start_sec'])}-{_seconds_to_mmss(turn['end_sec'])}"
    return {"recording": recording, "turns": turns}


@app.post("/api/recordings/upload")
async def upload_recording(
    file: UploadFile = File(...),
    title: str = Form(...),
    course: Optional[str] = Form(None),
    user_notes: Optional[str] = Form(None),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename")
    size_mb = 0.0
    content = await file.read()
    size_mb = len(content) / (1024 * 1024)
    if size_mb > settings.max_upload_mb:
        raise HTTPException(status_code=400, detail=f"File too large. Max {settings.max_upload_mb}MB")

    destination = settings.upload_dir / file.filename
    with destination.open("wb") as f:
        f.write(content)

    recording_id = db.create_recording(
        title=title.strip(),
        course=(course or "").strip() or None,
        source_filename=file.filename,
        audio_path=str(destination),
        user_notes=(user_notes or "").strip() or None,
    )

    try:
        turns = ai.transcribe_recording(destination)
        enriched_turns = ai.summarize_turns(turns)
        db.replace_turns(recording_id, enriched_turns)
        db.set_recording_status(recording_id, "ready")
    except Exception as exc:
        db.set_recording_status(recording_id, "failed", str(exc))
        raise HTTPException(status_code=500, detail=str(exc))

    return JSONResponse({"ok": True, "recording_id": recording_id})


@app.post("/api/drafts/generate")
async def generate_draft(
    title: str = Form(...),
    thesis: str = Form(...),
    recording_ids: str = Form(...),
):
    try:
        ids: List[int] = [int(x) for x in recording_ids.split(",") if x.strip()]
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid recording_ids")

    if not ids:
        raise HTTPException(status_code=400, detail="Select at least one recording")

    turns = db.get_turns_for_recordings(ids)
    if not turns:
        raise HTTPException(status_code=400, detail="No transcript turns found for selected recordings")

    try:
        blocks = ai.generate_draft_blocks(thesis=thesis, turns=turns)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    draft_id = db.create_draft(title=title.strip(), thesis=thesis.strip(), recording_ids=ids)
    db.replace_draft_blocks(draft_id, blocks)
    return {"ok": True, "draft_id": draft_id}


@app.get("/api/drafts/{draft_id}")
def get_draft(draft_id: int):
    draft = db.get_draft(draft_id)
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found")
    return {"draft": draft}
