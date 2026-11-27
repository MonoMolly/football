#!/usr/bin/env python3
"""Делает образцы голоса ведущего в docs/samples/, чтобы выбрать самый подходящий."""
from pathlib import Path
import subprocess

import os

from tts import speak

TEXT = ("Доброе утро, {ИМЯ}! С тобой Мячик Пиначик! Вчера Спортинг забил два гола, "
        "и я летал прямо в сетку! Гол-гол-гол! А теперь угадай, кто это?").replace("{ИМЯ}", os.environ.get("CHILD_NAME") or "дружище")
VARIANTS = {
    "1-irina-veselaya": {"engine": "piper", "name": "irina", "pitch": 1.2, "speed": 1.08},
    "2-irina-multyashnaya": {"engine": "piper", "name": "irina", "pitch": 1.4, "speed": 1.12},
    "3-dmitri-veselyj": {"engine": "piper", "name": "dmitri", "pitch": 1.3, "speed": 1.08},
    "4-dmitri-multyashnyj": {"engine": "piper", "name": "dmitri", "pitch": 1.55, "speed": 1.12},
    "5-denis-multyashnyj": {"engine": "piper", "name": "denis", "pitch": 1.5, "speed": 1.1},
    "6-ruslan-multyashnyj": {"engine": "piper", "name": "ruslan", "pitch": 1.5, "speed": 1.1},
    "7-edge-svetlana": {"engine": "edge", "name": "ru-RU-SvetlanaNeural", "rate": "+8%", "pitch": "+30Hz"},
}


def main():
    out = Path(__file__).resolve().parent.parent / "docs" / "samples"
    out.mkdir(parents=True, exist_ok=True)
    done = []
    for name, voice in VARIANTS.items():
        try:
            wav = out / f"{name}.wav"
            speak(TEXT, wav, voice)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-c:a", "libmp3lame",
                            "-b:a", "96k", str(out / f"{name}.mp3")], check=True)
            wav.unlink()
            done.append(name)
            print("ok", name)
        except Exception as e:  # noqa: BLE001
            print("FAIL", name, type(e).__name__, e)
    if not done:
        raise SystemExit("Ни один голос не получился")
    links = "".join(f'<p>{n}<br><audio controls src="{n}.mp3"></audio></p>' for n in done)
    (out / "index.html").write_text(f'<meta charset="utf-8"><meta name="viewport" content="width=device-width">'
                                    f"<h2>Образцы голоса</h2>{links}", encoding="utf-8")


if __name__ == "__main__":
    main()
