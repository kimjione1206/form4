"""한 번이라도 만든 회사 페이지 기록(data/past_pages.json). 60일 안에 거래가 끊겨도 페이지 주소를 지우지 않으려고 쓴다."""

from form4.rank import clean_ticker


def remember(past: dict, profiles: list[dict]) -> dict:
    """지금 페이지가 있는 회사를 기록에 더한다. last = 페이지에 보인 마지막 거래일(매수·매도 중 늦은 날).
    종목 코드가 바뀌어 주소가 달라진 회사는 옛 주소에 to = 지금 주소를 적는다."""
    out = dict(past)
    for c in profiles:
        out[c["slug"]] = {"t": c["ticker"], "n": c["name"], "cik": c["issuer_cik"],
                          "last": max(filter(None, [c["last_date"], c["sell_last_date"]]), default=None)}
    now = {c["issuer_cik"]: c["slug"] for c in profiles}
    for slug, e in out.items():
        if now.get(e["cik"], slug) != slug:
            out[slug] = {**e, "to": now[e["cik"]]}
    return out


def moved(past: dict) -> dict[str, str]:
    """옛 주소 → 같은 회사의 새 주소. 새 주소를 그 뒤 다른 회사가 쓰게 됐으면 잇지 않는다."""
    return {s: e["to"] for s, e in sorted(past.items()) if "to" in e and past[e["to"]]["cik"] == e["cik"]}


def gone(past: dict, profiles: list[dict]) -> list[dict]:
    """기록에는 있지만 지금 60일 안에 거래가 없어 회사 페이지 재료가 없는 주소들(주소 순).
    새 주소로 이은 옛 주소와, 종목 코드가 없는 회사(번호 등을 적은 것)는 뺀다."""
    skip = {c["slug"] for c in profiles} | moved(past).keys()
    return [{"slug": s, **e, "t": t} for s, e in sorted(past.items())
            if s not in skip and (t := clean_ticker(e["t"]))]
