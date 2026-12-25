from datetime import date

from form4 import store
from form4.rank import clean_ticker, owner_label, profiles, rank
from helpers import director, entity_director, fund, make_rec, officer

AS_OF = date(2026, 10, 2)
TITLES = {"Chief Financial Officer": "재무이사(CFO)"}


def buys(n, value_each=20_000.0, issuer="900", **kw):
    return [make_rec(f"{issuer}-{i}", issuer=issuer, owners=[director(str(i))],
                     shares=value_each / 20, price=20.0, **kw) for i in range(n)]


def test_needs_three_people():
    assert rank(buys(2), AS_OF, TITLES) == []
    assert rank(buys(3), AS_OF, TITLES)[0]["people"] == 3


def test_person_below_10k_not_counted():
    recs = buys(2) + [make_rec("small", owners=[director("99")], shares=100, price=99.0)]
    assert rank(recs, AS_OF, TITLES) == []  # 9,900달러는 세지 않음


def test_ten_pct_owner_excluded_but_reported():
    recs = buys(3) + [make_rec("F", owners=[fund("50")], shares=1000, price=100.0)]
    c = rank(recs, AS_OF, TITLES)[0]
    assert c["people"] == 3 and c["total_usd"] == 60_000.0
    assert c["ten_pct_usd"] == 100_000.0


def test_outside_window_ignored():
    recs = buys(2) + [make_rec("old", owners=[director("77")], date="2026-08-03",
                               shares=1000, price=20.0)]
    assert rank(recs, AS_OF, TITLES) == []


def test_sort_by_people_then_total():
    a = buys(3, value_each=50_000, issuer="A")
    b = buys(4, value_each=11_000, issuer="B")
    c = buys(3, value_each=90_000, issuer="C")
    assert [r["issuer_cik"] for r in rank(a + b + c, AS_OF, TITLES)] == ["B", "C", "A"]


def test_sale_people_and_tags():
    recs = buys(2) + [
        make_rec("ceo", owners=[officer("5", "Chief Executive Officer")], plan=True,
                 direct="I", shares=1000, price=20.0),
        make_rec("s1", code="S", owners=[director("0")]),
    ]
    c = rank(recs, AS_OF, TITLES)[0]
    assert c["sale_people"] == 1 and "sales" not in c
    assert c["tags"] == ["대표이사 포함", "계획 매수 포함"]
    row = [r for r in c["rows"] if r["ceo"]][0]
    assert row["who"] == "대표이사" and row["tags"] == ["계획 매수", "간접"]


def test_same_day_batch_tag():
    owners = [officer(str(i), "Senior Vice President") for i in range(3)]
    recs = [make_rec(f"v{i}", owners=[o], filed="2026-10-01", shares=1000, price=20.0 + i)
            for i, o in enumerate(owners)]
    assert "같은 날 여러 명 매수" in rank(recs, AS_OF, TITLES)[0]["tags"]
    spread = [make_rec(f"w{i}", owners=[o], filed="2026-10-01", shares=1000, price=20.0 * (i + 1))
              for i, o in enumerate(owners)]
    assert "같은 날 여러 명 매수" not in rank(spread, AS_OF, TITLES)[0]["tags"]


def test_same_day_batch_tag_svp_evp_abbreviations():
    titles = ["SVP Sales", "EVP Operations", "SVP Finance"]
    recs = [make_rec(f"a{i}", owners=[officer(str(i), t)], filed="2026-10-01",
                     shares=1000, price=20.0 + i) for i, t in enumerate(titles)]
    assert "같은 날 여러 명 매수" in rank(recs, AS_OF, TITLES)[0]["tags"]


def test_increase_and_rows():
    recs = buys(2) + [make_rec("x", owners=[officer("8", "Chief Financial Officer")],
                               shares=1000, price=20.0, after=6000.0),
                      make_rec("y", owners=[director("9")], shares=1000, price=20.0, after=1000.0)]
    c = rank(recs, AS_OF, TITLES)[0]
    inc = {r["who"]: r["increase"] for r in c["rows"]}
    assert abs(inc["재무이사(CFO)"] - 0.2) < 1e-9
    director_incs = [r["increase"] for r in c["rows"] if r["who"] == "이사"]
    assert "new" in director_incs
    assert 0.25 in director_incs
    assert c["top"]["value"] == max(r["value"] for r in c["rows"])
    assert c["officer_titles"] == ["Chief Financial Officer"]


