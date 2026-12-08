import json
from datetime import date

from form4 import weekly
from helpers import director, make_rec, officer

TITLES = {"Chief Financial Officer": "재무이사(CFO)"}


def test_completed_weeks_end_on_friday_and_go_back_four_weeks():
    assert weekly.completed_weeks(date(2026, 12, 4)) == [date(2026, 11, 30), date(2026, 11, 23),
                                                         date(2026, 11, 16), date(2026, 11, 9)]
    assert weekly.completed_weeks(date(2026, 12, 3))[0] == date(2026, 11, 23)  # 이번 주는 아직 안 끝남


def test_snapshot_counts_filings_received_in_the_week():
    recs = [
        # 이번 주(11/30~12/4)에 접수된 매수: A사 2명, 거래일은 지난주여도 접수일 기준
        make_rec("a1", issuer="1", ticker="AAA", name="A CO", owners=[director("11")], date="2026-11-27",
                 filed="2026-11-30", shares=1000, price=50.0),
        make_rec("a2", issuer="1", ticker="AAA", name="A CO", owners=[officer("12", "Chief Financial Officer")],
                 date="2026-12-02", filed="2026-12-03", shares=100, price=50.0),
        # B사 1명 매수(더 큰 금액)
        make_rec("b1", issuer="2", ticker="BBB", name="B CO", owners=[director("21")], date="2026-12-01",
                 filed="2026-12-02", shares=10_000, price=10.0),
        # C사 매도 1건(매도는 저장할 때 신고서당 한 줄, value 가 있음)
        {**make_rec("c1", issuer="3", ticker="CCC", name="C CO", owners=[director("31")], code="S",
                    date="2026-12-01", filed="2026-12-02"), "value": 30_000.0},
        # 지난주 접수분과 다음 주 접수분은 빠진다
        make_rec("old", issuer="4", ticker="DDD", name="D CO", owners=[director("41")], date="2026-11-25",
                 filed="2026-11-27"),
        make_rec("new", issuer="5", ticker="EEE", name="E CO", owners=[director("51")], date="2026-12-04",
                 filed="2026-12-07"),
    ]
    snap = weekly.snapshot(recs, date(2026, 11, 30), TITLES, 1400.0, {"1": "AAA", "2": "BBB"})
    assert snap["week"] == "2026-W49" and snap["start"] == "2026-11-30" and snap["end"] == "2026-12-04"
    assert snap["fx"] == 1400.0
    assert snap["buy_count"] == 2 and snap["sell_count"] == 1
    # 인원 많은 순, 같으면 금액 큰 순
    assert snap["buys"] == [
        {"t": "AAA", "n": "A CO", "s": "AAA", "people": 2, "usd": 55_000.0},
        {"t": "BBB", "n": "B CO", "s": "BBB", "people": 1, "usd": 100_000.0}]
    assert snap["sells"] == [{"t": "CCC", "n": "C CO", "s": "CCC", "people": 1, "usd": 30_000.0}]


def test_update_writes_missing_weeks_once_and_never_overwrites(tmp_path):
    recs = [make_rec("a1", owners=[director("11")], date="2026-12-01", filed="2026-12-02")]
    weeks = weekly.update(tmp_path, recs, date(2026, 12, 4), {}, 1400.0, {})
    assert [w["week"] for w in weeks] == ["2026-W49", "2026-W48", "2026-W47", "2026-W46"]  # 최신 주가 먼저
    path = tmp_path / "2026-W49.json"
    assert json.loads(path.read_text())["buy_count"] == 1
    # 다음 날 다시 돌려도(데이터가 바뀌어도) 이미 만든 주는 그대로
    weeks = weekly.update(tmp_path, [], date(2026, 12, 7), {}, 1300.0, {})
    assert json.loads(path.read_text())["buy_count"] == 1 and json.loads(path.read_text())["fx"] == 1400.0
    # 4주보다 오래된 주도 저장해 둔 것은 계속 보인다
    old = {"week": "2026-W40", "start": "2026-09-28", "end": "2026-10-02", "fx": 1400.0,
           "buy_count": 0, "sell_count": 0, "buys": [], "sells": []}
    (tmp_path / "2026-W40.json").write_text(json.dumps(old))
    assert weekly.update(tmp_path, [], date(2026, 12, 7), {}, 1300.0, {})[-1]["week"] == "2026-W40"


def test_week_label():
    assert weekly.label({"start": "2026-11-30", "end": "2026-12-04"}) == "2026년 11월 30일 ~ 12월 4일"
    assert weekly.label({"start": "2026-12-28", "end": "2027-01-01"}) == "2026년 12월 28일 ~ 2027년 1월 1일"
    assert weekly.slug({"week": "2026-W49"}) == "2026-49"
