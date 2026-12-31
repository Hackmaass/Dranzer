"""Make the stored voice files of the chat helper: data/voice/*.mp3.

    .venv/Scripts/python scripts/store_voice.py [--list]

Run it after a change of data/chat_words.json or of the voice. It makes only the clips that are missing and removes the
ones that no sentence uses any more. ``--list`` only tells what is missing and what it costs. Uses your SARVAM_API_KEY.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import logging
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

from app.config import get_settings  # noqa: E402
from app.services import sarvam_service, voice_store  # noqa: E402
from app.services.ai_client import reset_providers  # noqa: E402

RUPEES_PER_LETTER = 2 / 1000  # Sarvam's price for the voice that we use, December 2026.
_TRIES, _SECONDS, _PAUSE = 5, 20.0, 3.0  # Nobody waits here, so it asks slowly and pays once.


def make(settings, language: str, text: str) -> bool:
    for _ in range(_TRIES):
        sound = sarvam_service.speak(settings, text, language, patience=_SECONDS, seconds=_SECONDS)
        if sound:
            (voice_store.FOLDER / f"{voice_store.name_of(text, language)}.mp3").write_bytes(sound)
            return True
        time.sleep(_PAUSE)
        reset_providers()  # After several failures our server pauses a service. This script tries again.
    print(f"  failed: {language} {text}")
    return False


def main() -> None:
    folder = voice_store.FOLDER
    folder.mkdir(exist_ok=True)
    languages = list(sarvam_service.VOICES)
    in_use = {voice_store.name_of(text, lang) for lang in languages for text in voice_store.fixed(lang)}
    outdated = [path for path in folder.glob("*.mp3") if path.stem not in in_use]
    missing = [
        (lang, text)
        for lang in languages
        for text in voice_store.fixed(lang, voice_store.OFTEN, 2)
        if not (folder / f"{voice_store.name_of(text, lang)}.mp3").is_file()
    ]
    letters = sum(len(text) for _, text in missing)
    print(f"{len(missing)} clips are missing, about Rs {letters * RUPEES_PER_LETTER:.1f}. {len(outdated)} are outdated.")
    if "--list" in sys.argv:
        return
    for path in outdated:
        path.unlink()
    settings = get_settings()
    logging.disable(logging.WARNING)
    with ThreadPoolExecutor(6) as pool:
        made = sum(pool.map(lambda job: make(settings, *job), missing))
    print(f"{made} of {len(missing)} made, {sum(p.stat().st_size for p in folder.glob('*.mp3')) / 1e6:.1f} MB in all.")
    if made < len(missing):
        sys.exit(1)


if __name__ == "__main__":
    main()