def test_joint_filing_counted_once_in_total():
    joint = make_rec("J", owners=[director("1"), director("2"), director("3")],
                     shares=1000, price=20.0)
    c = rank([joint], AS_OF, TITLES)[0]
    assert c["people"] == 3 and c["total_usd"] == 20_000.0
    assert c["rows"][0]["who"] == "이사 외 2명"


def test_owner_label():
    assert owner_label(officer("1", "Chief Financial Officer"), TITLES) == "재무이사(CFO)"
    assert owner_label(officer("1", "CEO & Founder"), TITLES) == "대표이사"
    assert owner_label(officer("1", "SVP Sales"), TITLES) == "SVP Sales"
    assert owner_label(officer("1", ""), TITLES) == "임원"
    assert owner_label(director("1"), TITLES) == "이사"
    for t in ["See Remarks", " see remark ", "SEE REMARKS", "   "]:
        assert owner_label(officer("1", t), {"See Remarks": "비고 참조"}) == "임원"
    assert owner_label(officer("1", "See Remarks below"), TITLES) == "See Remarks below"


def test_officer_titles_include_sellers_and_skip_see_remarks():
    recs = buys(2) + [make_rec("r", owners=[officer("8", "See Remarks")], shares=1000, price=20.0)] + sold(
        "s", [officer("9", "Chief Legal Officer")], issuer="X", ticker="SEL")
    ps = {p["issuer_cik"]: p for p in profiles(recs, AS_OF, TITLES)}
    assert ps["900"]["officer_titles"] == []
    assert ps["X"]["officer_titles"] == ["Chief Legal Officer"]


def test_company_without_ticker_excluded():
    assert rank(buys(3, ticker=""), AS_OF, TITLES) == []
    assert rank(buys(3, ticker="NONE"), AS_OF, TITLES) == []
    assert rank(buys(3, ticker=" n/a "), AS_OF, TITLES) == []
    for ticker in ["-", "..", " . "]:
        assert rank(buys(3, ticker=ticker), AS_OF, TITLES) == []
    assert rank(buys(3, ticker="EXM"), AS_OF, TITLES)[0]["ticker"] == "EXM"


def test_clean_ticker_takes_first_real_code():
    for raw, code in {"(CALX)": "CALX", "NYSE: KRC": "KRC", "NYSE/TRN": "TRN", "NASDAQ:SVC": "SVC", "ASX:LNW": "LNW",
                      "ASX": "ASX", "HEI, HEI.A": "HEI", "BIO BIO.B": "BIO", "MOGA/MOGB": "MOGA", "WSO; WSOB": "WSO",
                      "Z AND ZG": "Z", " brk.b ": "BRK.B", "GEF-B": "GEF-B"}.items():
        assert clean_ticker(raw) == code, raw
    for raw in ["", "NONE", "[NONE]", " n/a ", "(N/A)", "1314152", "-", " . "]:  # 숫자만 있으면 회사 등록 번호를 적은 것
        assert clean_ticker(raw) == "", raw


def test_company_ticker_and_slug_cleaned():
    c = rank(buys(3, ticker="NYSE: KRC"), AS_OF, TITLES)[0]
    assert (c["ticker"], c["slug"]) == ("KRC", "KRC")
    assert rank(buys(3, ticker="1314152"), AS_OF, TITLES) == []
    late = make_rec("late", owners=[director("9")], filed="2026-10-02", ticker="[NONE]")
    assert rank(buys(3, ticker="EXM") + [late], AS_OF, TITLES)[0]["ticker"] == "EXM"  # 최근 신고에 코드가 없으면 앞 신고 것


def test_slug_same_ticker_later_gets_cik_suffix():
    recs = buys(3, issuer="11", ticker="ABC") + buys(4, issuer="22", ticker="ABC")
    assert [c["slug"] for c in rank(recs, AS_OF, TITLES)] == ["ABC", "ABC-11"]


def test_entity_directors_are_not_people():
    joint = make_rec("E", owners=[entity_director("1"), entity_director("2"), entity_director("3")],
                     shares=1000, price=20.0)
    assert rank([joint], AS_OF, TITLES) == []


