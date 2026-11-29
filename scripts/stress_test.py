#!/usr/bin/env python3
"""Образец для проверки ударений на слух: каждое слово в нескольких вариантах записи.
Собирает stress/variants.mp3. Имени слушателя тут нет."""
import asyncio
import subprocess
import time
from pathlib import Path

import edge_tts

A = "́"
VOICE = {"name": "ru-RU-SvetlanaNeural", "rate": "+8%", "pitch": "+30Hz"}
PORTO = ["Порту", "Порто", "Поорту", "Пор-ту", "Пoрту"]
MALAGA = ["Малага", "Маалага", "Ма-лага", "Мáлага"]
NAMES_ALL = ["Брага", "Витория Гимарайнш", "Жил Висенте", "Каза Пия", "Риу Аве", "Эшторил", "Фамаликан",
         "Морейренсе", "Санта-Клара", "Арока", "Насьонал", "Торренсе", "Реал Мадрид", "Барселона", "Атлетико",
         "Ливерпуль", "Арсенал", "Манчестер Сити", "Манчестер Юнайтед", "Челси", "Тоттенхэм", "Ньюкасл", "Милан",
         "Бавария", "Ла Лига", "Премьер-лига", "Олимпиакос", "Селтик", "Аякс", "Криштиану Роналду", "Луиш Фигу",
         "Пулишич", "Леверкузен", "Дортмунд", "Марсель", "Лион", "Монако", "Лига Европы"]


async def synth(text, mp3):
    await edge_tts.Communicate(text, VOICE["name"], rate=VOICE["rate"], pitch=VOICE["pitch"]).save(str(mp3))


def say(text, wav):
    mp3 = wav.with_suffix(".mp3")
    for attempt in range(10):
        try:
            asyncio.run(synth(text, mp3))
            break
        except Exception as e:  # noqa: BLE001
            print("retry", text, e)
            time.sleep(3 * (attempt + 1))
    else:
        raise SystemExit(f"Не озвучилось: {text}")
    time.sleep(0.5)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3), "-ar", "24000", "-ac", "1", str(wav)], check=True)


NAMES = []


def main():
    out = Path("stress")
    out.mkdir(exist_ok=True)
    parts = []
    pause = out / "pause.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                    "-t", "0.7", str(pause)], check=True)
    k = 0

    def add(text):
        nonlocal_k[0] += 1
        w = out / f"{nonlocal_k[0]:03d}.wav"
        say(text, w)
        parts.extend([w, pause])
        print(text)

    nonlocal_k = [0]
    add("Первое слово, пять вариантов.")
    for j, v in enumerate(PORTO, 1):
        add(f"Вариант {j}. Сегодня {v} играет дома, а тренер {v} очень доволен.")
    parts.append(pause)
    add("Второе слово, четыре варианта.")
    for j, v in enumerate(MALAGA, 1):
        add(f"Вариант {j}. Вчера {v} победила, болельщики {v} радуются.")
    parts.append(pause)
    if NAMES:
        add("Теперь названия по номерам.")
    for j, v in enumerate(NAMES, 1):
        add(f"Номер {j}: {v}.")
    lst = out / "list.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in parts), encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c:a", "libmp3lame", "-b:a", "96k", str(out / "variants.mp3")], check=True)
    for p in out.glob("*"):
        if p.name != "variants.mp3":
            p.unlink()


if __name__ == "__main__":
    main()
