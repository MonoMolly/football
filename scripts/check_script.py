#!/usr/bin/env python3
"""Проверяет сценарий до озвучки: штампы, повторы из прошлых выпусков, имена, цифры, журналы.

Запуск: python3 scripts/check_script.py [ГГГГ-ММ-ДД]   (по умолчанию самый свежий сценарий)
Код выхода 1, если есть ошибки.
"""
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORDS_MIN, WORDS_MAX = 500, 700
LOOKBACK = 5        # со сколькими прошлыми выпусками сравниваем фразы
NGRAM = 5           # столько слов подряд считается повтором
STARS = ("Роналду", "Месси", "Холанд", "Мбаппе", "Ямаль", "Луис Суарес")

CLICHES = [
    "барабанная дробь", "держим кулачки", "держим за н", "если угадал", "не подглядывать", "хомячья загадка",
    "готовь шарф", "так смеялся", "так хохотал", "ха-ха", "чуть не подпрыгн", "интересный факт", "вот это характер",
    "сегодня в выпуске", "а в конце загадка", "начнём с нашего спортинга", "начнём с шутки", "теперь порту",
    "теперь таблица", "теперь саудовская", "там играет роналду", "играет в саудовской аравии, за",
    "лёгких матчей не бывает", "наш спортинг третий", "вот и всё на сегодня", "на сегодня всё",
]
# Постоянные приветствие и прощание повторять можно.
ALLOWED = ["доброе утро с тобой хомячик валерчик", "вчера у тебя была тренировка", "удачи сегодня на тренировке"]


def body(path):
    text = path.read_text(encoding="utf-8")
    return text.split("---", 2)[2] if text.startswith("---") else text


def words(text):
    text = re.sub(r"\[.*?\]|\{.*?\}", " ", text)
    return re.findall(r"[а-яёa-z]+(?:-[а-яёa-z]+)*", text.lower())


def grams(ws):
    return {tuple(ws[i:i + NGRAM]) for i in range(len(ws) - NGRAM + 1)}


def repeated(ws, old):
    """Куски текста, которые дословно были в прошлых выпусках (соседние совпадения склеены)."""
    out, i = [], 0
    while i <= len(ws) - NGRAM:
        if tuple(ws[i:i + NGRAM]) in old:
            j = i + 1
            while tuple(ws[j:j + NGRAM]) in old and len(ws) - j >= NGRAM:
                j += 1
            chunk = " ".join(ws[i:j + NGRAM - 1])
            if not any(chunk in a or a in chunk for a in ALLOWED):
                out.append(chunk)
            i = j + NGRAM - 1
        else:
            i += 1
    return out


def log_rows(name):
    path = ROOT / name
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
        m = re.match(r"(\d{4}-\d\d-\d\d)\s*\|?\s*(.*)", line)
        if m:
            rows.append((date.fromisoformat(m[1]), [c.strip() for c in m[2].split("|")]))
    return rows


