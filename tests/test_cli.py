import json
from datetime import date, datetime, timezone

import httpx
import pytest

from form4 import cli
from form4.sec import SecError, index_url, listing_url
from helpers import form4_xml, submission

NOW = datetime(2026, 10, 3, 21, 7, tzinfo=timezone.utc)  # 한국 10/4 06:07


def test_latest_complete_date_is_previous_us_day():
    assert cli.latest_complete_date(NOW) == date(2026, 10, 2)


def test_business_days_skip_weekend():
    assert cli.business_days(date(2026, 10, 2), date(2026, 10, 5)) == [date(2026, 10, 2), date(2026, 10, 5)]


class FakeSec:
    def __init__(self, pages):
        self.pages = pages

    def get_text(self, url):
        return self.pages.get(url)


def idx_line(name, cik, day, path):
    """SEC company 일일 색인 한 줄(글자 폭 칸)."""
    return f"{name:<62}{'4':<17}{cik:<12}{day:%Y%m%d}    {path}"


def site_pages(day=date(2026, 10, 2), bad=0, n=3):
    lines = ["Company Name                                                  Form Type   CIK",
             "-" * 140]
    pages = {}
    for i in range(n):
        acc = f"0000000900-26-{i:06d}"
        path = f"edgar/data/900/{acc}.txt"
        lines.append(idx_line("EXAMPLE CORP", "900", day, path))
        xml = form4_xml(issuer_cik="900", ticker="EXM",
                        owners=[{"cik": str(10 + i), "director": True}],
                        txs=[{"code": "P", "date": "2026-09-30", "shares": 1000, "price": 20, "after": 2000}])
        pages["https://www.sec.gov/Archives/" + path] = submission(xml) if i >= bad else "broken"
    pages[index_url(day)] = "\n".join(lines)
    pages["https://data.sec.gov/submissions/CIK0000000900.json"] = json.dumps({"sicDescription": "Retail"})
    return pages


def fx():
    return httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={"date": "2026-10-02", "rates": {"KRW": 1400.0}})))


def seed(data):
    data.mkdir()
    (data / "state.json").write_text('{"last_date": null, "fx": null}')
    (data / "titles.json").write_text("{}")
    (data / "companies.json").write_text("{}")


def test_daily_end_to_end(tmp_path):
    data, dist = tmp_path / "data", tmp_path / "dist"
    seed(data)
    cli.run([date(2026, 10, 2)], date(2026, 10, 2), NOW, FakeSec(site_pages()), fx(), data, dist, log=lambda m: None)
    home = (dist / "index.html").read_text()
    assert "EXAMPLE CORP" in home and "조건 충족 1곳" in home
    assert (dist / "c" / "EXM" / "index.html").exists()
    state = json.loads((data / "state.json").read_text())
    assert state["last_date"] == "2026-10-02" and state["fx"]["rate"] == 1400.0
    assert json.loads((data / "todo.json").read_text())["companies"][0]["cik"] == "900"
    assert json.loads((data / "companies.json").read_text())["900"]["sic_description"] == "Retail"
    assert len((data / "transactions.jsonl").read_text().splitlines()) == 3


def test_too_many_failures_abort(tmp_path):
    data, dist = tmp_path / "data", tmp_path / "dist"
    seed(data)
    with pytest.raises(RuntimeError, match="실패"):
        cli.run([date(2026, 10, 2)], date(2026, 10, 2), NOW, FakeSec(site_pages(bad=1)), fx(), data, dist,
                log=lambda m: None)
    assert not dist.exists()


def test_holiday_index_missing(tmp_path):
    data, dist = tmp_path / "data", tmp_path / "dist"
    seed(data)
    cli.run([date(2026, 11, 26)], date(2026, 11, 26), NOW, FakeSec({}), fx(), data, dist, log=lambda m: None)
    assert "새로 들어온 신고가 없어요" in (dist / "index.html").read_text()
    assert "(미국 주말·휴일)" in (dist / "index.html").read_text()


def test_us_federal_holidays_2026():
    h = cli.us_federal_holidays(2026)
    assert {date(2026, 7, 3), date(2026, 11, 26), date(2026, 12, 25)} <= h
    assert date(2026, 7, 4) not in h  # 토요일 → 금요일에 쉼
    assert len(h) == 11


def test_new_year_on_saturday_observed_previous_december():
    assert date(2021, 12, 31) in cli.us_federal_holidays(2021)
    assert date(2021, 12, 31) not in cli.us_federal_holidays(2022)


def test_collect_holiday_without_index_continues():
    assert cli.collect([date(2026, 11, 26)], FakeSec({}), log=lambda m: None) == ([], [], 0)


