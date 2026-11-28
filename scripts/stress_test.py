#!/usr/bin/env python3
"""Тест способов ставить ударение для голоса Edge: каждое слово в нескольких вариантах.
Кладёт mp3 и границы слов (words.json) в папку stress/. Имени слушателя тут нет."""
import asyncio
import json
import subprocess
from pathlib import Path

import edge_tts

ACC = "́"
# слово, номер ударной гласной (с 1)
WORDS = [("Спортинг", 1), ("Порту", 1), ("Валерчик", 2), ("Бенфика", 2), ("Роналду", 2),
         ("Милан", 2), ("Селтик", 1), ("Ювентус", 2), ("кошка", 1), ("окно", 2), ("дорога", 2), ("молоко", 3)]
VOW = "аеёиоуыэюяАЕЁИОУЫЭЮЯ"
VOICE = {"name": "ru-RU-SvetlanaNeural", "rate": "+8%", "pitch": "+30Hz"}


def mark(w, n, how):
    idx = [i for i, c in enumerate(w) if c in VOW][n - 1]
    if how == "plain":
        return w
    if how == "after":
        return w[:idx + 1] + ACC + w[idx + 1:]
    if how == "before":
        return w[:idx] + ACC + w[idx:]
    if how == "upper":
        return w[:idx] + w[idx].upper() + w[idx + 1:]
    raise ValueError(how)


async def synth(text, mp3):
    c = edge_tts.Communicate(text, VOICE["name"], rate=VOICE["rate"], pitch=VOICE["pitch"],
                             boundary="WordBoundary")
    words = []
    with open(mp3, "wb") as f:
        async for ch in c.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append({"text": ch["text"], "offset": ch["offset"], "duration": ch["duration"]})
    return words


def main():
    out = Path("stress")
    out.mkdir(exist_ok=True)
    meta = {}
    for w, n in WORDS:
        for how in ("plain", "after", "before", "upper"):
            text = mark(w, n, how)
            name = f"{w}-{how}"
            for attempt in range(6):
                try:
                    meta[name] = {"text": text, "words": asyncio.run(synth(f"{text}.", out / f"{name}.mp3"))}
                    break
                except Exception as e:  # noqa: BLE001
                    print("retry", name, e)
            print(name, json.dumps(meta.get(name), ensure_ascii=False))
    (out / "words.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