def check(day):
    errors, notes = [], []
    path = ROOT / "episodes" / f"{day}.md"
    text = body(path)
    low = re.sub(r"\s+", " ", text.lower())
    ws = words(text)

    if not WORDS_MIN <= len(ws) <= WORDS_MAX:
        errors.append(f"длина {len(ws)} слов, нужно {WORDS_MIN}–{WORDS_MAX}")
    for c in CLICHES:
        if c in low:
            errors.append(f"штамп: «{c}»")
    for word, limit in (("гол-гол-гол", 2), ("вот это да", 1), ("представляешь", 1), ("семеч", 2), ("щёк", 2), ("колес", 1)):
        if low.count(word) > limit:
            errors.append(f"«{word}» {low.count(word)} раза, можно не больше {limit}")

    prev = sorted(p for p in (ROOT / "episodes").glob("????-??-??.md") if p.stem < day)[-LOOKBACK:]
    prev += [ROOT / "examples" / "vypusk.md"]  # образец можно читать, но не переписывать
    old = set().union(*(grams(words(body(p))) for p in prev))
    old_words = {w for p in prev for w in words(body(p))}
    for chunk in repeated(ws, old):
        errors.append(f"уже было в прошлых выпусках: «{chunk}»")

    names = json.loads((ROOT / "names.json").read_text(encoding="utf-8"))
    for good, bad in names.items():
        for b in bad if isinstance(bad, list) else []:
            if re.search(rf"(?<!\w){re.escape(b)}(?!\w)", text):
                errors.append(f"имя: «{b}», а пишем «{good}»")
    if re.search(r"\d", re.sub(r"\[пауза\s*[\d.,]*\]", "", text)):
        errors.append("цифры в тексте: числа пишем словами")
    if "\u0301" in text:
        errors.append("знак ударения в тексте: голос читает его неправильно")
    if re.search(r"[A-Za-z]", text):
        errors.append("латинские буквы в тексте")
    if re.search(r"^\s*(#|[-*] )|\*\*", text, re.M):
        errors.append("разметка в тексте: всё читается вслух")
    calls = text.count("{ИМЯ}")
    if not 2 <= calls <= 5:
        errors.append(f"обращение {{ИМЯ}} {calls} раз, нужно от 2 до 5")

    d = date.fromisoformat(day)
    quiz = log_rows("quiz_used.txt")
    for kind in ("загадка", "игра"):
        today = [r for dd, r in quiz if dd == d and r[0] == kind]
        if not today:
            errors.append(f"в quiz_used.txt нет строки «{kind}» за {day}")
            continue
        answer, method = today[-1][-1], today[-1][1].split("(")[0].strip().lower()
        if kind == "загадка":
            star = any(s in answer for s in STARS)
            span = 60 if star else 30
            for dd, r in quiz:
                if dd < d and d - dd < timedelta(days=span) and r[-1] == answer:
                    errors.append(f"загадка: {answer} уже был {dd}, повтор раньше {span} дней")
        if any(dd == d - timedelta(days=1) and r[0] == kind and r[1].split("(")[0].strip().lower() == method for dd, r in quiz):
            errors.append(f"{kind}: тот же приём, что вчера ({method})")

    jokes = log_rows("jokes_used.txt")
    today = [r for dd, r in jokes if dd == d]
    if not today:
        errors.append(f"в jokes_used.txt нет строки за {day}")
    else:
        if any(dd == d - timedelta(days=1) and r[0] == today[-1][0] for dd, r in jokes):
            errors.append(f"шутка того же вида, что вчера ({today[-1][0]})")
        m = re.search(r"банк\s+(\d+)", " ".join(today[-1]))
        if m and any(dd < d and re.search(rf"банк\s+{m[1]}(?!\d)", " ".join(r)) for dd, r in jokes):
            errors.append(f"шутка {m[1]} из банка уже была")
    if not any(dd == d for dd, _ in log_rows("facts_used.txt")):
        errors.append(f"в facts_used.txt нет строки за {day}")

    if re.search(r"почему[^?]*\?\s*(\[[^\]]*\])?\s*потому что", low):
        notes.append("шутка вида «Почему? Потому что»: не чаще раза в неделю")
    known = [k.lower() for k in json.loads((ROOT / "stress_reference.json").read_text(encoding="utf-8"))]
    new = sorted({w for w in re.findall(r"(?<=[а-яё,] )[А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)*", text)
                  if sum(c in "аеёиоуыэюя" for c in w.lower()) > 1 and not any(w.lower().startswith(k) for k in known)
                  and w.lower() not in old_words})
    if new:
        notes.append("новые имена без ударения в stress_reference.json: " + ", ".join(new))
    for phrase in ("вчера отдыхал", "вчера не играл", "готовится", "готовятся"):
        if phrase in low:
            notes.append(f"пустой блок? «{phrase}»")
    return errors, notes


def main():
    day = sys.argv[1] if len(sys.argv) > 1 else sorted((ROOT / "episodes").glob("????-??-??.md"))[-1].stem
    errors, notes = check(day)
    for e in errors:
        print("ОШИБКА:", e)
    for n in notes:
        print("Внимание:", n)
    print(f"{day}: ошибок {len(errors)}, замечаний {len(notes)}")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
