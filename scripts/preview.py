#!/usr/bin/env python3
"""Озвучивает сценарий для прослушивания, ничего не публикуя: preview/ГОЛОС.mp3.

Запуск: python scripts/preview.py ФАЙЛ.md [main|svetlana|xenia|baya|kseniya ...]
"""
import sys
from pathlib import Path

from build_episode import CONFIG, build_audio, duration_sec, parse_script, split_segments

VOICES = {
    "main": CONFIG["voice"],
    "svetlana": CONFIG["fallback_voices"][0],
    "xenia": {"engine": "silero", "name": "xenia", "pitch": 1.15, "speed": 1.05},
    "baya": {"engine": "silero", "name": "baya", "pitch": 1.15, "speed": 1.05},
    "kseniya": {"engine": "silero", "name": "kseniya", "pitch": 1.2, "speed": 1.05},
}
K = {"engine": "silero", "model": "v5_ru", "name": "kseniya"}
VOICES |= {
    "t1": {**K, "pitch": 1.2, "speed": 1.2, "rate": "slow"},
    "t2": {**K, "pitch": 1.2, "speed": 1.2, "rate": "slow", "sentence_pause_ms": 350},
    "t3": {**K, "pitch": 1.2, "speed": 1.2, "rate": "x-slow"},
    "t4": {**K, "pitch": 1.2, "speed": 1.2, "rate": "x-slow", "sentence_pause_ms": 250},
    "t5": {**K, "pitch": 1.12, "speed": 1.12, "rate": "slow", "sentence_pause_ms": 300},
}


def main():
    _, text = parse_script(Path(sys.argv[1]))
    for name in sys.argv[2:] or ["main"]:
        out = Path("preview") / f"{name}.mp3"
        build_audio(split_segments(text), out, VOICES[name])
        print(out, duration_sec(out), "с")


if __name__ == "__main__":
    main()