def test_entity_director_not_third_person_but_reported():
    ent = make_rec("E", owners=[entity_director("50")], shares=1000, price=100.0)
    assert rank(buys(2) + [ent], AS_OF, TITLES) == []
    c = rank(buys(3) + [ent], AS_OF, TITLES)[0]
    assert c["people"] == 3 and c["total_usd"] == 60_000.0
    assert c["ten_pct_usd"] == 100_000.0


def test_owner_label_ignores_title_translation_failing_guard():
    titles = {"Chief Growth Officer": "최고성장책임자"}  # 금지어 '성장'
    assert owner_label(officer("1", "Chief Growth Officer"), titles) == "Chief Growth Officer"


def test_dividend_reinvestment_ignored():
    assert rank(buys(3, drip=True), AS_OF, TITLES) == []
    recs = buys(3) + [make_rec("D", owners=[director("0")], drip=True, shares=1000, price=20.0)]
    c = rank(recs, AS_OF, TITLES)[0]
    assert c["total_usd"] == 60_000.0 and len(c["rows"]) == 3
    fund_drip = make_rec("FD", owners=[fund("50")], drip=True, shares=1000, price=100.0)
    assert rank(buys(3) + [fund_drip], AS_OF, TITLES)[0]["ten_pct_usd"] == 0.0


def test_offering_not_counted_but_reported():
    offer = make_rec("O", owners=[director("7")], offering=True, shares=1000, price=30.0)
    assert rank(buys(2) + [offer], AS_OF, TITLES) == []
    fund_offer = make_rec("FO", owners=[fund("50")], offering=True, shares=1000, price=100.0)
    c = rank(buys(3) + [offer, fund_offer], AS_OF, TITLES)[0]
    assert c["people"] == 3 and c["total_usd"] == 60_000.0 and len(c["rows"]) == 3
    assert c["offering_usd"] == 30_000.0 and c["ten_pct_usd"] == 0.0  # 대주주의 증자 참여도 '장내 매수'가 아님
    assert rank(buys(3), AS_OF, TITLES)[0]["offering_usd"] == 0.0


def sold(accession, owners, **kw):
    """저장될 때처럼 신고서당 한 줄로 줄인 매도."""
    return store.merge([], [make_rec(accession, code="S", owners=owners, **kw)])


def test_sale_people_and_usd_count_only_insider_individuals():
    recs = buys(3) + (
        sold("s1", [director("0"), entity_director("E")], shares=100, price=10.0)
        + sold("s2", [director("0")], shares=50, price=10.0)
        + sold("s3", [officer("8", "Chief Financial Officer")], shares=10, price=10.0)
        + sold("s4", [entity_director("E2")], shares=1000, price=10.0)
        + sold("s5", [director("9"), fund("F")], shares=20, price=10.0)
    ) + [{**make_rec("s6", code="S", owners=[fund("F2")], shares=1000, price=10.0),
          "value": 10_000.0}]  # 10% 대주주만 (저장 단계에서 빠지지만 혹시 들어와도 안 셈)
    c = rank(recs, AS_OF, TITLES)[0]
    assert c["sale_people"] == 3  # 이사 0, CFO 8, 이사 9 — 법인·대주주는 빼고
    assert c["sale_usd"] == 1_800.0
    assert sorted(r["url"][-2:] for r in c["sale_rows"]) == ["s1", "s2", "s3", "s5"]
    assert c["people"] == 3 and c["total_usd"] == 60_000.0  # 매도는 조건·순서에 영향 없음


