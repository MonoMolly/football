#!/usr/bin/env python3
"""Страховка: если к 06:20 по местному времени сценария на сегодня нет, пишет его сам.

С ключом GEMINI_API_KEY просит Gemini написать короткий выпуск по STYLE.md и данным.
Без ключа (или если Gemini не ответил) собирает простой выпуск по шаблону из данных.
"""
import json
import os
import random
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

ROOT = Path(__file__).resolve().parent.parent
TZ = ZoneInfo("Europe/London")
MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")

FACTS = [
    "Самый первый чемпионат мира прошёл в 1930 году в Уругвае, и победили сами хозяева.",
    "Футбольный мяч сшивают из кусочков, и раньше их было 32: 12 пятиугольников и 20 шестиугольников.",
    "Вратарь — единственный игрок, которому можно трогать мяч руками, и то только в своей штрафной.",
    "Матч длится 90 минут: два тайма по 45 минут и перерыв 15 минут.",
    "Жёлтые и красные карточки придумал английский судья Кен Астон, глядя на светофор.",
]


RU = {"Sporting CP": "Спортинг", "Sporting Clube de Portugal": "Спортинг", "Sporting": "Спортинг", "Sport Lisboa e Benfica": "Бенфика", "Futebol Clube do Porto": "Порту", "FC Porto": "Порту", "Benfica": "Бенфика", "SL Benfica": "Бенфика",
      "SC Braga": "Брага", "Braga": "Брага", "Vitoria Guimaraes": "Витория Гимарайнш"}


FAVS = {"Sporting CP", "Sporting Clube de Portugal", "Sporting", "FC Porto", "Porto", "Futebol Clube do Porto"}


def name(x):
    return RU.get(x, x) if x else "?"


def template(data, day):
    lines = [f"Доброе утро, {{ИМЯ}}! С тобой Хомячик Валерчик! Сегодня короткий выпуск, но самое главное я расскажу."]
    res = data.get("results", {}).get("espn") or data.get("results", {}).get("api_football") or []
    fav = [m for m in res if FAVS & {m["home"], m["away"]}]
    other = [m for m in res if m not in fav][:4]
    if not res:
        for m in data.get("results", {}).get("football_data") or []:
            s = m.get("score") or {}
            res.append({"home": m["home"], "away": m["away"],
                        "score": {"home": s.get("home"), "away": s.get("away")},
                        "competition": m.get("competition"), "events": []})
        fav = [m for m in res if FAVS & {m["home"], m["away"]}]
        other = [m for m in res if m not in fav][:4]
    for m in fav + other:
        sc = m.get("score") or {}
        if sc.get("home") is None:
            continue
        t = f"{m.get('competition', '')}: {name(m['home'])} — {name(m['away'])}, {sc['home']}:{sc['away']}."
        goals = [e for e in m.get("events", []) if e.get("type") == "Goal"]
        if goals:
            t += " Голы забили: " + ", ".join(f"{name(e['player'])} на {e['minute']}-й минуте" for e in goals[:5]) + "."
        lines.append(t)
    if len(lines) == 1:
        lines.append("Вчера наши команды не играли, зато скоро будут новые матчи!")
    table = data.get("standings", {}).get("Лига Португалии") or []
    for row in table:
        if row["team"] in FAVS:
            lines.append(f"В таблице Лиги Португалии {name(row['team'])} на {row['pos']}-м месте, очков: {row['points']}.")
    random.seed(day)
    lines.append("А теперь интересный факт! " + random.choice(FACTS))
    lines.append("Хорошего дня, {ИМЯ}! Гол-гол-гол!")
    body = "\n\n".join(lines)
    return f'---\ntitle: "Футбольное утро, {day}"\nsummary: "Короткий выпуск: главные счета и факт дня."\n---\n{body}\n'


def gemini(data, day):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    style = (ROOT / "STYLE.md").read_text(encoding="utf-8")
    prompt = (
        f"{style}\n\nНапиши сценарий выпуска на {day} строго в формате файла из правил выше. "
        "Используй только факты из данных ниже. Новостей не придумывай, раздел новостей пропусти. "
        f"Ответ: только содержимое файла.\n\nДАННЫЕ:\n{json.dumps(data, ensure_ascii=False)[:60000]}"
    )
    try:
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
            headers={"x-goog-api-key": key},
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=120,
        )
        r.raise_for_status()
        text = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        text = text.removeprefix("```markdown").removeprefix("```").removesuffix("```").strip()
        return text + "\n" if text.startswith("---") else None
    except Exception as e:  # noqa: BLE001
        print("Gemini не ответил:", e)
        return None


def main():
    day = sys.argv[1] if len(sys.argv) > 1 else datetime.now(TZ).date().isoformat()
    out = ROOT / "episodes" / f"{day}.md"
    if out.exists():
        print("Сценарий уже есть, страховка не нужна.")
        return
    data_path = ROOT / "data" / f"{day}.json"
    data = json.loads(data_path.read_text(encoding="utf-8")) if data_path.exists() else {}
    text = gemini(data, day) or template(data, day)
    out.write_text(text, encoding="utf-8")
    print("Страховочный сценарий записан:", out)


if __name__ == "__main__":
    main()
