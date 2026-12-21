# Футбольное утро

Ежедневный пятиминутный детский подкаст о футболе на русском. Готов к 07:00 по местному времени в Apple Podcasts.

## Как это работает

| Время (местное время, зима) | Что происходит | Где |
| --- | --- | --- |
| 02:15 и 03:40 (с опозданием GitHub) | Сбор счетов, голов, таблиц, расписания → `data/ДАТА.json` | GitHub Actions, `fetch-data.yml` |
| 05:07 | Claude читает данные, ищет новости, пишет сценарий → `episodes/ДАТА.md` | Ежедневная задача Claude, `ROUTINE.md` |
| сразу после | Озвучка edge-tts + заставка → `docs/episodes/ДАТА.mp3`, обновление `docs/feed.xml` | GitHub Actions, `build-episode.yml` |
| с 05:45 | Страховка: если сценария нет, Gemini или шаблон пишет короткий выпуск | GitHub Actions, `fallback.yml` |

Летом всё, что идёт по расписанию GitHub (сбор данных), происходит на час позже по местному времени, но всё равно до 05:07.

## Файлы

- `STYLE.md` — характер ведущего Хомячика Валерчика, структура выпуска, правила точности. Меняйте здесь, чтобы поменять подкаст.
- `ROUTINE.md` — задание для Claude на каждый день.
- `config.json` — название, голос (`voice`), сколько дней хранить выпуски.
- `facts_used.txt` — уже рассказанные интересные факты, чтобы не повторяться.
- `quiz_used.txt` — прошлые загадки про футболиста и игры (приём или формат и ответ), чтобы не повторять игроков и вопросы.
- `jokes_used.txt` — прошлые шутки дня в начале выпуска, чтобы не повторяться.
- `jokes_bank.txt` — запас проверенных шуток.
- `names.json` — единое написание имён игроков и команд.
- `scripts/check_script.py` — проверка сценария перед озвучкой: штампы, повторы, имена.

## Разовая настройка

1. **Секреты.** В репозитории: Settings → Secrets and variables → Actions → New repository secret:
   - `FOOTBALL_DATA_KEY` — ключ с football-data.org;
   - `API_FOOTBALL_KEY` — необязательно, ключ с api-football.com;
   - `GEMINI_API_KEY` — по желанию, для умной страховки (aistudio.google.com).
2. **Страница подкаста.** Settings → Pages → Source: «Deploy from a branch», ветка `main`, папка `/docs` → Save.
3. **Разрешить запись.** Settings → Actions → General → Workflow permissions → «Read and write permissions».
4. **Подписка на iPhone.** Apple Podcasts → Медиатека → «…» → «Подписаться на шоу по URL» (Add a Show by URL) → вставить `https://<логин>.github.io/football/feed.xml`. В настройках шоу включить автоматическую загрузку.

## Ручной запуск

Вкладка Actions → нужный процесс → Run workflow. «Образцы голоса» делает 4 варианта голоса по адресу `https://<логин>.github.io/football/samples/`.