def test_sale_rows_decrease_tags_and_order():
    recs = buys(3) + (
        sold("a", [officer("8", "Chief Financial Officer"), director("2")], date="2026-09-20",
             shares=200, price=10.0, after=800.0, plan=True, exercise=True, tax=True, offering=True, direct="I")
        + sold("b", [director("0")], date="2026-09-25", shares=100, price=10.0, after=None)
        + sold("c", [director("1")], date="2026-09-25", shares=10, price=10.0, after=0.0)
    )
    rows = rank(recs, AS_OF, TITLES)[0]["sale_rows"]
    assert [r["url"][-1] for r in rows] == ["b", "c", "a"]
    a = rows[2]
    assert a["who"] == "재무이사(CFO) 외 1명" and a["value"] == 2_000.0
    assert abs(a["decrease"] - 0.2) < 1e-9
    assert a["tags"] == ["계획 매도", "옵션 행사 후 매도", "세금 납부용 매도", "공모·장외 매도", "간접"]
    assert (a["date"], a["filed"]) == ("2026-09-20", "2026-09-20")
    assert rows[0]["decrease"] is None and rows[0]["tags"] == []
    assert rows[1]["decrease"] == 1.0  # 전부 팜
    zero = sold("z", [director("0")], shares=0.0, price=10.0, after=0.0)
    assert rank(buys(3) + zero, AS_OF, TITLES)[0]["sale_rows"][0]["decrease"] is None


def test_old_shape_sale_rows_count_as_zero_amount():
    old = {k: v for k, v in make_rec("old", code="S").items() if k in store.SALE_KEYS}
    c = rank(buys(3) + [old], AS_OF, TITLES)[0]
    assert c["sale_people"] == 1 and c["sale_usd"] == 0.0
    [row] = c["sale_rows"]
    assert row["value"] == 0.0 and row["decrease"] is None and row["tags"] == []


def test_no_sales():
    c = rank(buys(3), AS_OF, TITLES)[0]
    assert (c["sale_people"], c["sale_usd"], c["sale_rows"]) == (0, 0.0, [])


def test_profile_with_only_sells():
    recs = buys(3) + sold("s", [director("7")], issuer="X", ticker="SEL", shares=100, price=10.0)
    p = {c["issuer_cik"]: c for c in profiles(recs, AS_OF, TITLES)}["X"]
    assert p["qualified"] is False and p["slug"] == "SEL"
    assert (p["people"], p["total_usd"], p["rows"], p["top"]) == (0, 0.0, [], None)
    assert p["sale_people"] == 1 and p["sale_usd"] == 1_000.0 and len(p["sale_rows"]) == 1


def test_profile_two_small_buyers_shows_what_exists():
    recs = [make_rec("a", owners=[director("1")], shares=1000, price=20.0),
            make_rec("b", owners=[director("2")], shares=100, price=20.0)]  # 2,000달러도 셈
    [p] = profiles(recs, AS_OF, TITLES)
    assert p["qualified"] is False
    assert p["people"] == 2 and p["total_usd"] == 22_000.0 and len(p["rows"]) == 2
    assert p["top"]["value"] == 20_000.0 and p["tags"] == []


def test_profiles_skip_companies_without_insider_trades_or_ticker():
    recs = (buys(2, issuer="NT", ticker="")
            + [make_rec("F", issuer="FU", owners=[fund("50")]),
               make_rec("O", issuer="OF", owners=[director("1")], offering=True),
               make_rec("D", issuer="DR", owners=[director("1")], drip=True)]
            + sold("E", [entity_director("9")], issuer="EN"))
    assert profiles(recs, AS_OF, TITLES) == []


def test_qualified_flag_matches_rank():
    recs = (buys(3, issuer="A", ticker="AAA") + buys(4, value_each=11_000, issuer="B", ticker="BBB")
            + buys(2, issuer="C", ticker="CCC") + sold("s", [director("1")], issuer="D", ticker="DDD"))
    ps = profiles(recs, AS_OF, TITLES)
    assert [p["issuer_cik"] for p in ps if p["qualified"]] == [c["issuer_cik"] for c in rank(recs, AS_OF, TITLES)]
    assert {p["issuer_cik"]: p["qualified"] for p in ps} == {"A": True, "B": True, "C": False, "D": False}


def test_profile_slugs_unique_and_listed_slugs_unchanged():
    small = [make_rec(f"n{i}", issuer="33", ticker="ABC", owners=[director(str(i))], shares=100, price=20.0)
             for i in range(6)]  # 6명이지만 각자 2,000달러 → 목록 밖, 사람 수는 더 많음
    recs = buys(3, issuer="11", ticker="ABC") + buys(4, issuer="22", ticker="ABC") + small
    listed = {c["issuer_cik"]: c["slug"] for c in rank(buys(3, issuer="11", ticker="ABC")
                                                        + buys(4, issuer="22", ticker="ABC"), AS_OF, TITLES)}
    ps = profiles(recs, AS_OF, TITLES)
    slugs = {p["issuer_cik"]: p["slug"] for p in ps}
    assert {k: slugs[k] for k in listed} == listed == {"22": "ABC", "11": "ABC-11"}
    assert slugs["33"] == "ABC-33" and len(set(slugs.values())) == len(ps)
    assert {c["issuer_cik"]: c["slug"] for c in rank(recs, AS_OF, TITLES)} == listed


