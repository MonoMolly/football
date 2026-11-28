#!/usr/bin/env python3
"""Тест способов ставить ударение для голоса Edge: тег <phoneme> (IPA) против текста.
Кладёт mp3 в папку stress/. Имени слушателя тут нет."""
import asyncio
import json
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

import edge_tts

VOICE = {"name": "ru-RU-SvetlanaNeural", "rate": "+8%", "pitch": "+30Hz"}
# слово: (правильное IPA, неправильное IPA)
WORDS = {
    "Порту": ("ˈportu", "pɐrˈtu"),
    "Спортинг": ("ˈsportʲɪnk", "spɐrˈtʲink"),
    "Валерчик": ("vɐˈlʲertɕɪk", "vəlʲɪrˈtɕik"),
    "Бенфика": ("bʲɪnˈfʲikə", "bʲɪnfʲɪˈka"),
    "кошка": ("ˈkoʂkə", "kɐʂˈka"),
}


class Raw(edge_tts.Communicate):
    """Как Communicate, но текст уже готовый фрагмент SSML."""

    def __init__(self, ssml_fragment, *a, **kw):
        super().__init__("x", *a, **kw)
        self.texts = [ssml_fragment.encode("utf-8")]


async def synth(fragment, mp3):
    c = Raw(fragment, VOICE["name"], rate=VOICE["rate"], pitch=VOICE["pitch"])
    n = 0
    with open(mp3, "wb") as f:
        async for ch in c.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
                n += len(ch["data"])
    return n


def ph(word, ipa, alphabet="ipa"):
    return f"<phoneme alphabet={quoteattr(alphabet)} ph={quoteattr(ipa)}>{escape(word)}</phoneme>"


def main():
    out = Path("stress")
    out.mkdir(exist_ok=True)
    jobs = {}
    for w, (good, bad) in WORDS.items():
        for k in range(2):  # два прогона plain, чтобы видеть разброс
            jobs[f"{w}-plain{k}"] = escape(w) + "."
        jobs[f"{w}-acc"] = escape(w.replace("о", "о́", 1) if w in ("Порту", "Спортинг", "кошка")
                                  else w.replace("е", "е́", 1) if w == "Валерчик" else w.replace("и", "и́", 1)) + "."
        jobs[f"{w}-good"] = ph(w, good) + "."
        jobs[f"{w}-bad"] = ph(w, bad) + "."
    jobs["sent-plain"] = "Вчера Спортинг играл с Порту, а Мячик Валерчик смотрел."
    jobs["sent-ipa"] = (f"Вчера {ph('Спортинг', WORDS['Спортинг'][0])} играл с {ph('Порту', WORDS['Порту'][0])}, "
                        f"а Мячик {ph('Валерчик', WORDS['Валерчик'][0])} смотрел.")
    res = {}
    for name, frag in jobs.items():
        for attempt in range(6):
            try:
                res[name] = asyncio.run(synth(frag, out / f"{name}.mp3"))
                break
            except Exception as e:  # noqa: BLE001
                res[name] = f"ERR {type(e).__name__}: {e}"
        print(name, res[name])
    (out / "result.json").write_text(json.dumps({"jobs": jobs, "res": res}, ensure_ascii=False, indent=1),
                                     encoding="utf-8")


if __name__ == "__main__":
    main()
