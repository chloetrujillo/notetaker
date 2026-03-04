TRANSCRIBE_PROMPT = """
You are transcribing lecture audio into a structured list of conversation turns.

Return STRICT JSON with this schema:
{
  "turns": [
    {
      "speaker_label": "Instructor | Student_1 | Unknown",
      "start_sec": number,
      "end_sec": number,
      "verbatim_text": "exact spoken content"
    }
  ]
}

Rules:
- Keep verbatim text concise but faithful.
- Use ascending timestamps.
- If speaker is unknown, use "Unknown".
- No markdown.
- No extra fields.
"""


TURN_NOTES_PROMPT = """
You are generating turn-level study notes from transcript turns.

Return STRICT JSON:
{
  "turn_notes": [
    {
      "turn_index": number,
      "turn_summary": "1-2 sentence summary for this turn",
      "key_concepts": ["concept one", "concept two"]
    }
  ]
}

Rules:
- Use only the provided transcript turns.
- Keep key concepts short noun phrases.
- If no concepts exist, return an empty array for that turn.
- No markdown and no extra keys.
"""


DRAFT_PROMPT = """
You are building essay planning blocks from class notes only.

Return STRICT JSON:
{
  "blocks": [
    {
      "content": "claim or supporting paragraph idea",
      "source_turn_refs": [
        {"recording_id": number, "turn_index": number}
      ]
    }
  ]
}

Rules:
- Use only facts present in the supplied turn summaries and key concepts.
- If support is weak, mention uncertainty explicitly.
- Prefer 4-8 blocks in logical argument order.
- No markdown and no extra keys.
"""
