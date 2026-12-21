#!/usr/bin/env python3
"""Один и тот же отрывок текущим голосом и голосами Silero (ударения заданы явно знаком «+»).
Результат: stress/voices.mp3. Имени слушателя тут нет."""
import asyncio
import re
import subprocess
from pathlib import Path

import edge_tts
from silero import silero_tts

OUT = Path("stress")
TEXT = ("Доброе утро! С тобой Хом+ячик Вал+ерчик! Сп+ортинг победил Бенф+ику, два — один. Первый гол забил Су+арес, "
        "а второй Залаз+ар. П+орту в гостях обыграл Фамалик+ан. А в Испании М+алага проиграла Барсел+оне. "
        "Рон+алду забил за Аль-Н+аср уже четырнадцатый гол. Гол-гол-гол!")
VOICES = [("xenia", 1.15), ("baya", 1.15), ("kseniya", 1.2), ("eugene", 1.35)]


def ff(*a):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *a], check=True)


def main():
    OUT.mkdir(exist_ok=True)
    parts = []

    def edge(text, name):
        for k in range(8):
            try:
                asyncio.run(edge_tts.Communicate(text, "ru-RU-SvetlanaNeural", rate="+8%", pitch="+30Hz").save(str(OUT / f"{name}.mp3")))
                break
            except Exception as e:  # noqa: BLE001
                print("повтор", type(e).__name__)
        ff("-i", str(OUT / f"{name}.mp3"), "-ar", "48000", "-ac", "1", "-af", "loudnorm=I=-16,apad=pad_dur=0.6", "-ar", "48000", str(OUT / f"{name}.wav"))
        parts.append(OUT / f"{name}.wav")

    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    from build_episode import apply_pronunciation
    edge("Голос номер один, как сейчас.", "t0")
    edge(apply_pronunciation(TEXT.replace("+", "")), "v0")
    model, _ = silero_tts(language="ru", speaker="v5_ru")
    print("голоса Silero:", model.speakers)
    for n, (sp, pitch) in enumerate(VOICES, 2):
        edge(f"Голос номер {['два', 'три', 'четыре', 'пять'][n - 2]}.", f"t{n}")
        raw = OUT / f"s{n}.raw.wav"
        audio = model.apply_tts(text=TEXT, speaker=sp, sample_rate=48000, put_accent=True, put_yo=True)
        import soundfile
        soundfile.write(str(raw), audio.numpy(), 48000)
        ff("-i", str(raw), "-af", f"asetrate={int(48000 * pitch)},aresample=48000,atempo={1.05 / pitch:.4f},loudnorm=I=-16,apad=pad_dur=0.6",
           "-ar", "48000", "-ac", "1", str(OUT / f"s{n}.wav"))
        parts.append(OUT / f"s{n}.wav")
    lst = OUT / "list.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in parts), encoding="utf-8")
    ff("-f", "concat", "-safe", "0", "-i", str(lst), "-c:a", "libmp3lame", "-b:a", "96k", str(OUT / "voices.mp3"))


if __name__ == "__main__":
    main()
