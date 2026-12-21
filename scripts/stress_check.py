#!/usr/bin/env python3
"""Автоматическая проверка ударений голоса Edge (Светлана). Ничего не публикует.

1. Светлана читает обычные русские слова с известным ударением, на них обучается определитель.
2. Она же читает имена из выпусков, определитель говорит, на какой слог попало ударение.
3. Для имён с ошибкой пробуются другие записи, лучшие попадают в stress/report.txt.
Также собирает stress/voices.mp3: один и тот же текст текущим голосом и голосами Silero,
которым ударение можно указать явно.

В списках «+» стоит перед ударной гласной.
"""
import asyncio
import json
import re
import subprocess
from pathlib import Path

import edge_tts
import numpy as np
import torch
import torchaudio
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

OUT = Path("stress")
VOICE = dict(voice="ru-RU-SvetlanaNeural", rate="+8%", pitch="+30Hz")
ACC = "\u0301"
VOW = "аеёиоуыэюя"
CARRIERS = ["Вчера {} снова всех удивила.", "Мы говорим про {} каждое утро."]

CALIB = """м+ама п+апа мол+око дор+ога кор+ова соб+ака пог+ода раб+ота голов+а бород+а г+ород дер+евня маш+ина карт+ина
кварт+ира ул+ица ст+арость р+адость вед+ро окн+о дерев+о +озеро зерк+ало кол+есо молот+ок пир+ог сап+ог мор+оз
пом+идор огур+ец капуст+а карт+ошка морк+овка +яблоко апельс+ин лим+он бан+ан виногр+ад арб+уз пет+ух к+урица
лис+а медв+едь з+аяц волч+ок черепах+а обезь+яна кроко+дил жир+аф вербл+юд тигр+ёнок страниц+а тетр+адь кар+андаш
учит+ель шк+ола ур+ок пер+емена к+омната пот+олок ок+ошко лест+ница кр+ыша балк+он подв+ал магаз+ин библиот+ека
музык+а п+есня карус+ель кор+абль самол+ёт парох+од вел+осипед автом+обиль ст+анция вокз+ал билет+ы чемод+ан
кор+обка под+арок пр+аздник зим+а весн+а л+ето +осень вечер+а п+ятница субб+ота воскрес+енье пог+оны
Росс+ия Москв+а Сам+ара Кал+уга В+ологда Арх+ангельск Сар+атов Вор+онеж Кост+рома Р+ига Ит+алия Гер+мания
Фр+анция Инд+ия Кан+ада Мекс+ика +Африка Ам+ерика Авст+рия Укра+ина Нат+аша Мар+ина Т+аня Ир+ина Светл+ана
Алекс+андр Влад+имир Серг+ей Андр+ей Никол+ай Викт+ория Анаст+асия Елизав+ета Кат+ерина Пол+ина Ал+ёна
иг+ра мяч+и ворот+а трен+ер ком+анда побед+а футб+ол хокк+ей спортсм+ен чемпи+он медал+ь стади+он"""
# Слова, где «+» выше поставлен нарочно просто по слогам, а не по ударению, сюда не попадают.
DROP = {"дерево", "капуста", "черепаха", "страница", "музыка", "победа", "костерома", "билеты", "вечера", "погоны",
        "медаль", "волчок", "карандаш", "кострома", "помидор", "учитель", "перемена", "зеркало", "колесо", "лестница", "игра"}

