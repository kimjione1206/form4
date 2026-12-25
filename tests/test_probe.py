import json
import random

from form4 import cli, probe
from helpers import form4_xml, make_rec, submission


def rng():
    return random.Random(1)


def test_pick_skips_flagged_and_old_filings_and_takes_biggest_first():
    recs = [
        make_rec("BIG", filed="2026-12-04", shares=1000, price=100),
        make_rec("SMALL", filed="2026-12-04", shares=10, price=10),
        make_rec("PLAN", filed="2026-12-04", shares=9999, price=100, plan=True),
        make_rec("OLD", filed="2026-10-01", shares=9999, price=100),
    ]
    picked = probe.pick(recs, rng(), top=1, extra=5)
    assert [p["accession"] for p in picked] == ["BIG", "SMALL"]


def test_pick_adds_values_of_all_lines_in_one_filing():
    recs = [make_rec("A", shares=10, price=10), make_rec("A", shares=10, price=10),
            make_rec("B", shares=15, price=10)]
    assert probe.pick(recs, rng(), top=1, extra=0)[0]["accession"] == "A"


def test_wide_hits_report_words_the_strict_check_missed():
    xml = form4_xml(txs=[{"code": "S", "date": "2026-12-01", "shares": 10, "price": 5, "after": 1,
                          "footnotes": ["F1"]}],
                    footnotes={"F1": "Sold under a pre-arranged trading plan adopted in May."})
    hits = probe.wide_hits(xml)
    assert hits == [{"kind": "plan", "code": "S", "word": "pre-arranged",
                     "text": "Sold under a pre-arranged trading plan adopted in May."}]


def test_wide_hits_ignore_notes_the_strict_check_already_caught_and_holding_notes():
    xml = form4_xml(txs=[{"code": "S", "date": "2026-12-01", "shares": 10, "price": 5, "after": 1,
                          "footnotes": ["F1"], "after_footnotes": ["F2"]}],
                    footnotes={"F1": "Sold pursuant to a Rule 10b5-1 trading plan.",
                               "F2": "Includes shares withheld for taxes in 2024."})
    assert probe.wide_hits(xml) == []


def test_wide_hits_only_look_at_buy_and_sell_lines():
    xml = form4_xml(txs=[{"code": "F", "date": "2026-12-01", "shares": 10, "price": 5, "after": 1,
                          "footnotes": ["F1"]}],
                    footnotes={"F1": "Shares withheld to satisfy tax liability."})
    assert probe.wide_hits(xml) == []


def test_wide_hits_look_for_purchases_that_were_not_market_choices():
    def buy(note, code="P"):
        return probe.wide_hits(form4_xml(txs=[{"code": code, "date": "2026-12-01", "shares": 10, "price": 5, "after": 1,
                                               "footnotes": ["F1"]}], footnotes={"F1": note}))
    assert [h["kind"] for h in buy("Shares bought directly from the Issuer.")] == ["offering"]
    assert [h["kind"] for h in buy("Acquired through payroll deductions.")] == ["drip"]
    assert [h["kind"] for h in buy("Purchased upon exercising an option.")] == ["drip"]
    assert buy("Sold shares received upon exercising an option.", code="S") == []  # 옵션 행사 뒤 매도는 따로 표시한다


class FakeSec:
    def __init__(self, pages):
        self.pages = pages

    def get_text(self, url):
        return self.pages.get(url)


def test_run_fetches_each_picked_filing_and_counts_failures():
    good = make_rec("0000000900-26-000001", issuer="900", ticker="EXM")
    gone = make_rec("0000000900-26-000002", issuer="900", ticker="EXM")
    xml = form4_xml(txs=[{"code": "P", "date": "2026-09-30", "shares": 10, "price": 5, "after": 1,
                          "footnotes": ["F1"]}],
                    footnotes={"F1": "Bought by automatic reinvestment of fund distributions."})
    client = FakeSec({probe.submission_url("900", good["accession"]): submission(xml)})
    report = probe.run([good, gone], client, rng())
    assert report["checked"] == 1
    assert report["failed"] == [gone["accession"]]
    assert report["hits"][0]["kind"] == "drip"
    assert report["hits"][0]["ticker"] == "EXM"
    assert report["hits"][0]["url"] == good["url"]


def test_cli_probe_notes_prints_report(tmp_path, monkeypatch, capsys):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "transactions.jsonl").write_text("")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["probe-notes"]) == 0
    assert json.loads(capsys.readouterr().out) == {"checked": 0, "failed": [], "hits": []}
