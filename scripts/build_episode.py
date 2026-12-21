#!/usr/bin/env python3
"""Озвучивает сценарий episodes/YYYY-MM-DD.md и обновляет ленту подкаста в docs/.

Шаги: текст -> куски по абзацам и паузам -> голос (scripts/tts.py) -> склейка с заставкой (ffmpeg)
-> docs/episodes/YYYY-MM-DD.mp3 -> docs/feed.xml. Хранит последние KEEP_DAYS выпусков.

Запуск: python scripts/build_episode.py [YYYY-MM-DD]   (по умолчанию самый свежий сценарий)
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, time
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from tts import speak

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
TZ = ZoneInfo("Europe/London")
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
KEEP_DAYS = CONFIG.get("keep_days", 30)

PAUSE_RE = re.compile(r"\[пауза\s*(\d+(?:[.,]\d+)?)?\]", re.IGNORECASE)


STRESS = "\u0301"
ENDINGS = ["а", "я", "у", "ю", "е", "и", "ы", "ом", "ем", "ой", "ей", "ам", "ям", "ами", "ями", "ах", "ях", "ов", "ев", "ою", "ью", "ь"]


def replace_stems(text: str, rules: dict) -> str:
    """Меняет основы слов на запись для голоса.

    Основа совпадает только как целое слово или со стандартным падежным окончанием:
    «Бенфик» -> «Бенфика», «Бенфике», но «Порту» не трогает «Португалии».
    """
    endings = "|".join(sorted(ENDINGS, key=len, reverse=True))
    for plain in sorted(rules, key=len, reverse=True):
        pattern = rf"(?<![\w\u0301-]){re.escape(plain)}(?=(?:{endings})?(?![\w\u0301]))"
        text = re.sub(pattern, rules[plain], text)
    return text


def for_voice(text: str, engine: str) -> str:
    """Запись для конкретного движка: уловки для Edge другим голосам только мешают."""
    if engine == "edge":
        return apply_pronunciation(text)
    text = text.replace(STRESS, "")
    if engine == "silero":  # понимает настоящие ударения из справочника
        return replace_stems(text, json.loads((ROOT / "stress_reference.json").read_text(encoding="utf-8")))
    return text


def apply_pronunciation(text: str) -> str:
    """Готовит текст для голоса Edge (Светлана).

    Проверено на слух 2026-11-28: знак ударения U+0301 голосу мешает (Спо́ртинг звучит как
    «СпортИнг»), а без знаков частые имена звучат правильно. Поэтому все знаки убираем,
    а для слов, которые без знака звучат неправильно, берём проверенную на слух запись
    из pronunciation.json. Ключ — основа слова («Валерчик»), значение — запись для голоса.
    Правильные ударения для справки лежат в stress_reference.json.
    """
    text = text.replace(STRESS, "")
    path = ROOT / "pronunciation.json"
    if not path.exists():
        return text
    return replace_stems(text, json.loads(path.read_text(encoding="utf-8")))


def parse_script(path: Path):
    text = path.read_text(encoding="utf-8")
    meta = {}
    if text.startswith("---"):
        _, head, text = text.split("---", 2)
        for line in head.strip().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip().strip('"')
    # Убираем markdown-разметку, которую не нужно читать вслух.
    text = re.sub(r"^#+\s*", "", text, flags=re.M)
    text = re.sub(r"[*_`]", "", text)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    # Обращение к слушателю хранится в секрете CHILD_NAME, в публичных текстах только {ИМЯ}.
    text = text.replace("{ИМЯ}", os.environ.get("CHILD_NAME") or "дружище")
    return meta, text.strip()


def split_segments(text: str):
    """Список ('say', текст) и ('pause', секунды)."""
    segments = []
    for para in re.split(r"\n\s*\n", text):
        pos = 0
        for m in PAUSE_RE.finditer(para):
            chunk = para[pos:m.start()].strip()
            if re.search(r"\w", chunk):
                segments.append(("say", chunk))
            sec = float((m.group(1) or "2").replace(",", "."))
            segments.append(("pause", sec))
            pos = m.end()
        tail = para[pos:].strip()
        if re.search(r"\w", tail):
            segments.append(("say", tail))
            segments.append(("pause", CONFIG.get("paragraph_pause", 0.6)))
    return segments


def ff(*args):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)


def silence(sec: float, out: Path):
    ff("-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", f"{sec}", "-c:a", "pcm_s16le", str(out))


def to_wav(src: Path, out: Path):
    ff("-i", str(src), "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(out))


def build_audio(segments, out_mp3: Path, voice: dict):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        parts = []
        jingle = ROOT / "assets" / "jingle.wav"
        if jingle.exists():
            parts.append(jingle)
        for i, (kind, val) in enumerate(segments):
            if kind == "pause":
                p = tmp / f"{i:03d}_pause.wav"
                silence(val, p)
            else:
                p = tmp / f"{i:03d}.wav"
                speak(for_voice(val, voice.get("engine", "piper")), p, voice)
            parts.append(p)
        if jingle.exists():
            parts.append(jingle)
        lst = tmp / "list.txt"
        lst.write_text("".join(f"file '{p}'\n" for p in parts), encoding="utf-8")
        out_mp3.parent.mkdir(parents=True, exist_ok=True)
        ff("-f", "concat", "-safe", "0", "-i", str(lst),
           "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "44100", "-ac", "1",
           "-c:a", "libmp3lame", "-b:a", "96k", str(out_mp3))


def duration_sec(mp3: Path) -> int:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", str(mp3)], capture_output=True, text=True, check=True)
    return int(float(r.stdout.strip()))


def base_url() -> str:
    if CONFIG.get("base_url"):
        return CONFIG["base_url"].rstrip("/") + "/"
    repo = os.environ.get("GITHUB_REPOSITORY", "owner/football")
    owner, name = repo.split("/")
    return f"https://{owner.lower()}.github.io/{name}/"


def write_feed(episodes):
    url = base_url()
    show = CONFIG["show"]
    items = []
    for ep in sorted(episodes, key=lambda e: e["date"], reverse=True):
        pub = datetime.combine(datetime.fromisoformat(ep["date"]).date(), time(6, 0), TZ)
        # Версия в адресе и guid меняется при каждой пересборке, чтобы Apple Podcasts
        # увидел обновлённый выпуск, а не держал старую копию.
        mp3_url = f"{url}episodes/{ep['date']}.mp3?v={ep['bytes']}"
        items.append(f"""    <item>
      <title>{escape(ep['title'])}</title>
      <description>{escape(ep.get('summary', ''))}</description>
      <itunes:summary>{escape(ep.get('summary', ''))}</itunes:summary>
      <enclosure url="{mp3_url}" length="{ep['bytes']}" type="audio/mpeg"/>
      <guid isPermaLink="false">{escape(show['slug'])}-{ep['date']}-{ep['bytes']}</guid>
      <pubDate>{format_datetime(pub)}</pubDate>
      <itunes:duration>{ep['duration']}</itunes:duration>
      <itunes:explicit>false</itunes:explicit>
      <itunes:episodeType>full</itunes:episodeType>
    </item>""")
    feed = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{escape(show['title'])}</title>
    <link>{url}</link>
    <atom:link href="{url}feed.xml" rel="self" type="application/rss+xml"/>
    <language>ru</language>
    <description>{escape(show['description'])}</description>
    <itunes:author>{escape(show['author'])}</itunes:author>
    <itunes:summary>{escape(show['description'])}</itunes:summary>
    <itunes:image href="{url}cover-2.jpg"/>
    <itunes:category text="Kids &amp; Family"/>
    <itunes:explicit>false</itunes:explicit>
    <itunes:block>Yes</itunes:block>
    <itunes:type>episodic</itunes:type>
{chr(10).join(items)}
  </channel>
</rss>
"""
    (DOCS / "feed.xml").write_text(feed, encoding="utf-8")