def test_absurd_buy_price_is_filing_error():
    slbt = make_rec("bad", owners=[director("88")], shares=4_400_000, price=2_272_653.0)  # SLBT 사례
    c = rank(buys(3) + [slbt], AS_OF, TITLES)[0]
    assert c["people"] == 3 and c["total_usd"] == 60_000.0 and len(c["rows"]) == 3
    assert c["price_error_count"] == 1
    assert rank(buys(2) + [slbt], AS_OF, TITLES) == []
    assert profiles(buys(3), AS_OF, TITLES)[0]["price_error_count"] == 0


def test_allowlisted_ticker_high_price_counted():
    recs = [make_rec(f"b{i}", owners=[director(str(i))], ticker="BRK.A", shares=1, price=700_000.0)
            for i in range(3)]
    c = rank(recs, AS_OF, TITLES)[0]
    assert c["total_usd"] == 2_100_000.0 and c["price_error_count"] == 0


def test_sale_with_price_error_flag():
    partial = store.merge([], [make_rec("s1", code="S", owners=[director("0")], shares=100, price=10.0),
                               make_rec("s1", code="S", owners=[director("0")], shares=9, price=60_000.0)])
    all_bad = store.merge([], [make_rec("s2", code="S", owners=[director("1")], shares=9, price=60_000.0)])
    c = profiles(buys(3) + partial + all_bad, AS_OF, TITLES)[0]
    assert c["sale_people"] == 1 and c["sale_usd"] == 1000.0 and len(c["sale_rows"]) == 1
    assert c["price_error_count"] == 2


def test_company_with_only_price_error_filings_keeps_page_with_note():
    slbt = make_rec("bad", issuer="77", owners=[director("88")], shares=4_400_000, price=2_272_653.0, ticker="SLBT")
    [c] = profiles([slbt], AS_OF, TITLES)
    assert c["ticker"] == "SLBT" and not c["qualified"] and c["people"] == 0 and c["total_usd"] == 0
    assert c["rows"] == [] and c["price_error_count"] == 1


def test_price_error_filings_listed_newest_first_people_only():
    old = make_rec("e1", owners=[director("88")], shares=10, price=50_000.0, date="2026-09-01", filed="2026-09-02")
    new = make_rec("e2", owners=[director("89")], shares=10, price=50_000.0, date="2026-09-20", filed="2026-09-22")
    fund_bad = make_rec("e3", owners=[fund("90")], shares=10, price=50_000.0)  # 사람 신고가 아니면 세지 않음
    c = profiles(buys(3) + [old, new, fund_bad], AS_OF, TITLES)[0]
    assert c["price_error_count"] == 2
    assert c["price_error_filings"] == [{"filed": "2026-09-22", "url": "https://www.sec.gov/e2"},
                                        {"filed": "2026-09-02", "url": "https://www.sec.gov/e1"}]
    assert c["ten_pct_usd"] == 0  # 오류 줄은 대주주 금액에도 넣지 않는다


# ---- 묶음 B (2026-10-05): 주당 가격·주식 수, 거래일 기준 같은 날, 일괄 매수, 상위 1명 비중, 같은 사람 ----

def test_buy_rows_shares_and_avg_price():
    recs = buys(2) + [make_rec("m", owners=[director("7")], shares=1000, price=20.0),
                      make_rec("m", owners=[director("7")], shares=3000, price=24.0, date="2026-10-01")]
    c = rank(recs, AS_OF, TITLES)[0]
    row = next(r for r in c["rows"] if r["url"].endswith("/m"))
    assert row["shares"] == 4000 and abs(row["avg_price"] - 23.0) < 1e-9  # 92,000 / 4,000
    zero = make_rec("z", owners=[director("8")], shares=0.0, price=20.0)
    [c] = profiles([zero], AS_OF, TITLES)  # 목록 밖 회사는 있는 그대로 보여 준다
    assert c["rows"][0]["avg_price"] is None and c["avg_price"] is None


