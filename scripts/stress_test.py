#!/usr/bin/env python3
"""Тест способов ставить ударение для голоса Edge.
Синтезирует слова в нескольких вариантах и распознаёт фонемы (IPA) моделью wav2vec2:
по редукции безударных гласных видно, куда голос поставил ударение. Имени слушателя тут нет."""
import asyncio
import json
import subprocess
from pathlib import Path

import edge_tts

ACC = "́"
VOW = "аеёиоуыэюяАЕЁИОУЫЭЮЯ"
LAT = {"о": "ó", "а": "á", "е": "é", "и": "í", "у": "ú", "О": "Ó", "А": "Á", "Е": "É", "И": "Í", "У": "Ú"}
VOICE = {"name": "ru-RU-SvetlanaNeural", "rate": "+8%", "pitch": "+30Hz"}
WORDS = [("Спортинг", 1), ("Порту", 1), ("Валерчик", 2), ("Бенфика", 2), ("Роналду", 2), ("Милан", 2),
         ("Селтик", 1), ("Ювентус", 2), ("Брага", 1), ("Барселона", 3), ("Атлетико", 2), ("Олимпиакос", 5),
         ("Фигу", 1), ("Криштиану", 2), ("Мячик Валерчик", 3), ("Пулишич", 2), ("Манчестер", 1), ("Арсенал", 3), ("Торренсе", 2), ("кошка", 1), ("окно", 2), ("молоко", 3), ("дорога", 2)]
HOWS = ["plain", "prev", "plus", "ipa", "apos"]


def mark(w, n, how):
    idx = [i for i, c in enumerate(w) if c in VOW][n - 1]
    vows = [i for i, c in enumerate(w) if c in VOW]
    if how == "prev":  # знак после предыдущей гласной (голос ставит ударение на гласную после знака)
        return (w[:vows[n - 2] + 1] + ACC + w[vows[n - 2] + 1:]) if n > 1 else ACC + w
    return {"plain": w, "plus": w[:idx] + "+" + w[idx:], "ipa": w[:idx] + "\u02c8" + w[idx:],
            "apos": w[:idx] + "'" + w[idx:]}[how]


async def synth(text, mp3):
    await edge_tts.Communicate(text, VOICE["name"], rate=VOICE["rate"], pitch=VOICE["pitch"]).save(str(mp3))


def main():
    out = Path("stress")
    out.mkdir(exist_ok=True)
    items = []
    for w, n in WORDS:
        for how in HOWS:
            text = mark(w, n, how)
            mp3 = out / f"{w}-{how}.mp3"
            for attempt in range(6):
                try:
                    asyncio.run(synth(f"Сегодня {text}.", mp3))
                    break
                except Exception as e:  # noqa: BLE001
                    print("retry", w, how, e)
            items.append({"word": w, "stress": n, "how": how, "text": text, "file": mp3.name})

    import numpy as np  # noqa: PLC0415
    import torch  # noqa: PLC0415
    from transformers import AutoProcessor, Wav2Vec2ForCTC  # noqa: PLC0415
    mid = "facebook/wav2vec2-xlsr-53-espeak-cv-ft"
    proc = AutoProcessor.from_pretrained(mid)
    model = Wav2Vec2ForCTC.from_pretrained(mid).eval()
    for it in items:
        raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(out / it["file"]), "-f", "s16le",
                              "-ac", "1", "-ar", "16000", "-"], capture_output=True, check=True).stdout
        audio = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
        inp = proc(audio, sampling_rate=16000, return_tensors="pt")
        with torch.no_grad():
            ids = model(inp.input_values).logits.argmax(-1)
        it["ipa"] = proc.batch_decode(ids)[0]
        print(f'{it["word"]:12} {it["how"]:7} {it["text"]:14} {it["ipa"]}')
    (out / "result.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
