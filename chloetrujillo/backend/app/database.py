import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


class Database:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def connection(self):
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connection() as conn:
            conn.executescript(
                """
                PRAGMA foreign_keys = ON;

                CREATE TABLE IF NOT EXISTS recordings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    course TEXT,
                    source_filename TEXT NOT NULL,
                    audio_path TEXT NOT NULL,
                    user_notes TEXT,
                    status TEXT NOT NULL DEFAULT 'queued',
                    error_message TEXT,
                    created_at TEXT NOT NULL DEFAULT (datetime('now'))
                );

                CREATE TABLE IF NOT EXISTS transcript_turns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    recording_id INTEGER NOT NULL,
                    turn_index INTEGER NOT NULL,
                    speaker_label TEXT,
                    start_sec REAL NOT NULL,
                    end_sec REAL NOT NULL,
                    verbatim_text TEXT NOT NULL,
                    turn_summary TEXT NOT NULL,
                    key_concepts_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL DEFAULT (datetime('now')),
                    FOREIGN KEY(recording_id) REFERENCES recordings(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS drafts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    thesis TEXT NOT NULL,
                    recording_ids_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL DEFAULT (datetime('now'))
                );

                CREATE TABLE IF NOT EXISTS draft_blocks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    draft_id INTEGER NOT NULL,
                    block_order INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    source_turn_refs_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL DEFAULT (datetime('now')),
                    FOREIGN KEY(draft_id) REFERENCES drafts(id) ON DELETE CASCADE
                );
                """
            )

    def create_recording(
        self,
        title: str,
        course: Optional[str],
        source_filename: str,
        audio_path: str,
        user_notes: Optional[str],
    ) -> int:
        with self.connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO recordings (title, course, source_filename, audio_path, user_notes, status)
                VALUES (?, ?, ?, ?, ?, 'processing')
                """,
                (title, course, source_filename, audio_path, user_notes),
            )
            return int(cur.lastrowid)

    def set_recording_status(self, recording_id: int, status: str, error_message: Optional[str] = None) -> None:
        with self.connection() as conn:
            conn.execute(
                "UPDATE recordings SET status = ?, error_message = ? WHERE id = ?",
                (status, error_message, recording_id),
            )

    def replace_turns(self, recording_id: int, turns: List[Dict[str, Any]]) -> None:
        with self.connection() as conn:
            conn.execute("DELETE FROM transcript_turns WHERE recording_id = ?", (recording_id,))
            conn.executemany(
                """
                INSERT INTO transcript_turns (
                    recording_id,
                    turn_index,
                    speaker_label,
                    start_sec,
                    end_sec,
                    verbatim_text,
                    turn_summary,
                    key_concepts_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        recording_id,
                        int(turn["turn_index"]),
                        str(turn.get("speaker_label") or "Unknown"),
                        float(turn["start_sec"]),
                        float(turn["end_sec"]),
                        str(turn.get("verbatim_text") or ""),
                        str(turn.get("turn_summary") or ""),
                        json.dumps(turn.get("key_concepts") or []),
                    )
                    for turn in turns
                ],
            )

    def list_recordings(self) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                SELECT
                    r.*,
                    COUNT(t.id) AS turn_count
                FROM recordings r
                LEFT JOIN transcript_turns t ON t.recording_id = r.id
                GROUP BY r.id
                ORDER BY r.created_at DESC, r.id DESC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def get_recording(self, recording_id: int) -> Optional[Dict[str, Any]]:
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM recordings WHERE id = ?", (recording_id,)).fetchone()
        return dict(row) if row else None

    def get_recording_turns(self, recording_id: int) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                SELECT *
                FROM transcript_turns
                WHERE recording_id = ?
                ORDER BY turn_index ASC
                """,
                (recording_id,),
            ).fetchall()

        turns = []
        for row in rows:
            item = dict(row)
            item["key_concepts"] = json.loads(item.pop("key_concepts_json"))
            turns.append(item)
        return turns

    def get_turns_for_recordings(self, recording_ids: Iterable[int]) -> List[Dict[str, Any]]:
        id_list = list(recording_ids)
        if not id_list:
            return []
        placeholders = ",".join("?" for _ in id_list)
        with self.connection() as conn:
            rows = conn.execute(
                f"""
                SELECT t.*, r.title AS recording_title
                FROM transcript_turns t
                JOIN recordings r ON r.id = t.recording_id
                WHERE t.recording_id IN ({placeholders})
                ORDER BY t.recording_id ASC, t.turn_index ASC
                """,
                id_list,
            ).fetchall()

        turns = []
        for row in rows:
            item = dict(row)
            item["key_concepts"] = json.loads(item.pop("key_concepts_json"))
            turns.append(item)
        return turns

    def create_draft(self, title: str, thesis: str, recording_ids: Iterable[int]) -> int:
        with self.connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO drafts (title, thesis, recording_ids_json)
                VALUES (?, ?, ?)
                """,
                (title, thesis, json.dumps(list(recording_ids))),
            )
            return int(cur.lastrowid)

    def replace_draft_blocks(self, draft_id: int, blocks: List[Dict[str, Any]]) -> None:
        with self.connection() as conn:
            conn.execute("DELETE FROM draft_blocks WHERE draft_id = ?", (draft_id,))
            conn.executemany(
                """
                INSERT INTO draft_blocks (draft_id, block_order, content, source_turn_refs_json)
                VALUES (?, ?, ?, ?)
                """,
                [
                    (
                        draft_id,
                        index,
                        block.get("content", ""),
                        json.dumps(block.get("source_turn_refs", [])),
                    )
                    for index, block in enumerate(blocks)
                ],
            )

    def get_draft(self, draft_id: int) -> Optional[Dict[str, Any]]:
        with self.connection() as conn:
            draft_row = conn.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
            if not draft_row:
                return None
            block_rows = conn.execute(
                "SELECT * FROM draft_blocks WHERE draft_id = ? ORDER BY block_order ASC",
                (draft_id,),
            ).fetchall()

        draft = dict(draft_row)
        draft["recording_ids"] = json.loads(draft.pop("recording_ids_json"))
        blocks = []
        for row in block_rows:
            block = dict(row)
            block["source_turn_refs"] = json.loads(block.pop("source_turn_refs_json"))
            blocks.append(block)
        draft["blocks"] = blocks
        return draft
