from form4.past import gone, moved, remember


def profile(slug, ticker=None, cik="900", name="EXAMPLE CORP", last="2026-09-29", sell_last=None):
    return {"slug": slug, "ticker": ticker or slug, "issuer_cik": cik, "name": name,
            "rows": [{"date": last}] if last else [], "sale_rows": [{"date": sell_last}] if sell_last else []}


def test_remember_keeps_every_page_with_latest_trade_date():
    past = {"OLD": {"t": "OLD", "n": "OLD CO", "cik": "1", "last": "2026-08-01"}}
    out = remember(past, [profile("EXM", last="2026-09-01", sell_last="2026-09-20"),
                          profile("SEL", cik="2", name="SELLER CO", last=None, sell_last="2026-09-10")])
    assert out == {
        "OLD": {"t": "OLD", "n": "OLD CO", "cik": "1", "last": "2026-08-01"},
        "EXM": {"t": "EXM", "n": "EXAMPLE CORP", "cik": "900", "last": "2026-09-20"},
        "SEL": {"t": "SEL", "n": "SELLER CO", "cik": "2", "last": "2026-09-10"},
    }


def test_gone_lists_only_pages_without_a_current_company():
    past = {"EXM": {"t": "EXM", "n": "EXAMPLE CORP", "cik": "900", "last": "2026-09-01"},
            "GEO": {"t": "GEO", "n": "GEO GROUP INC", "cik": "923796", "last": "2026-09-11"},
            "ABC": {"t": "ABC", "n": "ABC CO", "cik": "5", "last": "2026-08-01"}}
    assert gone(past, [profile("EXM")]) == [
        {"slug": "ABC", "t": "ABC", "n": "ABC CO", "cik": "5", "last": "2026-08-01"},
        {"slug": "GEO", "t": "GEO", "n": "GEO GROUP INC", "cik": "923796", "last": "2026-09-11"}]


def test_old_address_of_same_company_points_to_the_current_one():
    past = {"NYSEFLG": {"t": "NYSE:FLG", "n": "FLAGSTAR", "cik": "7", "last": "2026-09-01"},
            "EBMT": {"t": "EBMT", "n": "EAGLE", "cik": "8", "last": "2026-09-02"}}
    now = [profile("FLG", cik="7", name="FLAGSTAR")]
    out = remember(past, now)
    assert out["NYSEFLG"] == {**past["NYSEFLG"], "to": "FLG"}
    assert "to" not in out["FLG"] and "to" not in out["EBMT"]
    assert moved(out) == {"NYSEFLG": "FLG"}
    assert [g["slug"] for g in gone(out, now)] == ["EBMT"]
    # 60일 거래가 끊겨도 옛 주소는 계속 새 주소로 잇고, '거래 없음' 페이지는 새 주소 하나만
    later = remember(out, [])
    assert moved(later) == {"NYSEFLG": "FLG"}
    assert [g["slug"] for g in gone(later, [])] == ["EBMT", "FLG"]


def test_address_comes_back_when_the_ticker_flips_back():
    a, b = profile("BRK.A", cik="7"), profile("BRK.B", cik="7")
    out = remember(remember({}, [a]), [b])
    assert moved(out) == {"BRK.A": "BRK.B"}
    assert moved(remember(out, [a])) == {"BRK.B": "BRK.A"}


def test_old_address_not_linked_to_another_company():
    # 옛 주소가 가리키던 코드를 다른 회사가 쓰게 되면 잇지 않고 '거래 없음' 페이지로 둔다
    out = remember(remember({}, [profile("LAB-1", ticker="LAB", cik="1")]), [profile("LAB", cik="1")])
    assert moved(out) == {"LAB-1": "LAB"}
    now = [profile("LAB", cik="2")]
    out = remember(out, now)
    assert moved(out) == {}
    assert [g["slug"] for g in gone(out, now)] == ["LAB-1"]


def test_past_tickers_cleaned_and_pages_without_a_real_ticker_dropped():
    past = {"1314152": {"t": "1314152", "n": "JLL INCOME", "cik": "1314152", "last": "2026-12-01"},
            "NYSETRN": {"t": "NYSE/TRN", "n": "TRINITY", "cik": "9", "last": "2026-10-01"}}
    assert [(g["slug"], g["t"]) for g in gone(past, [])] == [("NYSETRN", "TRN")]
