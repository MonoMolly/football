#!/usr/bin/env python3
"""Собирает футбольные данные за вчера/сегодня/ближайшие дни в data/YYYY-MM-DD.json.

Источники:
  - football-data.org (ключ FOOTBALL_DATA_KEY): Лига Португалии, ЛЧ, ЧМ, Евро, таблица.
  - ESPN (без ключа, неофициально): Лига Европы, ЛЧ, Португалия, сборные, Саудовская
    Про-лига (матчи и таблица), авторы голов.
  - API-Football (ключ API_FOOTBALL_KEY, необязательно): запасной источник.

Любой источник может упасть: скрипт сохраняет всё, что получилось, и список ошибок.
Запуск: python scripts/fetch_data.py [YYYY-MM-DD]   (дата выпуска, по умолчанию сегодня по местному времени)
"""
import json
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

ROOT = Path(__file__).resolve().parent.parent
TZ = ZoneInfo("Europe/London")

# Команды, которые всегда идут первыми.
FAVORITES = {
    "football_data": {"Sporting CP": 498, "FC Porto": 503},
    "api_football": {"Sporting CP": 228, "FC Porto": 212},
}

# football-data.org: коды турниров бесплатного плана, которые нам интересны.
FD_COMPETITIONS = ["PPL", "CL", "WC", "EC"]

# API-Football: id лиг. Порядок = приоритет в выпуске.
AF_LEAGUES = {
    94: "Лига Португалии",
    2: "Лига чемпионов",
    3: "Лига Европы",
    848: "Лига конференций",
    1: "Чемпионат мира",
    4: "Чемпионат Европы",
    5: "Лига наций",
    32: "Отбор ЧМ (Европа)",
    96: "Кубок Португалии",
    97: "Кубок лиги Португалии",
}

TIMEOUT = 25

# ESPN: таблицы лиг, которых нет в бесплатном football-data.org.
ESPN_STANDINGS = {"ksa.1": "Саудовская Про-лига"}

# ESPN: коды турниров.
ESPN_LEAGUES = {
    "por.1": "Лига Португалии",
    "uefa.champions": "Лига чемпионов",
    "uefa.europa": "Лига Европы",
    "uefa.europa.conf": "Лига конференций",
    "por.taca.portugal": "Кубок Португалии",
    "esp.1": "Ла Лига (Испания)",
    "eng.1": "АПЛ (Англия)",
    "ksa.1": "Саудовская Про-лига (там играет Роналду, Аль-Наср)",
    "uefa.nations": "Лига наций",
    "fifa.worldq.uefa": "Отбор ЧМ (Европа)",
    "fifa.world": "Чемпионат мира",
    "uefa.euro": "Чемпионат Европы",
}


def espn_day(league: str, day: date):
    r = requests.get(
        f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/scoreboard",
        params={"dates": day.strftime("%Y%m%d")}, timeout=TIMEOUT,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"},
    )
    r.raise_for_status()
    out = []
    for ev in r.json().get("events", []):
        comp = (ev.get("competitions") or [{}])[0]
        teams = {c.get("homeAway"): c for c in comp.get("competitors", [])}
        home, away = teams.get("home", {}), teams.get("away", {})
        names = {c.get("id"): c.get("team", {}).get("displayName") for c in comp.get("competitors", [])}
        events = []
        for d in comp.get("details", []) or []:
            kind = (d.get("type") or {}).get("text", "")
            if d.get("scoringPlay") or d.get("redCard"):
                events.append({
                    "minute": (d.get("clock") or {}).get("displayValue"),
                    "team": names.get((d.get("team") or {}).get("id")),
                    "player": ", ".join(a.get("displayName", "") for a in d.get("athletesInvolved", []) or []),
                    "type": "Goal" if d.get("scoringPlay") else "Card",
                    "detail": kind + (" (автогол)" if d.get("ownGoal") else "") + (" (пенальти)" if d.get("penaltyKick") else ""),
                })
        out.append({
            "competition": ESPN_LEAGUES.get(league, league),
            "local_time": ev.get("date"),
            "status": ((ev.get("status") or {}).get("type") or {}).get("description"),
            "completed": ((ev.get("status") or {}).get("type") or {}).get("completed"),
            "home": home.get("team", {}).get("displayName"),
            "away": away.get("team", {}).get("displayName"),
            "score": {"home": home.get("score"), "away": away.get("score")},
            "venue": (comp.get("venue") or {}).get("fullName"),
            "events": events,
        })
    return out


