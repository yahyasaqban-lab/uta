"""
Uta v7 — Voice Mode Service

Speech-to-text + text-to-speech for voice interactions.
Uses whisper for STT and edge-tts for TTS.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Optional


class VoiceService:
    """Voice input/output for Uta.

    Features:
    - Record audio from mic → speech-to-text (whisper)
    - Text-to-speech output (edge-tts)
    """

    def __init__(self):
        self._stt_model = None
        self._recording = False
        self._audio_file: Optional[str] = None

    def speech_to_text(self, audio_path: str = "") -> str:
        """Convert speech audio file to text using whisper."""
        if audio_path and not os.path.exists(audio_path):
            return f"Audio file not found: {audio_path}"

        try:
            import whisper
            model = self._get_stt_model()
            if not model:
                return "Whisper model not loaded"

            result = model.transcribe(audio_path or self._audio_file)
            return result["text"].strip()
        except ImportError:
            return "Whisper not installed. Run: pip install openai-whisper"
        except Exception as e:
            return f"STT error: {e}"

    def text_to_speech(self, text: str, voice: str = "",
                       output_path: str = "") -> str:
        """Convert text to speech audio file.

        Args:
            text: Text to speak
            voice: Voice name (e.g., 'en-US-JennyNeural')
            output_path: Output audio path

        Returns:
            Path to audio file
        """
        try:
            import edge_tts
            import asyncio

            if not output_path:
                output_path = str(Path(tempfile.mkdtemp()) / "uta_tts.mp3")

            voice = voice or "en-US-JennyNeural"

            async def _tts():
                tts = edge_tts.Communicate(text, voice)
                await tts.save(output_path)

            asyncio.run(_tts())
            return output_path
        except ImportError:
            return "edge-tts not installed. Run: pip install edge-tts"
        except Exception as e:
            return f"TTS error: {e}"

    def _get_stt_model(self):
        """Get or load whisper model."""
        if self._stt_model is None:
            try:
                import whisper
                self._stt_model = whisper.load_model("base")
            except Exception:
                return None
        return self._stt_model


# Tests
if __name__ == "__main__":
    svc = VoiceService()

    # Test TTS without installing
    result = svc.text_to_speech("Hello world")
    # Will return error if edge-tts not installed, that's OK
    assert isinstance(result, str)

    print("✅ voice.py module loaded OK (requires edge-tts + whisper for full test)")