def test_company_avg_price_weighted_by_shares():
    recs = [make_rec("a", owners=[director("1")], shares=1000, price=20.0),
            make_rec("b", owners=[director("2")], shares=3000, price=30.0),
            make_rec("c", owners=[director("3")], shares=1000, price=50.0)]
    c = rank(recs, AS_OF, TITLES)[0]
    assert abs(c["avg_price"] - 32.0) < 1e-9  # 160,000 / 5,000
    assert profiles(sold("s", [director("1")], issuer="X", ticker="SEL"), AS_OF, TITLES)[0]["avg_price"] is None


def test_no_company_avg_price_when_different_securities_are_mixed():
    # 보통주와 예탁증서(ADR)·우선주처럼 주당 가격이 크게 다른 매수가 섞이면 평균이 뜻이 없다
    recs = [make_rec(str(i), owners=[director(str(i))], shares=1000, price=p) for i, p in enumerate([70.0, 71.0, 357.0])]
    c = rank(recs, AS_OF, TITLES)[0]
    assert c["avg_price"] is None and [r["avg_price"] for r in c["rows"]] == [357.0, 71.0, 70.0]


def test_sale_rows_shares_and_avg_price():
    recs = buys(3) + sold("a", [director("0")], shares=200, price=12.5) + [
        {k: v for k, v in make_rec("old", code="S").items() if k in store.SALE_KEYS}]
    rows = {r["url"][-3:]: r for r in rank(recs, AS_OF, TITLES)[0]["sale_rows"]}
    assert rows["v/a"]["shares"] == 200 and rows["v/a"]["avg_price"] == 12.5
    assert rows["old"]["avg_price"] is None  # 예전 모양(수량·금액 없음)


def test_same_day_groups_by_trade_date_not_filing_date():
    owners = [officer(str(i), "Senior Vice President") for i in range(3)]
    recs = [make_rec(f"v{i}", owners=[o], date="2026-09-18", filed=f"2026-09-2{1 + i % 2}",
                     shares=1000, price=20.0 + i) for i, o in enumerate(owners)]
    assert "같은 날 여러 명 매수" in rank(recs, AS_OF, TITLES)[0]["tags"]
    apart = [make_rec(f"w{i}", owners=[o], date=f"2026-09-1{i}", filed="2026-09-21",
                      shares=1000, price=20.0 + i) for i, o in enumerate(owners)]
    assert "같은 날 여러 명 매수" not in rank(apart, AS_OF, TITLES)[0]["tags"]


def test_bulk_tag_ten_people_same_trade_date():
    from form4 import config
    assert config.BULK_MIN_PEOPLE == 10
    day = [make_rec(f"d{i}", owners=[director(str(i))], date="2026-09-18", filed=f"2026-09-2{1 + i % 2}",
                    shares=1000, price=20.0 + i) for i in range(11)]
    other = [make_rec("x", owners=[director("50")], date="2026-09-25", shares=1000, price=20.0)]
    c = rank(day + other, AS_OF, TITLES)[0]
    assert "하루 11명 일괄 매수" in c["tags"]
    assert c["bulk"] == {"date": "2026-09-18", "people": 11}
    assert c["people"] == 12  # 인원·순서 계산은 그대로
    nine = rank(day[:9], AS_OF, TITLES)[0]
    assert nine["bulk"] is None and not any("일괄" in t for t in nine["tags"])


def test_top_person_share_splits_joint_filings():
    recs = [make_rec("a", owners=[officer("1", "Chief Financial Officer")], shares=3000, price=20.0),
            make_rec("b", owners=[officer("1", "Chief Financial Officer")], shares=1000, price=20.0),
            make_rec("j", owners=[director("2"), director("3")], shares=2000, price=20.0)]
    c = rank(recs, AS_OF, TITLES)[0]
    # CFO 80,000 / 전체 120,000 → 67% (공동 신고 40,000 은 두 사람에게 20,000씩)
    assert c["top_person"] == {"label": "재무이사(CFO)", "share": 67}
    [one] = profiles([make_rec("s", owners=[director("1")], shares=1000, price=20.0)], AS_OF, TITLES)
    assert one["top_person"] is None  # 한 사람뿐이면 비중 문장 없음