def espn_standings(league: str):
    r = requests.get(
        f"https://site.api.espn.com/apis/v2/sports/soccer/{league}/standings", timeout=TIMEOUT,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"},
    )
    r.raise_for_status()
    data = r.json()
    groups = data.get("children") or [data]
    entries = ((groups[0].get("standings") or {}).get("entries")) or []
    table = []
    for e in entries:
        st = {s.get("name"): s.get("value") for s in e.get("stats", []) or []}
        num = lambda k: int(st[k]) if isinstance(st.get(k), (int, float)) else None  # noqa: E731
        table.append({
            "pos": num("rank"), "team": (e.get("team") or {}).get("displayName"),
            "played": num("gamesPlayed"), "won": num("wins"), "draw": num("ties"), "lost": num("losses"),
            "gf": num("pointsFor"), "ga": num("pointsAgainst"), "points": num("points"),
        })
    table.sort(key=lambda r: r["pos"] if r["pos"] is not None else 99)
    return table


def fd_get(path, params=None):
    key = os.environ.get("FOOTBALL_DATA_KEY")
    if not key:
        raise RuntimeError("нет FOOTBALL_DATA_KEY")
    r = requests.get(
        f"https://api.football-data.org/v4{path}",
        headers={"X-Auth-Token": key},
        params=params,
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return r.json()


def af_get(path, params=None):
    key = os.environ.get("API_FOOTBALL_KEY")
    if not key:
        raise RuntimeError("нет API_FOOTBALL_KEY")
    r = requests.get(
        f"https://v3.football.api-sports.io{path}",
        headers={"x-apisports-key": key},
        params=params,
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    data = r.json()
    if data.get("errors"):
        raise RuntimeError(f"API-Football: {data['errors']}")
    return data.get("response", [])


def slim_fd_match(m):
    return {
        "competition": m.get("competition", {}).get("name"),
        "stage": m.get("stage"),
        "matchday": m.get("matchday"),
        "utc": m.get("utcDate"),
        "status": m.get("status"),
        "home": m.get("homeTeam", {}).get("name"),
        "away": m.get("awayTeam", {}).get("name"),
        "score": (m.get("score") or {}).get("fullTime"),
        "goals": [
            {"minute": g.get("minute"), "team": (g.get("team") or {}).get("name"),
             "scorer": (g.get("scorer") or {}).get("name"), "type": g.get("type")}
            for g in m.get("goals", []) or []
        ],
    }


def slim_af_fixture(f, events=None):
    fx, lg, tm, gl = f["fixture"], f["league"], f["teams"], f["goals"]
    out = {
        "league_id": lg["id"],
        "competition": AF_LEAGUES.get(lg["id"], lg["name"]),
        "round": lg.get("round"),
        "local_time": fx.get("date"),
        "status": fx["status"]["short"],
        "home": tm["home"]["name"],
        "away": tm["away"]["name"],
        "score": {"home": gl["home"], "away": gl["away"]},
        "penalties": f.get("score", {}).get("penalty"),
        "venue": (fx.get("venue") or {}).get("name"),
    }
    if events is not None:
        out["events"] = [
            {"minute": e["time"]["elapsed"], "extra": e["time"].get("extra"),
             "team": e["team"]["name"], "player": e["player"]["name"],
             "assist": (e.get("assist") or {}).get("name"),
             "type": e["type"], "detail": e["detail"]}
            for e in events if e["type"] in ("Goal", "Card") and
            (e["type"] == "Goal" or e["detail"] == "Red Card")
        ]
    return out


def collect(episode_day: date):
    yesterday = episode_day - timedelta(days=1)
    week_ahead = episode_day + timedelta(days=7)
    out = {
        "episode_date": episode_day.isoformat(),
        "results_date": yesterday.isoformat(),
        "generated_at": datetime.now(TZ).isoformat(timespec="seconds"),
        "favorites": list(FAVORITES["football_data"].keys()),
        "results": {"espn": [], "football_data": [], "api_football": []},
        "upcoming": {"football_data": [], "api_football": []},
        "next_days_espn": [],
        "standings": {},
        "top_scorers": {},
        "errors": [],
    }

    # --- football-data.org ---
    try:
        res = fd_get("/matches", {
            "competitions": ",".join(FD_COMPETITIONS),
            "dateFrom": yesterday.isoformat(), "dateTo": yesterday.isoformat(),
        })
        out["results"]["football_data"] = [slim_fd_match(m) for m in res.get("matches", [])]
    except Exception as e:  # noqa: BLE001
        out["errors"].append(f"football-data matches: {e}")

    for name, tid in FAVORITES["football_data"].items():
        try:
            res = fd_get(f"/teams/{tid}/matches", {"status": "SCHEDULED", "limit": 2})
            for m in res.get("matches", []):
                out["upcoming"]["football_data"].append(slim_fd_match(m))
        except Exception as e:  # noqa: BLE001
            out["errors"].append(f"football-data upcoming {name}: {e}")

    try:
        res = fd_get("/competitions/PPL/standings")
        table = next((s["table"] for s in res.get("standings", []) if s.get("type") == "TOTAL"), [])
        out["standings"]["Лига Португалии"] = [
            {"pos": r["position"], "team": r["team"]["name"], "played": r["playedGames"],
             "won": r["won"], "draw": r["draw"], "lost": r["lost"],
             "gf": r["goalsFor"], "ga": r["goalsAgainst"], "points": r["points"]}
            for r in table
        ]
    except Exception as e:  # noqa: BLE001
        out["errors"].append(f"football-data standings: {e}")

    try:
        res = fd_get("/competitions/PPL/scorers", {"limit": 5})
        out["top_scorers"]["Лига Португалии"] = [
            {"player": s["player"]["name"], "team": s["team"]["name"], "goals": s.get("goals")}
            for s in res.get("scorers", [])
        ]
    except Exception as e:  # noqa: BLE001
        out["errors"].append(f"football-data scorers: {e}")

    # --- ESPN (без ключа) ---
    for league in ESPN_LEAGUES:
        try:
            out["results"]["espn"] += espn_day(league, yesterday)
        except Exception as e:  # noqa: BLE001
            out["errors"].append(f"espn {league}: {e}")
        for k in range(0, 4):
            try:
                out["next_days_espn"] += [m for m in espn_day(league, episode_day + timedelta(days=k))
                                          if not m.get("completed")]
            except Exception:  # noqa: BLE001
                pass

    for league, title in ESPN_STANDINGS.items():
        try:
            out["standings"][title] = espn_standings(league)
        except Exception as e:  # noqa: BLE001
            out["errors"].append(f"espn standings {league}: {e}")

    # --- API-Football (необязательно) ---
    if not os.environ.get("API_FOOTBALL_KEY"):
        out["window"] = {"from": yesterday.isoformat(), "to": week_ahead.isoformat()}
        return out
    try:
        fixtures = af_get("/fixtures", {"date": yesterday.isoformat(), "timezone": "Europe/London"})
        fixtures = [f for f in fixtures if f["league"]["id"] in AF_LEAGUES]
        fav_ids = set(FAVORITES["api_football"].values())
        # События (авторы голов) запрашиваем для завершённых матчей, но не больше 25 штук,
        # чтобы уложиться в 100 запросов в день бесплатного плана.
        fixtures.sort(key=lambda f: (
            not ({f["teams"]["home"]["id"], f["teams"]["away"]["id"]} & fav_ids),
            list(AF_LEAGUES).index(f["league"]["id"]),
        ))
        budget = 25
        for f in fixtures:
            events = None
            if f["fixture"]["status"]["short"] in ("FT", "AET", "PEN") and budget > 0:
                try:
                    events = af_get("/fixtures/events", {"fixture": f["fixture"]["id"]})
                    budget -= 1
                except Exception as e:  # noqa: BLE001
                    out["errors"].append(f"api-football events {f['fixture']['id']}: {e}")
            out["results"]["api_football"].append(slim_af_fixture(f, events))
    except Exception as e:  # noqa: BLE001
        out["errors"].append(f"api-football fixtures: {e}")

    for name, tid in FAVORITES["api_football"].items():
        try:
            nxt = af_get("/fixtures", {"team": tid, "next": 2, "timezone": "Europe/London"})
            out["upcoming"]["api_football"] += [slim_af_fixture(f) for f in nxt]
        except Exception as e:  # noqa: BLE001
            out["errors"].append(f"api-football upcoming {name}: {e}")

    # Матчи сегодня и в ближайшую неделю в важных турнирах (для анонса).
    try:
        ahead = af_get("/fixtures", {"date": episode_day.isoformat(), "timezone": "Europe/London"})
        out["today"] = [slim_af_fixture(f) for f in ahead if f["league"]["id"] in AF_LEAGUES]
    except Exception as e:  # noqa: BLE001
        out["errors"].append(f"api-football today: {e}")

    out["window"] = {"from": yesterday.isoformat(), "to": week_ahead.isoformat()}
    return out


def main():
    if len(sys.argv) > 1:
        day = date.fromisoformat(sys.argv[1])
    else:
        day = datetime.now(TZ).date()
    data = collect(day)
    path = ROOT / "data" / f"{day.isoformat()}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    n = sum(len(v) for v in data["results"].values())
    print(f"Сохранено {path} · матчей: {n} · ошибок: {len(data['errors'])}")
    for err in data["errors"]:
        print("  !", err)


if __name__ == "__main__":
    main()
