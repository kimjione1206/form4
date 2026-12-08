from form4.past import gone, remember


def profile(slug, ticker=None, cik="900", name="EXAMPLE CORP", last="2026-09-29", sell_last=None):
    return {"slug": slug, "ticker": ticker or slug, "issuer_cik": cik, "name": name,
            "last_date": last, "sell_last_date": sell_last}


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