class RecordingSec(FakeSec):
    def __init__(self, pages):
        super().__init__(pages)
        self.calls = []

    def get_text(self, url):
        self.calls.append(url)
        return super().get_text(url)


def test_collect_skips_holiday_without_requesting_index():
    sec = RecordingSec({})  # SEC는 없는 색인에 404가 아니라 403을 준다 → 휴일은 아예 요청하지 않는다
    assert cli.collect([date(2026, 9, 7)], sec, log=lambda m: None) == ([], [], 0)
    assert sec.calls == []


def test_collect_weekday_without_index_raises():
    with pytest.raises(RuntimeError, match="일일 색인 없음"):
        cli.collect([date(2026, 10, 2)], FakeSec({}), log=lambda m: None)


def listing(**days):
    """SEC 일일 색인 폴더 목록. 예: listing(d20261223="company master")"""
    return json.dumps({"directory": {"item": [
        {"name": f"{kind}.{day[1:]}.idx"} for day, kinds in days.items() for kind in kinds.split()]}})


XMAS = date(2026, 12, 24)  # 목요일. 공휴일 표에는 없지만 대통령 명령으로 SEC가 쉬어 색인이 없는 날


def test_sec_closure_outside_holiday_table_is_skipped(tmp_path):
    data, dist = tmp_path / "data", tmp_path / "dist"
    seed(data)
    pages = site_pages(day=date(2026, 12, 28))
    pages[listing_url(XMAS)] = listing(d20261223="company master", d20261224="index", d20261228="company master")
    sec, logs = RecordingSec(pages), []
    cli.run([XMAS, date(2026, 12, 25), date(2026, 12, 28)], date(2026, 12, 28), NOW, sec, fx(), data, dist,
            log=logs.append)
    assert "2026-12-24: SEC가 쉰 날(색인 없음), 건너뜀" in logs
    assert index_url(XMAS) not in sec.calls  # 없는 색인은 요청하지 않는다
    assert json.loads((data / "state.json").read_text())["last_date"] == "2026-12-28"
    assert "미국 12/28 접수분까지" in (dist / "index.html").read_text()


def test_index_not_posted_yet_keeps_previous_day_and_retries_later(tmp_path):
    data, dist = tmp_path / "data", tmp_path / "dist"
    seed(data)
    (data / "state.json").write_text('{"last_date": "2026-12-23", "fx": null}')
    sec = FakeSec({listing_url(XMAS): listing(d20261222="company", d20261223="company")})
    # 12/27(일)에 돌아도 뒤 날짜 색인이 없으니 쉰 날인지 늦는 날인지 모른다 → 12/23까지만 반영하고 다음에 다시 본다
    cli.run([XMAS, date(2026, 12, 25)], date(2026, 12, 26), NOW, sec, fx(), data, dist, log=lambda m: None)
    assert json.loads((data / "state.json").read_text())["last_date"] == "2026-12-23"
    home = (dist / "index.html").read_text()
    assert "미국 12/23 접수분까지" in home and "새로 들어온 신고가 없어요" in home


def test_posted_days_before_a_missing_one_are_still_collected(tmp_path):
    data, dist = tmp_path / "data", tmp_path / "dist"
    seed(data)
    pages = site_pages(day=date(2026, 12, 23))
    pages[listing_url(XMAS)] = listing(d20261223="company")
    logs = []
    cli.run([date(2026, 12, 23), XMAS], XMAS, NOW, FakeSec(pages), fx(), data, dist, log=logs.append)
    assert "2026-12-23: 신고서 3건, 건너뜀 0건" in logs
    assert json.loads((data / "state.json").read_text())["last_date"] == "2026-12-23"


def test_no_new_index_for_three_business_days_raises():
    days = [date(2026, 12, 28), date(2026, 12, 29), date(2026, 12, 30)]
    sec = FakeSec({listing_url(XMAS): listing(d20261223="company")})
    assert cli.posted_dates(days[:2], days[1], sec, log=lambda m: None) == ([], date(2026, 12, 27))
    with pytest.raises(RuntimeError, match="2026-12-28부터 영업일 3일째"):
        cli.posted_dates(days, days[2], sec, log=lambda m: None)


def test_changed_index_kind_raises_with_what_sec_has():
    sec = FakeSec({listing_url(XMAS): listing(d20261228="form master", d20261229="company form")})
    with pytest.raises(RuntimeError, match="2026-12-28: company 색인이 없고 SEC 폴더에는 form, master"):
        cli.posted_dates([date(2026, 12, 28)], date(2026, 12, 28), sec, log=lambda m: None)


