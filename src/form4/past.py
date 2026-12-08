"""한 번이라도 만든 회사 페이지 기록(data/past_pages.json). 60일 안에 거래가 끊겨도 페이지 주소를 지우지 않으려고 쓴다."""


def remember(past: dict, profiles: list[dict]) -> dict:
    """지금 페이지가 있는 회사를 기록에 더한다. last = 페이지에 보인 마지막 거래일(매수·매도 중 늦은 날)."""
    out = dict(past)
    for c in profiles:
        out[c["slug"]] = {"t": c["ticker"], "n": c["name"], "cik": c["issuer_cik"],
                          "last": max(filter(None, [c["last_date"], c["sell_last_date"]]), default=None)}
    return out


def gone(past: dict, profiles: list[dict]) -> list[dict]:
    """기록에는 있지만 지금 60일 안에 거래가 없어 회사 페이지 재료가 없는 주소들(주소 순)."""
    current = {c["slug"] for c in profiles}
    return [{"slug": s, **e} for s, e in sorted(past.items()) if s not in current]