def test_same_person_chip_letters_only_for_repeat_solo_rows():
    recs = [make_rec("a1", owners=[director("1")], date="2026-09-30", shares=1000, price=20.0),
            make_rec("b1", owners=[director("2")], date="2026-09-29", shares=1000, price=20.0),
            make_rec("a2", owners=[director("1")], date="2026-09-28", shares=1000, price=20.0),
            make_rec("c1", owners=[director("3")], date="2026-09-27", shares=1000, price=20.0),
            make_rec("b2", owners=[director("2")], date="2026-09-26", shares=1000, price=20.0),
            make_rec("j", owners=[director("1"), director("3")], date="2026-09-25", shares=1000, price=20.0)]
    rows = rank(recs, AS_OF, TITLES)[0]["rows"]
    assert [(r["url"][-2:], r["same"]) for r in rows] == [
        ("a1", "A"), ("b1", "B"), ("a2", "A"), ("c1", None), ("b2", "B"), ("/j", None)]


# ---- 매도 목록 (2026-10-05): 매수 목록과 같은 규칙을 장내 매도(S)에 ----

def sells(n, value_each=20_000.0, issuer="900", ticker="EXM", **kw):
    """사람 n명이 각자 혼자 신고한 매도(저장될 때처럼 신고서당 한 줄)."""
    return [r for i in range(n) for r in sold(f"{issuer}-s{i}", [director(str(i))], issuer=issuer, ticker=ticker,
                                                shares=value_each / 20, price=20.0, **kw)]


def one(recs):
    [c] = profiles(recs, AS_OF, TITLES)
    return c


def test_sell_needs_three_people_each_10k():
    from form4.rank import sell_list
    assert one(sells(2))["sell_qualified"] is False
    c = one(sells(3))
    assert c["sell_qualified"] is True and c["sell_people"] == 3 and c["sell_total_usd"] == 60_000.0
    assert c["qualified"] is False  # 매수 목록과는 따로
    small = sells(2) + sold("tiny", [director("9")], shares=495, price=20.0)  # 9,900달러
    c = one(small)
    assert c["sell_qualified"] is False and c["sell_people"] == 2
    assert sell_list(profiles(small, AS_OF, TITLES)) == []


def test_sell_counts_people_only_not_entities_or_funds():
    recs = sells(2) + sold("e", [entity_director("E")], shares=10_000, price=20.0) + sold(
        "f", [director("8"), fund("F")], shares=1_000, price=20.0)
    c = one(recs)
    assert c["sell_people"] == 3 and c["sell_qualified"]  # 법인은 빠지고, 대주주와 함께 낸 이사 8은 셈
    assert one(sells(2) + sold("e", [entity_director("E")], shares=10_000, price=20.0))["sell_qualified"] is False


def test_sell_joint_filing_split_for_person_and_counted_once_in_total():
    joint = sold("j", [director("1"), director("2"), officer("3", "Chief Financial Officer")],
                 shares=1_500, price=20.0)  # 30,000달러 → 각자 10,000달러
    c = one(joint)
    assert c["sell_qualified"] and c["sell_people"] == 3 and c["sell_total_usd"] == 30_000.0
    smaller = sold("j", [director("1"), director("2"), director("3")], shares=1_200, price=20.0)  # 각자 8,000달러
    c = one(smaller)
    assert c["sell_qualified"] is False and c["sell_people"] == 0 and c["sell_total_usd"] == 0.0
    # 기준을 넘는 사람이 낀 공동 신고는 회사 합계에 한 번만
    recs = sells(2) + sold("k", [director("7"), director("8")], shares=2_000, price=20.0)
    c = one(recs)
    assert c["sell_people"] == 4 and c["sell_total_usd"] == 80_000.0