def test_unreadable_listing_falls_back_to_requesting_the_index():
    days = [date(2026, 10, 2)]
    for sec in (FakeSec({}), FakeSec({listing_url(days[0]): "<html>"}), FlakySec({}, listing_url(days[0]))):
        assert cli.posted_dates(days, days[0], sec, log=lambda m: None) == (days, days[0])


def test_listing_is_not_requested_on_weekends_and_holidays():
    sec = RecordingSec({})
    assert cli.posted_dates([], date(2026, 12, 26), sec, log=lambda m: None) == ([], date(2026, 12, 26))
    assert cli.posted_dates([date(2026, 12, 25)], date(2026, 12, 25), sec, log=lambda m: None) == (
        [date(2026, 12, 25)], date(2026, 12, 25))
    assert sec.calls == []


def test_check_tables_exit_code(tmp_path, monkeypatch):
    data = tmp_path / "data"
    seed(data)
    monkeypatch.chdir(tmp_path)
    assert cli.main(["check-tables"]) == 0
    (data / "titles.json").write_text('{"X": "추천 부사장"}')
    assert cli.main(["check-tables"]) == 1
    (data / "titles.json").write_text("{}")
    (data / "korean_names.json").write_text('{"NVDA": "엔비디아"}')
    assert cli.main(["check-tables"]) == 0
    (data / "korean_names.json").write_text('{"NVDA": "엔비디아 3"}')
    assert cli.main(["check-tables"]) == 1


class FlakySec(FakeSec):
    def __init__(self, pages, fail_url):
        super().__init__(pages)
        self.fail_url = fail_url

    def get_text(self, url):
        if url == self.fail_url:
            raise SecError(f"503 {url}")
        return super().get_text(url)


def test_one_filing_download_error_is_skipped(tmp_path):
    data, dist = tmp_path / "data", tmp_path / "dist"
    seed(data)
    sec = FlakySec(site_pages(n=21), "https://www.sec.gov/Archives/edgar/data/900/0000000900-26-000020.txt")
    cli.run([date(2026, 10, 2)], date(2026, 10, 2), NOW, sec, fx(), data, dist, log=lambda m: None)
    assert "0000000900-26-000020" in (data / "skipped.log").read_text()
    assert (dist / "index.html").exists()


def test_last_date_follows_collected_dates_not_as_of(tmp_path):
    data, dist = tmp_path / "data", tmp_path / "dist"
    seed(data)
    sec = FakeSec(site_pages(day=date(2026, 9, 1), n=0))
    cli.run([date(2026, 9, 1)], date(2026, 10, 2), NOW, sec, fx(), data, dist, log=lambda m: None)
    assert json.loads((data / "state.json").read_text())["last_date"] == "2026-09-01"


def test_daily_dates_caps_catch_up_to_oldest_five():
    dates, as_of = cli.daily_dates(date(2026, 9, 18), date(2026, 10, 2))  # 영업일 10일 밀림
    assert dates == [date(2026, 9, 21), date(2026, 9, 22), date(2026, 9, 23),
                     date(2026, 9, 24), date(2026, 9, 25)]
    assert as_of == date(2026, 9, 25)


def test_daily_dates_without_last_date():
    assert cli.daily_dates(None, date(2026, 10, 2)) == ([date(2026, 10, 2)], date(2026, 10, 2))


def test_pages_for_companies_outside_the_list_without_extra_sec_requests(tmp_path):
    data, dist = tmp_path / "data", tmp_path / "dist"
    seed(data)
    pages = site_pages()
    day, acc = date(2026, 10, 2), "0000000901-26-000001"
    path = f"edgar/data/901/{acc}.txt"
    pages[index_url(day)] += "\n" + idx_line("ONE BUYER CO", "901", day, path)
    pages["https://www.sec.gov/Archives/" + path] = submission(form4_xml(
        issuer_cik="901", ticker="ONE", owners=[{"cik": "77", "director": True}],
        txs=[{"code": "P", "date": "2026-09-30", "shares": 100, "price": 20, "after": 500}]))
    sec = RecordingSec(pages)
    cli.run([day], day, NOW, sec, fx(), data, dist, log=lambda m: None)
    assert "조건 충족 1곳" in (dist / "index.html").read_text()
    assert "이 회사는 매수 조건 목록(" in (dist / "c" / "ONE" / "index.html").read_text()
    assert [e["t"] for e in json.loads((dist / "search.json").read_text())] == ["EXM", "ONE"]
    assert not any("CIK0000000901" in u for u in sec.calls)  # 목록 밖 회사는 SEC 회사 정보를 받지 않음
    assert "901" not in json.loads((data / "companies.json").read_text())
    assert [p["ticker"] for p in json.loads((data / "ranking_prev.json").read_text())] == ["EXM"]