NAMES = """Сп+ортинг П+орту Бенф+ика Рон+алду Валер+чик Мар+итиму Жил_Вис+енте Ф+онсека П+аулу Эштр+ела Эшт+орил
Тоттенх+эм Павл+идис С+аму Л+ейрия Алвал+аде Бр+ага Жу+ан С+илва Залаз+ар Гиль+ерме Аль-Ф+айха С+андерленд
Х+оланд Аль-Шаб+аб Раф+инья Санта-Кл+ара Ч+елси +Энфилд Фамалик+ан Мбапп+е Джуд Драг+ау Н+уну Каза_П+ия
Б+орха В+изеу Аль-Кад+исия Бильб+ао Депорт+иво Б+еллингем К+ошта Алв+ерка Морейр+енсе Сант+уш В+ейга Лам+ин
Ям+аль Бр+ентфорд Хет+афе Торр+енсе Эду+арду Куар+ежма П+епе Барсел+уш Б+етис К+удус Иоанн+идис См+оллинг
Эгн+атия Аль-Хол+уд Бр+уну Ферн+андеш +Ипсвич Ф+еликс Аль-+Ахли Г+юлер Винис+иус +Эдегор Ди+огу М+алага
Сев+илья Рик+арду +Орта Пал+инья Ф+улхэм Нунь+ес Сосьед+ад Фари+оли К+овентри Насьон+ал Канс+елу Иа+гу
Эспань+ол Лу+иш Ф+игу Родр+иго Ка+ике Ара+ухо Прести+ани У+откинс Ир+анкунда Д+умбия Х+аверц Франс+ишку
Тринк+ан Бр+айтон Ос+асуна К+ароль Карл+ос Б+орнмут Мар+акана Г+акпо Т+имбер Конс+ейсау Гонс+алу Ин+асиу
Ар+ока Ю+вентус Месс+и С+алах Дьёк+ереш Кас+ильяс Пул+ишич Ливерп+уль Арсен+ал Барсел+она Атл+етико Реал
Аль-Н+аср Аль-Хил+яль Лу+ис Су+арес Кришти+ану М+анчестер Юн+айтед Крист+ал Тонд+ела Хомяч+ик"""
# Исправления к списку выше: правильные ударения в русской спортивной речи.
FIX = {"Тоттенхэм": "Т+оттенхэм", "Хомячик": "Хом+ячик", "Валерчик": "Вал+ерчик", "Эштрела": "Эштр+ела",
       "Кароль": None, "Карлос": "К+арлос", "Кристал": "Кр+истал", "Маритиму": "Мар+итиму", "Суарес": "Су+арес",
       "Ювентус": "Юв+ентус", "Месси": "М+есси", "Осасуна": "Осас+уна", "Инасиу": "Ин+асиу", "Аль-Файха": "Аль-Ф+айха",
       "Эшторил": "Эштор+ил", "Арока": "Ар+ока", "Ламин": "Лам+ин", "Визеу": "Виз+еу"}

LAT = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
               ["a", "b", "v", "g", "d", "e", "o", "zh", "z", "i", "i", "k", "l", "m", "n", "o", "p", "r", "s", "t", "u",
                "f", "h", "ts", "ch", "sh", "sh", "", "i", "", "e", "u", "a"]))
bundle = torchaudio.pipelines.MMS_FA
model, dic, aligner = bundle.get_model(with_star=False), bundle.get_dict(star=None), bundle.get_aligner()


def parse(token):
    """'Бенф+ика' -> ('Бенфика', номер ударной гласной)."""
    token = token.replace("_", " ")
    i = token.find("+")
    word = token.replace("+", "")
    if i < 0:
        return word, None
    return word, sum(c in VOW for c in word[:i].lower())


async def edge(text, path, sem):
    async with sem:
        for k in range(8):
            try:
                await edge_tts.Communicate(text, **VOICE).save(str(path))
                return True
            except Exception:  # noqa: BLE001
                await asyncio.sleep(2 + 2 * k)
    return False


def synth_all(items):
    """items: [(ключ, слово для голоса)] -> {(ключ, номер фразы): файл}"""
    res = {}

    async def run():
        sem = asyncio.Semaphore(6)
        jobs = []
        for n, (key, spoken) in enumerate(items):
            for c, carrier in enumerate(CARRIERS):
                p = OUT / "w" / f"{abs(hash((key, spoken))) % 10**12}_{c}.mp3"
                res[(key, spoken, c)] = p
                jobs.append(edge(carrier.format(spoken), p, sem))
        ok = await asyncio.gather(*jobs)
        print("озвучено", sum(ok), "из", len(ok), flush=True)

    asyncio.run(run())
    return res


