"""Озвучка одного куска текста в WAV (24 кГц, моно).

Движки:
  - "piper": бесплатный офлайн-синтез (github.com/rhasspy/piper), русские голоса irina, denis, dmitri, ruslan.
    Мультяшность получается сдвигом высоты голоса через ffmpeg (pitch), без изменения темпа.
  - "silero": бесплатный офлайн-синтез (github.com/snakers4/silero-models), голоса xenia, baya, kseniya, aidar, eugene.
    Единственный движок, которому ударение можно указать точно.
  - "edge": онлайн-голоса Microsoft Edge через edge-tts (неофициально, может быть недоступно).
"""
import asyncio
import re
import subprocess
import time
import urllib.request
import wave
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
VOICES_DIR = ROOT / ".voices"
HF = "https://huggingface.co/rhasspy/piper-voices/resolve/main/ru/ru_RU"


def ff(*args):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)


def _piper_model(name: str, quality: str = "medium") -> Path:
    VOICES_DIR.mkdir(exist_ok=True)
    model = VOICES_DIR / f"ru_RU-{name}-{quality}.onnx"
    for suffix in ("", ".json"):
        p = Path(str(model) + suffix)
        if not p.exists():
            url = f"{HF}/{name}/{quality}/ru_RU-{name}-{quality}.onnx{suffix}"
            print("  скачиваю голос", url)
            urllib.request.urlretrieve(url, p)
    return model


_loaded = {}


def _piper(text: str, out_wav: Path, voice: dict):
    from piper import PiperVoice  # noqa: PLC0415

    text = text.replace("\u0301", "")  # офлайн-голос знаки ударения не понимает
    model = _piper_model(voice["name"], voice.get("quality", "medium"))
    if model not in _loaded:
        _loaded[model] = PiperVoice.load(str(model))
    pv = _loaded[model]
    raw = out_wav.with_suffix(".raw.wav")
    with wave.open(str(raw), "wb") as wf:
        if hasattr(pv, "synthesize_wav"):
            pv.synthesize_wav(text, wf)
        else:  # старые версии piper-tts
            pv.synthesize(text, wf)
    pitch = float(voice.get("pitch", 1.0))  # 1.0 = как есть, 1.25 = на четверть выше
    speed = float(voice.get("speed", 1.0))  # 1.1 = на 10% быстрее
    sr = pv.config.sample_rate
    filt = f"asetrate={int(sr * pitch)},aresample=24000,atempo={speed / pitch:.4f}"
    ff("-i", str(raw), "-af", filt, "-ac", "1", "-c:a", "pcm_s16le", str(out_wav))
    raw.unlink(missing_ok=True)


def _silero(text: str, out_wav: Path, voice: dict):
    from silero import silero_tts  # noqa: PLC0415

    if re.search(r"[0-9A-Za-z]", text):  # цифры и латиницу модель молча пропускает
        raise ValueError(f"Silero не читает цифры и латиницу: {text[:60]}")

    if "silero" not in _loaded:
        _loaded["silero"], _ = silero_tts(language="ru", speaker=voice.get("model", "v5_ru"))
    # Ударение: у нас знак U+0301 после гласной, у Silero «+» перед ней.
    text = re.sub("(.)\u0301", r"+\1", text)
    # Длинный абзац читаем по частям: у модели есть предел длины.
    chunks, cur = [], ""
    for sentence in re.split(r"(?<=[.!?…])\s+", text):
        if cur and len(cur) + len(sentence) > 500:
            chunks.append(cur)
            cur = ""
        cur = f"{cur} {sentence}".strip()
    chunks.append(cur)
    raw = out_wav.with_suffix(".raw.wav")
    with wave.open(str(raw), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(48000)
        for chunk in chunks:
            # Темп задаём самой модели (x-slow, slow, medium): она произносит слова медленнее,
            # а растягивание готового звука (atempo) даёт слышимые искажения.
            gap = f' <break time="{voice.get("sentence_pause_ms", 0)}ms"/> '
            sentences = [escape(s) for s in re.split(r"(?<=[.!?…])\s+", chunk)]
            inner = (gap if voice.get("sentence_pause_ms") else " ").join(sentences)
            ssml = f'<speak><prosody rate="{voice.get("rate", "medium")}">{inner}</prosody></speak>'
            audio = _loaded["silero"].apply_tts(ssml_text=ssml, speaker=voice["name"], sample_rate=48000,
                                                put_accent=True, put_yo=True)
            wf.writeframes((audio.clamp(-1, 1) * 32767).short().numpy().tobytes())
    pitch, speed = float(voice.get("pitch", 1.0)), float(voice.get("speed", 1.0))
    # speed = pitch значит «не растягивать вовсе».
    tempo = "" if abs(speed - pitch) < 1e-6 else f",atempo={speed / pitch:.4f}"
    ff("-i", str(raw), "-af", f"asetrate={int(48000 * pitch)},aresample=24000{tempo}",
       "-ac", "1", "-c:a", "pcm_s16le", str(out_wav))
    raw.unlink(missing_ok=True)


def _edge(text: str, out_wav: Path, voice: dict):
    import edge_tts  # noqa: PLC0415

    mp3 = out_wav.with_suffix(".mp3")

    async def run():
        await edge_tts.Communicate(text, voice["name"], rate=voice.get("rate", "+0%"),
                                   pitch=voice.get("pitch", "+0Hz")).save(str(mp3))

    asyncio.run(run())
    ff("-i", str(mp3), "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(out_wav))
    mp3.unlink(missing_ok=True)


def speak(text: str, out_wav: Path, voice: dict):
    engine = voice.get("engine", "piper")
    last = None
    tries = 6 if engine == "edge" else 3
    for attempt in range(tries):
        try:
            return {"piper": _piper, "silero": _silero}.get(engine, _edge)(text, out_wav, voice)
        except Exception as e:  # noqa: BLE001
            last = e
            print(f"  повтор озвучки ({type(e).__name__}: {e})")
            time.sleep(2 * (attempt + 1))
    raise last