def test_daily_uses_korean_names_beacon_token_and_as_of(tmp_path, monkeypatch):
    data, dist = tmp_path / "data", tmp_path / "dist"
    seed(data)
    (data / "korean_names.json").write_text('{"EXM": "예시전자"}')
    monkeypatch.setenv("FORM4_BEACON_TOKEN", "tok123")
    cli.run([date(2026, 10, 2)], date(2026, 10, 2), NOW, FakeSec(site_pages()), fx(), data, dist, log=lambda m: None)
    detail = (dist / "c" / "EXM" / "index.html").read_text()
    assert "<title>예시전자(EXM) 임원 매수·매도 기록" in detail
    assert """data-cf-beacon='{"token": "tok123"}'""" in detail
    assert "<lastmod>2026-10-02</lastmod>" in (dist / "sitemap.xml").read_text()
    assert json.loads((data / "todo.json").read_text())["names"] == []
    assert json.loads((data / "korean_names.json").read_text()) == {"EXM": "예시전자"}  # 읽기만 한다


def test_daily_without_beacon_token(tmp_path, monkeypatch):
    data, dist = tmp_path / "data", tmp_path / "dist"
    seed(data)
    monkeypatch.delenv("FORM4_BEACON_TOKEN", raising=False)
    cli.run([date(2026, 10, 2)], date(2026, 10, 2), NOW, FakeSec(site_pages()), fx(), data, dist, log=lambda m: None)
    assert "cloudflareinsights" not in (dist / "index.html").read_text()
    assert json.loads((data / "todo.json").read_text())["names"] == [{"t": "EXM", "n": "EXAMPLE CORP"}]


def test_check_tables_checks_industries(tmp_path, monkeypatch):
    data = tmp_path / "data"
    seed(data)
    monkeypatch.chdir(tmp_path)
    (data / "industries.json").write_text('{"Retail": "소매"}')
    assert cli.main(["check-tables"]) == 0
    (data / "industries.json").write_text('{"Retail": "소매 3"}')
    assert cli.main(["check-tables"]) == 1


def test_daily_uses_industries_table(tmp_path):
    data, dist = tmp_path / "data", tmp_path / "dist"
    seed(data)
    cli.run([date(2026, 10, 2)], date(2026, 10, 2), NOW, FakeSec(site_pages()), fx(), data, dist, log=lambda m: None)
    assert json.loads((data / "todo.json").read_text())["industries"] == ["Retail"]
    (data / "industries.json").write_text('{"Retail": "소매업"}')
    cli.run([date(2026, 10, 2)], date(2026, 10, 2), NOW, FakeSec(site_pages()), fx(), data, dist, log=lambda m: None)
    assert "소매업" in (dist / "index.html").read_text()
    assert json.loads((data / "todo.json").read_text())["industries"] == []
    assert json.loads((data / "industries.json").read_text()) == {"Retail": "소매업"}  # 읽기만 한다


def test_daily_sell_list_info_todo_and_prev_snapshot(tmp_path):
    data, dist = tmp_path / "data", tmp_path / "dist"
    seed(data)
    pages = site_pages()
    day = date(2026, 10, 2)
    for i in range(3):  # 902 회사: 이사 3명이 각자 2만 달러 장내 매도 → 매도 목록에만 오른다
        acc, path = f"0000000902-26-{i:06d}", f"edgar/data/902/0000000902-26-{i:06d}.txt"
        pages[index_url(day)] += "\n" + idx_line("SELLER CO", "902", day, path)
        pages["https://www.sec.gov/Archives/" + path] = submission(form4_xml(
            issuer_cik="902", ticker="SEL", owners=[{"cik": str(80 + i), "director": True}],
            txs=[{"code": "S", "date": "2026-09-30", "shares": 1000, "price": 20, "after": 500}]))
    pages["https://data.sec.gov/submissions/CIK0000000902.json"] = json.dumps({"sicDescription": "Banks"})
    cli.run([day], day, NOW, FakeSec(pages), fx(), data, dist, log=lambda m: None)
    assert json.loads((data / "companies.json").read_text())["902"]["sic_description"] == "Banks"
    assert [c["cik"] for c in json.loads((data / "todo.json").read_text())["companies"]] == ["900", "902"]
    assert [p["ticker"] for p in json.loads((data / "ranking_prev_sell.json").read_text())] == ["SEL"]
    assert [p["ticker"] for p in json.loads((data / "ranking_prev.json").read_text())] == ["EXM"]
    sell = (dist / "sell" / "index.html").read_text()
    assert 'href="/c/SEL/"' in sell and "매수 목록 (1곳)" in sell and "매도 목록 (1곳)" in sell
    assert "오늘 새로 오르거나 빠진 곳은 없어요." in sell and "+0" not in sell  # 처음 실행(이전 목록 없음)에는 '새로' 없음
    assert "매도 목록 (1곳)" in (dist / "index.html").read_text()
    (data / "ranking_prev_sell.json").write_text("[]")
    (data / "ranking_base.json").unlink()
    cli.run([day], day, NOW, FakeSec(pages), fx(), data, dist, log=lambda m: None)
    assert "EXAMPLE CORP — 임원·이사 3명 장내 매도 (거래 9/30~9/30)" in (dist / "sell" / "index.html").read_text()


