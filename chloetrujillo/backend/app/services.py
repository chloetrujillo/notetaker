import json
import math
import tempfile
from pathlib import Path
from typing import Any, Dict, List

from google import genai
from pydub import AudioSegment

from .config import Settings
from .prompts import DRAFT_PROMPT, TRANSCRIBE_PROMPT, TURN_NOTES_PROMPT


class AIService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.client = genai.Client(api_key=settings.gemini_api_key) if settings.gemini_api_key else None

    def _extract_json(self, response_text: str) -> Dict[str, Any]:
        text = (response_text or "").strip()
        if text.startswith("```"):
            text = text.strip("`")
            if text.startswith("json"):
                text = text[4:].strip()
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1 or end < start:
            raise ValueError("Model returned no JSON object.")
        return json.loads(text[start : end + 1])

    def _chunk_audio(self, audio_path: Path, chunk_minutes: int = 10) -> List[Path]:
        chunk_ms = chunk_minutes * 60 * 1000
        try:
            audio = AudioSegment.from_file(audio_path)
        except Exception:
            return [audio_path]

        total_ms = len(audio)
        chunks: List[Path] = []
        if total_ms <= chunk_ms:
            return [audio_path]

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_base = Path(tmp_dir)
            chunk_count = math.ceil(total_ms / chunk_ms)
            for idx in range(chunk_count):
                start = idx * chunk_ms
                end = min((idx + 1) * chunk_ms, total_ms)
                clip = audio[start:end]
                chunk_path = tmp_base / f"chunk_{idx}.mp3"
                clip.export(chunk_path, format="mp3")
                persisted = audio_path.parent / f"{audio_path.stem}.chunk{idx}.mp3"
                persisted.write_bytes(chunk_path.read_bytes())
                chunks.append(persisted)
        return chunks

    def _transcribe_chunk(self, chunk_path: Path, offset_sec: float) -> List[Dict[str, Any]]:
        if not self.client:
            raise RuntimeError("Missing GEMINI_API_KEY.")

        upload = self.client.files.upload(file=str(chunk_path))
        response = self.client.models.generate_content(
            model=self.settings.transcribe_model,
            contents=[TRANSCRIBE_PROMPT, upload],
        )
        payload = self._extract_json(response.text)
        turns: List[Dict[str, Any]] = payload.get("turns", [])
        normalized: List[Dict[str, Any]] = []
        for turn in turns:
            normalized.append(
                {
                    "speaker_label": str(turn.get("speaker_label") or "Unknown"),
                    "start_sec": float(turn.get("start_sec") or 0) + offset_sec,
                    "end_sec": float(turn.get("end_sec") or 0) + offset_sec,
                    "verbatim_text": str(turn.get("verbatim_text") or "").strip(),
                }
            )
        return normalized

    def transcribe_recording(self, audio_path: Path) -> List[Dict[str, Any]]:
        chunk_paths = self._chunk_audio(audio_path)
        all_turns: List[Dict[str, Any]] = []
        for idx, chunk_path in enumerate(chunk_paths):
            offset_sec = float(idx * 10 * 60)
            chunk_turns = self._transcribe_chunk(chunk_path, offset_sec=offset_sec)
            all_turns.extend(chunk_turns)
            if chunk_path != audio_path and chunk_path.exists():
                chunk_path.unlink(missing_ok=True)

        all_turns = [t for t in all_turns if t["verbatim_text"]]
        all_turns.sort(key=lambda x: (x["start_sec"], x["end_sec"]))
        for index, turn in enumerate(all_turns):
            turn["turn_index"] = index
        return all_turns

    def summarize_turns(self, turns: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        if not self.client:
            raise RuntimeError("Missing GEMINI_API_KEY.")

        slim_turns = [
            {
                "turn_index": int(turn["turn_index"]),
                "speaker_label": turn.get("speaker_label", "Unknown"),
                "start_sec": float(turn.get("start_sec", 0)),
                "end_sec": float(turn.get("end_sec", 0)),
                "verbatim_text": turn.get("verbatim_text", ""),
            }
            for turn in turns
        ]
        response = self.client.models.generate_content(
            model=self.settings.text_model,
            contents=[
                TURN_NOTES_PROMPT,
                json.dumps({"turns": slim_turns}, ensure_ascii=True),
            ],
        )
        payload = self._extract_json(response.text)
        note_rows = payload.get("turn_notes", [])
        by_index = {int(row.get("turn_index", -1)): row for row in note_rows}

        enriched: List[Dict[str, Any]] = []
        for turn in slim_turns:
            note = by_index.get(turn["turn_index"], {})
            enriched.append(
                {
                    **turn,
                    "turn_summary": str(note.get("turn_summary") or "No summary generated."),
                    "key_concepts": [str(x) for x in (note.get("key_concepts") or [])],
                }
            )
        return enriched

    def generate_draft_blocks(self, thesis: str, turns: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        if not self.client:
            raise RuntimeError("Missing GEMINI_API_KEY.")

        context_rows = []
        for turn in turns:
            context_rows.append(
                {
                    "recording_id": turn["recording_id"],
                    "recording_title": turn.get("recording_title", ""),
                    "turn_index": turn["turn_index"],
                    "start_sec": turn["start_sec"],
                    "end_sec": turn["end_sec"],
                    "turn_summary": turn.get("turn_summary", ""),
                    "key_concepts": turn.get("key_concepts", []),
                }
            )

        response = self.client.models.generate_content(
            model=self.settings.text_model,
            contents=[
                DRAFT_PROMPT,
                json.dumps(
                    {"thesis": thesis, "turns": context_rows},
                    ensure_ascii=True,
                ),
            ],
        )
        payload = self._extract_json(response.text)
        blocks = payload.get("blocks", [])

        normalized = []
        for block in blocks:
            refs = []
            for ref in block.get("source_turn_refs", []):
                if "recording_id" in ref and "turn_index" in ref:
                    refs.append(
                        {
                            "recording_id": int(ref["recording_id"]),
                            "turn_index": int(ref["turn_index"]),
                        }
                    )
            normalized.append(
                {
                    "content": str(block.get("content") or "").strip(),
                    "source_turn_refs": refs,
                }
            )
        return [b for b in normalized if b["content"]]
