"""주간 정리: 한 주(월~금) 동안 SEC에 접수된 임원·이사 장내 매수·매도를 그 주가 끝나면 한 번 저장한다
(data/weeks/YYYY-Www.json). 저장한 주는 다시 고치지 않아서, 기사·블로그가 걸어 둔 주소의 숫자가 바뀌지 않는다."""

import json
from datetime import date, timedelta
from pathlib import Path

from form4.rank import profiles

KEEP_WEEKS = 4  # 저장 안 된 주를 만들 때 거슬러 올라가는 최대 주 수(그보다 오래되면 60일 보관 자료가 모자람)
TOP = 10  # 주간 페이지 표에 싣는 회사 수


def completed_weeks(as_of: date, n: int = KEEP_WEEKS) -> list[date]:
    """금요일 공시까지 반영된(끝난) 주의 월요일들, 최근 것부터 n개."""
    monday = as_of - timedelta(days=as_of.weekday())
    if as_of < monday + timedelta(days=4):  # 이번 주 금요일 전이면 지난주부터
        monday -= timedelta(days=7)
    return [monday - timedelta(days=7 * i) for i in range(n)]


def snapshot(records: list[dict], monday: date, titles: dict, fx_rate: float, slugs: dict) -> dict:
    """slugs: 회사 CIK → 지금 사이트의 회사 페이지 주소(없으면 이 주 자료로 만든 주소)."""
    friday = monday + timedelta(days=4)
    week = [r for r in records if monday.isoformat() <= r["filed"] <= friday.isoformat()]
    ps = profiles(week, friday, titles)

    def row(c, people, usd):
        return {"t": c["ticker"], "n": c["name"], "s": slugs.get(c["issuer_cik"], c["slug"]),
                "people": c[people], "usd": c[usd]}
    buys = sorted((c for c in ps if c["people"]), key=lambda c: (-c["people"], -c["total_usd"], c["name"]))
    sells = sorted((c for c in ps if c["sale_people"]), key=lambda c: (-c["sale_people"], -c["sale_usd"], c["name"]))
    year, num, _ = monday.isocalendar()
    return {"week": f"{year}-W{num:02d}", "start": monday.isoformat(), "end": friday.isoformat(), "fx": fx_rate,
            "buy_count": len(buys), "sell_count": len(sells),
            "buys": [row(c, "people", "total_usd") for c in buys[:TOP]],
            "sells": [row(c, "sale_people", "sale_usd") for c in sells[:TOP]]}


def update(weeks_dir: Path, records: list[dict], as_of: date, titles: dict, fx_rate: float,
           slugs: dict) -> list[dict]:
    """끝났는데 아직 저장 안 된 주(최근 KEEP_WEEKS주 안)를 저장하고, 저장된 모든 주를 최신 순으로 돌려준다."""
    weeks_dir.mkdir(parents=True, exist_ok=True)
    for monday in completed_weeks(as_of):
        year, num, _ = monday.isocalendar()
        path = weeks_dir / f"{year}-W{num:02d}.json"
        if not path.exists():
            path.write_text(json.dumps(snapshot(records, monday, titles, fx_rate, slugs),
                                       ensure_ascii=False, indent=1) + "\n")
    return sorted((json.loads(p.read_text()) for p in weeks_dir.glob("*.json")),
                  key=lambda w: w["start"], reverse=True)


def label(w: dict) -> str:
    s, e = date.fromisoformat(w["start"]), date.fromisoformat(w["end"])
    end = f"{e.year}년 {e.month}월 {e.day}일" if e.year != s.year else f"{e.month}월 {e.day}일"
    return f"{s.year}년 {s.month}월 {s.day}일 ~ {end}"


def slug(w: dict) -> str:
    return w["week"].replace("-W", "-")