def test_sell_dates_tags_and_top():
    recs = (sold("a", [officer("1", "Chief Executive Officer")], date="2026-09-10", shares=1_000, price=20.0,
                 plan=True)
            + sold("b", [director("2")], date="2026-09-20", shares=2_000, price=20.0, exercise=True, offering=True)
            + sold("c", [director("3")], date="2026-09-25", shares=1_500, price=20.0, tax=True)
            + sold("d", [director("4")], date="2026-09-28", shares=10, price=20.0))  # 200달러 → 안 셈
    c = one(recs)
    assert (c["sell_first_date"], c["sell_last_date"]) == ("2026-09-10", "2026-09-25")
    assert c["sell_tags"] == ["대표이사 포함", "계획 매도 포함", "옵션 행사 후 매도 포함", "세금 납부용 매도 포함",
                              "공모·장외 매도 포함"]
    assert c["sell_top"]["value"] == 40_000.0 and c["sell_top"]["url"].endswith("/b")
    # 기존 매도 칸(모든 매도)은 그대로
    assert c["sale_people"] == 4 and c["sale_usd"] == 90_200.0 and len(c["sale_rows"]) == 4
    plain = one(sells(3))
    assert plain["sell_tags"] == [] and plain["sell_top"]["value"] == 20_000.0


def test_sell_ceo_and_plan_tags_only_from_counted_sellers():
    recs = sells(3) + sold("x", [officer("9", "Chief Executive Officer")], shares=10, price=20.0, plan=True,
                           exercise=True)
    assert one(recs)["sell_tags"] == []


def test_sell_bulk_tag_same_trade_date():
    day = [r for i in range(10) for r in sold(f"d{i}", [director(str(i))], date="2026-09-18",
                                              filed=f"2026-09-2{1 + i % 2}", shares=1_000, price=20.0)]
    c = one(day)
    assert "하루 10명 일괄 매도" in c["sell_tags"]
    assert not any("일괄" in t for t in one(day[:9])["sell_tags"])


def test_sell_without_sales_and_old_shape_rows():
    c = rank(buys(3), AS_OF, TITLES)[0]
    assert (c["sell_qualified"], c["sell_people"], c["sell_total_usd"], c["sell_tags"], c["sell_top"],
            c["sell_first_date"], c["sell_last_date"]) == (False, 0, 0.0, [], None, None, None)
    old = [{k: v for k, v in make_rec(f"o{i}", code="S", owners=[director(str(i))]).items() if k in store.SALE_KEYS}
           for i in range(3)]
    assert one(old)["sell_qualified"] is False  # 금액 없는 예전 모양 줄은 0달러


def test_sell_list_sorted_like_buy_list_and_slugs_unchanged():
    from form4.rank import sell_list
    recs = (buys(3, issuer="B", ticker="BUY")
            + sells(3, value_each=50_000, issuer="A", ticker="AAA")
            + sells(4, value_each=11_000, issuer="C", ticker="CCC")
            + sells(3, value_each=90_000, issuer="D", ticker="DDD")
            + sells(3, value_each=50_000, issuer="E", ticker="BUY"))  # 같은 종목 코드 → 뒤에 오는 쪽이 -cik
    ps = profiles(recs, AS_OF, TITLES)
    assert ps[0]["issuer_cik"] == "B" and ps[0]["slug"] == "BUY"  # 매수 목록이 먼저(주소 그대로)
    assert [c["issuer_cik"] for c in sell_list(ps)] == ["C", "D", "A", "E"]
    assert {c["issuer_cik"]: c["slug"] for c in ps}["E"] == "BUY-E"
    assert [c["issuer_cik"] for c in rank(recs, AS_OF, TITLES)] == ["B"]


def test_rows_keep_owner_ids_for_people_count():
    # 회사 표에서 같은 날·같은 가격 줄을 묶을 때 '임원·이사 N명'을 세려고 줄마다 신고자 번호를 둔다(화면에는 안 보임)
    recs = buys(2) + [make_rec("j", owners=[director("1"), director("7")], shares=1000, price=20.0)]
    rows = rank(recs, AS_OF, TITLES)[0]["rows"]
    assert sorted(map(tuple, (r["ciks"] for r in rows))) == [("0",), ("1",), ("1", "7")]
    c = one(sells(2) + sold("x", [director("5"), fund("9")], shares=1000, price=20.0))
    assert sorted(map(tuple, (r["ciks"] for r in c["sale_rows"]))) == [("0",), ("1",), ("5",)]