def test_rerun_for_the_same_day_keeps_what_was_new(tmp_path):
    data, dist, day = tmp_path / "data", tmp_path / "dist", date(2026, 10, 2)
    seed(data)
    (data / "ranking_prev.json").write_text("[]")  # 어제 목록은 비어 있었다
    cli.run([day], day, NOW, FakeSec(site_pages()), fx(), data, dist, log=lambda m: None)
    first = (dist / "index.html").read_text()
    assert "EXAMPLE CORP — 임원·이사 3명 장내 매수" in first and "새로 들어온 신고가 없어요" not in first
    cli.run([], day, NOW, FakeSec({}), fx(), data, dist, log=lambda m: None)  # 같은 기준일로 다시 돌림
    assert (dist / "index.html").read_text() == first
    cli.run([], date(2026, 10, 3), NOW, FakeSec({}), fx(), data, dist, log=lambda m: None)  # 다음 날(토요일)
    home = (dist / "index.html").read_text()
    assert "오늘 새로 오르거나 빠진 곳은 없어요." in home and "새로 들어온 신고가 없어요" in home


def test_company_page_kept_after_trades_leave_the_window(tmp_path):
    data, dist = tmp_path / "data", tmp_path / "dist"
    seed(data)
    cli.run([date(2026, 10, 2)], date(2026, 10, 2), NOW, FakeSec(site_pages()), fx(), data, dist, log=lambda m: None)
    assert json.loads((data / "past_pages.json").read_text()) == {
        "EXM": {"t": "EXM", "n": "EXAMPLE CORP", "cik": "900", "last": "2026-09-30"}}
    # 60일이 지나 거래 줄이 다 빠져도 회사 페이지 주소는 '거래 없음' 페이지로 남는다
    cli.run([], date(2026, 12, 31), NOW, FakeSec({}), fx(), data, dist, log=lambda m: None)
    assert (data / "transactions.jsonl").read_text() == ""
    page = (dist / "c" / "EXM" / "index.html").read_text()
    assert "장내 매수·매도 신고가 없어요" in page and "2026년 9월 30일" in page
    assert "/c/EXM/" in (dist / "sitemap.xml").read_text()
    assert json.loads((data / "past_pages.json").read_text())["EXM"]["last"] == "2026-09-30"


def test_old_company_address_redirects_to_the_current_one(tmp_path):
    data, dist = tmp_path / "data", tmp_path / "dist"
    seed(data)
    (data / "past_pages.json").write_text(json.dumps(
        {"NYSEEXM": {"t": "NYSE: EXM", "n": "EXAMPLE CORP", "cik": "900", "last": "2026-09-01"}}))
    cli.run([date(2026, 10, 2)], date(2026, 10, 2), NOW, FakeSec(site_pages()), fx(), data, dist, log=lambda m: None)
    assert "/c/NYSEEXM/ /c/EXM/ 302" in (dist / "_redirects").read_text()
    assert not (dist / "c" / "NYSEEXM").exists()


def test_daily_saves_finished_week_and_renders_it(tmp_path):
    data, dist = tmp_path / "data", tmp_path / "dist"
    seed(data)
    # 2026-10-02 는 금요일: 그 주(9/28~10/2)가 끝났으니 주간 정리를 저장한다(신고 접수일 10/2)
    cli.run([date(2026, 10, 2)], date(2026, 10, 2), NOW, FakeSec(site_pages()), fx(), data, dist, log=lambda m: None)
    w = json.loads((data / "weeks" / "2026-W40.json").read_text())
    assert w["buy_count"] == 1 and w["buys"][0]["s"] == "EXM" and w["buys"][0]["people"] == 3
    assert (dist / "week" / "2026-40" / "index.html").exists()
    assert "/week/2026-40/" in (dist / "feed.xml").read_text()
