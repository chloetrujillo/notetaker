import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


load_dotenv()


@dataclass
class Settings:
    gemini_api_key: str
    transcribe_model: str
    text_model: str
    upload_dir: Path
    db_path: Path
    max_upload_mb: int


def get_settings() -> Settings:
    upload_dir = Path(os.getenv("UPLOAD_DIR", "uploads")).resolve()
    db_path = Path(os.getenv("DB_PATH", "class_notes.db")).resolve()
    return Settings(
        gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
        transcribe_model=os.getenv("TRANSCRIBE_MODEL", "gemini-2.0-flash"),
        text_model=os.getenv("TEXT_MODEL", "gemma-3-27b-it"),
        upload_dir=upload_dir,
        db_path=db_path,
        max_upload_mb=int(os.getenv("MAX_UPLOAD_MB", "200")),
    )
