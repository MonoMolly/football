#!/usr/bin/env python3
"""Образец для проверки ударений на слух: каждое слово в нескольких вариантах записи.
Собирает stress/variants.mp3. Имени слушателя тут нет."""
import asyncio
import subprocess
from pathlib import Path

import edge_tts

A = "́"
VOICE = {"name": "ru-RU-SvetlanaNeural", "rate": "+8%", "pitch": "+30Hz"}
NUM = ["один", "два", "три", "четыре"]
ORD = ["Первое", "Второе", "Третье", "Четвёртое", "Пятое", "Шестое"]
WORDS = [
    ["Спортинг", f"Спо{A}ртинг"],
    ["Порту", f"По{A}рту", f"Порту{A}", "Порто"],
    ["Мячик Валерчик", f"Мячик Вале{A}рчик", f"Мячик Ва{A}лерчик"],
    ["Бенфика", f"Бенфи{A}ка", f"Бе{A}нфика"],
    ["Роналду", f"Рона{A}лду", f"Ро{A}налду"],
    ["Ювентус", f"Юве{A}нтус", f"Ю{A}вентус"],
]


async def synth(text, mp3):
    await edge_tts.Communicate(text, VOICE["name"], rate=VOICE["rate"], pitch=VOICE["pitch"]).save(str(mp3))


def say(text, wav):
    mp3 = wav.with_suffix(".mp3")
    for attempt in range(8):
        try:
            asyncio.run(synth(text, mp3))
            break
        except Exception as e:  # noqa: BLE001
            print("retry", text, e)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3), "-ar", "24000", "-ac", "1", str(wav)], check=True)


def main():
    out = Path("stress")
    out.mkdir(exist_ok=True)
    parts = []
    pause = out / "pause.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                    "-t", "0.7", str(pause)], check=True)
    k = 0
    for i, variants in enumerate(WORDS):
        k += 1
        w = out / f"{k:03d}.wav"
        say(f"{ORD[i]} слово.", w)
        parts += [w, pause]
        for j, v in enumerate(variants):
            k += 1
            w = out / f"{k:03d}.wav"
            say(f"Вариант {NUM[j]}: {v}.", w)
            parts += [w, pause]
            print(i + 1, j + 1, v)
        parts.append(pause)
    lst = out / "list.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in parts), encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c:a", "libmp3lame", "-b:a", "96k", str(out / "variants.mp3")], check=True)
    for p in out.glob("*"):
        if p.name != "variants.mp3":
            p.unlink()


if __name__ == "__main__":
    main()