def main():
    scripts = sorted((ROOT / "episodes").glob("????-??-??.md"))
    if len(sys.argv) > 1:
        path = ROOT / "episodes" / f"{sys.argv[1]}.md"
    elif scripts:
        path = scripts[-1]
    else:
        sys.exit("Нет сценариев в episodes/")
    day = path.stem
    meta, text = parse_script(path)
    segments = split_segments(text)
    out = DOCS / "episodes" / f"{day}.mp3"
    print(f"Озвучиваю {path.name}: {sum(1 for k, _ in segments if k == 'say')} кусков")
    # Если голос не сработал, весь выпуск переозвучиваем следующим, чтобы он точно вышел к утру.
    voices = [CONFIG["voice"], *CONFIG["fallback_voices"]]
    for n, voice in enumerate(voices):
        try:
            build_audio(segments, out, voice)
            print(f"Голос: {voice['engine']} {voice['name']}")
            break
        except Exception as e:  # noqa: BLE001
            if n == len(voices) - 1:
                raise
            print(f"Голос {voice['engine']} не сработал ({type(e).__name__}: {e}), беру следующий")

    index_path = DOCS / "episodes.json"
    episodes = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else []
    episodes = [e for e in episodes if e["date"] != day]
    episodes.append({
        "date": day,
        "title": meta.get("title") or f"Футбольное утро, {day}",
        "summary": meta.get("summary", ""),
        "bytes": out.stat().st_size,
        "duration": duration_sec(out),
    })
    episodes.sort(key=lambda e: e["date"])
    for old in episodes[:-KEEP_DAYS]:
        (DOCS / "episodes" / f"{old['date']}.mp3").unlink(missing_ok=True)
    episodes = episodes[-KEEP_DAYS:]
    index_path.write_text(json.dumps(episodes, ensure_ascii=False, indent=2), encoding="utf-8")
    write_feed(episodes)
    print(f"Готово: {out} ({episodes[-1]['duration']} с), лента: {base_url()}feed.xml")


if __name__ == "__main__":
    main()