def features(path, word, c):
    """Признаки каждой гласной слова (по написанию word) во фразе номер c."""
    pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-f", "f32le", "-ar", "16000", "-ac", "1", "-"],
                         capture_output=True, check=True).stdout
    wav = torch.from_numpy(np.frombuffer(pcm, np.float32).copy())[None]
    before, after = CARRIERS[c].format("|").lower().split("|")
    seq, marks = [], []
    for part, inside in ((before, False), (word.lower(), True), (after, False)):
        for ch in part:
            for k, l in enumerate(LAT.get(ch, "")):
                marks.append(ch if inside and ch in VOW and k == 0 else None)
                seq.append(dic[l])
    with torch.inference_mode():
        em, _ = model(wav)
        spans = aligner(em[0], [seq])[0]
    hop = wav.shape[1] / em.shape[1]
    x = wav[0].numpy()
    prob = em[0].softmax(-1).numpy()
    f0 = torchaudio.functional.detect_pitch_frequency(wav, 16000, freq_low=120, freq_high=500)[0].numpy()
    rows = []
    for i, ch in enumerate(marks):
        if ch is None:
            continue
        s = spans[i].start
        e = spans[i + 1].start if i + 1 < len(spans) else s + 4
        a, b = int(s * hop), int(min(e, s + 8) * hop) + 160
        seg = x[a:b]
        db = 20 * np.log10(np.sqrt((seg ** 2).mean()) + 1e-5)
        spec = np.abs(np.fft.rfft(seg * np.hanning(len(seg)), 2048)) ** 2 + 1e-9
        fr = np.fft.rfftfreq(2048, 1 / 16000)
        band = [10 * np.log10(spec[(fr >= lo) & (fr < hi)].sum()) for lo, hi in ((150, 450), (450, 800), (800, 1400), (1400, 2600), (2600, 4500))]
        k = slice(int(a / len(x) * len(f0)), max(int(b / len(x) * len(f0)), int(a / len(x) * len(f0)) + 1))
        p = prob[max(s - 1, 0):spans[i].end + 1]
        rows.append([min(e - s, 15), spans[i].end - s, db, float(np.median(f0[k])) / 50] + [v - band[0] for v in band[1:]]
                    + [float(p[:, dic[l]].max()) for l in "aeiou"])
    r = np.array(rows)
    rel = r - r.mean(0)
    ident = np.array([[ch in s for s in ("ая", "её", "эе", "иы", "о", "ую")] for ch in marks if ch], float)
    n = len(r)
    pos = np.array([[j == n - 1, j == 0, j / max(n - 1, 1)] for j in range(n)], float)
    # Взаимодействие длительности и громкости с самой гласной: «а» всегда длиннее «и».
    return np.hstack([rel, r[:, :3], ident, pos, ident * rel[:, :1], ident * rel[:, 2:3]])


