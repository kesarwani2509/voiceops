"""Speech-to-text with Gemini (handles Hindi-English code-switching well).

The browser records audio and converts it to 16 kHz mono WAV before upload, because WAV
is accepted by every Gemini model. Text-to-speech happens in the browser.
"""

from google.genai import types

from app.agent import get_client
from app.config import settings

TRANSCRIBE_PROMPT = """Transcribe this field technician's voice note exactly.
It may mix Hindi and English. Write Hindi words in Latin script (Hinglish).
Keep site IDs, asset numbers and serial numbers exactly as spoken, e.g. "site 402", "SN-8821".
Return only the transcript, nothing else. If there is no speech, return an empty string."""

MAX_AUDIO_BYTES = 5 * 1024 * 1024  # about 2.5 minutes of 16 kHz WAV


def transcribe(audio: bytes, mime_type: str = "audio/wav") -> str:
    if len(audio) > MAX_AUDIO_BYTES:
        raise ValueError("Audio is too long. Please keep updates under 2 minutes.")
    response = get_client().models.generate_content(
        model=settings.gemini_model,
        contents=[types.Part.from_bytes(data=audio, mime_type=mime_type), TRANSCRIBE_PROMPT],
    )
    return (response.text or "").strip()