def main():
    (OUT / "w").mkdir(parents=True, exist_ok=True)
    log = []

    def say(*a):
        line = " ".join(map(str, a))
        print(line, flush=True)
        log.append(line)

    calib = [parse(t) for t in CALIB.split()]
    calib = [(w, s) for w, s in calib if w.lower() not in DROP and sum(c in VOW for c in w.lower()) > 1]
    names = {}
    for t in NAMES.split():
        w, s = parse(t)
        t2 = FIX.get(w, t)
        if t2:
            w, s = parse(t2)
            if s is not None and sum(c in VOW for c in w.lower()) > 1:
                names[w] = s
    files = synth_all([(w, w) for w, _ in calib] + [(w, w) for w in names])

    X, y, g, words = [], [], [], []
    for gi, (w, s) in enumerate(calib):
        for c in range(len(CARRIERS)):
            try:
                f = features(files[(w, w, c)], w, c)
            except Exception as e:  # noqa: BLE001
                print("пропуск", w, e)
                continue
            words.append((w, s, len(y), len(y) + len(f), gi))
            X += list(f)
            y += [j == s for j in range(len(f))]
            g += [gi] * len(f)
    X, y, g = np.array(X), np.array(y), np.array(g)
    mk = lambda: make_pipeline(StandardScaler(), LogisticRegression(C=0.3, max_iter=2000))  # noqa: E731
    logit = np.zeros(len(y))
    for tr, te in GroupKFold(8).split(X, y, g):
        logit[te] = mk().fit(X[tr], y[tr]).decision_function(X[te])
    by = {}
    for w, s, a, b, _ in words:
        by.setdefault((w, s), []).append(logit[a:b])
    bad = [f"{w}(ждём {s}, вышло {int(np.mean(v, 0).argmax())})" for (w, s), v in by.items() if np.mean(v, 0).argmax() != s]
    say(f"ТОЧНОСТЬ на словах, которых определитель не видел: {1 - len(bad) / len(by):.2f} из {len(by)}; ошибки: {', '.join(bad)}")
    clf = mk().fit(X, y)

    def judge(word, spoken, spelled=None):
        v = np.mean([clf.decision_function(features(files[(word, spoken, c)], spelled or word, c)) for c in range(len(CARRIERS))], 0)
        p = np.exp(v - v.max())
        return int(v.argmax()), p / p.sum()

    wrong = []
    for w, s in names.items():
        try:
            got, p = judge(w, w)
        except Exception as e:  # noqa: BLE001
            say("пропуск", w, e)
            continue
        say("ок  " if got == s else "ОШ  ", w, "надо", s, "вышло", got, np.round(p, 2))
        if p[s] < 0.6:
            wrong.append((w, s))

    def variants(w, s):
        idx = [i for i, c in enumerate(w) if c.lower() in VOW]
        i = idx[s]
        out = {"знак": w[:i + 1] + ACC + w[i + 1:], "удвоение": w[:i + 1] + w[i].lower() + w[i + 1:]}
        if s > 0:
            out["знак раньше"] = w[:idx[s - 1] + 1] + ACC + w[idx[s - 1] + 1:]
        if i + 1 < len(w) and w[i + 1] not in " -":
            out["дефис после"] = w[:i + 1] + "-" + w[i + 1:]
        if i + 2 < len(w) and w[i + 1].lower() not in VOW + " -" and w[i + 2] not in " -":
            out["дефис после закрытого"] = w[:i + 2] + "-" + w[i + 2:]
        if i > 1 and w[i - 2] not in " -":
            out["дефис перед"] = w[:i - 1] + "-" + w[i - 1:]
        return out

    var = [(w, s, n, v) for w, s in wrong for n, v in variants(w, s).items()]
    files.update(synth_all([(w, v) for w, _, _, v in var]))
    best = {}
    for w, s, n, v in var:
        try:
            dup = n == "удвоение"
            i = [k for k, c in enumerate(w) if c.lower() in VOW][s]
            f = [features(files[(w, v, c)], w, c) for c in range(len(CARRIERS))]
            z = np.mean([clf.decision_function(x) for x in f], 0)
            p = np.exp(z - z.max())
            p /= p.sum()
        except Exception as e:  # noqa: BLE001
            print("пропуск", v, e)
            continue
        say("   ", w, n, v.replace(ACC, "´"), "надо", s, np.round(p, 2))
        best.setdefault(w, []).append((round(float(p[s]), 2), v, n))
    say("ИТОГ", json.dumps({w: sorted(v, reverse=True)[:3] for w, v in best.items()}, ensure_ascii=False))
    (OUT / "report.txt").write_text("\n".join(log), encoding="utf-8")


if __name__ == "__main__":
    main()
