"""매달 한 번 각주 점검: 표시(계획·공모·배당 재투자·세금)가 하나도 안 붙은 매수·매도 신고서를 표본으로 뽑아
넓은 그물로 각주를 다시 본다. 걸린 문장이 정말 놓친 것인지는 루틴(Claude)이 읽고 판단한다."""

import random
import re
import xml.etree.ElementTree as ET
from datetime import date, timedelta

from form4.parse import DRIP_RE, OFFERING_RE, PLAN_RE, TAX_RE, _tx_note_ids, extract_xml
from form4.sec import SecError

FLAGS = ("plan", "offering", "drip", "tax")
STRICT = {"plan": PLAN_RE, "offering": OFFERING_RE, "drip": DRIP_RE, "tax": TAX_RE}
WIDE = {
    "plan": re.compile(r"trading (plan|arrangement)|rule\s*10b|pre-?arranged|pursuant to a (written )?plan"
                       r"|sales? plan", re.I),
    "offering": re.compile(r"offering|placement|underwrit|subscri|private|negotiated|from the (issuer|company)", re.I),
    "drip": re.compile(r"reinvest|payroll|401|employee.{0,20}(plan|program)|exercis\w*.{0,30}option", re.I),
    "tax": re.compile(r"withh[oe]ld|tax (obligation|liabilit)|satisf\w*.{0,40}tax", re.I),
}
TOP, EXTRA, DAYS = 30, 30, 30  # 금액 큰 순 30건 + 나머지에서 무작위 30건, 최근 30일 접수분


def _value(r: dict) -> float:
    return r.get("value") or (r.get("shares") or 0) * (r.get("price") or 0)


def pick(records: list[dict], rng: random.Random, top: int = TOP, extra: int = EXTRA) -> list[dict]:
    if not records:
        return []
    since = (date.fromisoformat(max(r["filed"] for r in records)) - timedelta(days=DAYS)).isoformat()
    filings = {}
    for r in records:
        if r["filed"] < since:
            continue
        f = filings.setdefault(r["accession"], {"accession": r["accession"], "issuer_cik": r["issuer_cik"],
                                                "ticker": r["ticker"], "url": r["url"], "usd": 0.0,
                                                "flagged": False})
        f["usd"] += _value(r)
        f["flagged"] |= any(r.get(k) for k in FLAGS)
    plain = sorted((f for f in filings.values() if not f["flagged"]), key=lambda f: -f["usd"])
    rest = plain[top:]
    return plain[:top] + rng.sample(rest, min(extra, len(rest)))


def submission_url(issuer_cik: str, accession: str) -> str:
    return (f"https://www.sec.gov/Archives/edgar/data/{int(issuer_cik)}/"
            f"{accession.replace('-', '')}/{accession}.txt")


def wide_hits(xml_text: str) -> list[dict]:
    """매수·매도 줄에 붙은 각주 중, 넓은 그물에는 걸리고 지금 낱말 찾기에는 안 걸린 것."""
    root = ET.fromstring(xml_text)
    notes = {fn.get("id"): " ".join("".join(fn.itertext()).split()) for fn in root.findall("footnotes/footnote")}
    hits = []
    for tx in root.findall("nonDerivativeTable/nonDerivativeTransaction"):
        code = (tx.findtext("transactionCoding/transactionCode") or "").strip()
        if code not in ("P", "S"):
            continue
        text = " ".join(notes.get(i, "") for i in sorted(_tx_note_ids(tx))).strip()
        for kind, wide in WIDE.items():
            if kind == "drip" and code == "S":  # 옵션 행사 뒤 매도는 parse 가 따로 표시한다
                continue
            m = wide.search(text)
            if m and not STRICT[kind].search(text):
                hits.append({"kind": kind, "code": code, "word": m.group(0), "text": text[:600]})
    return hits


def run(records: list[dict], client, rng: random.Random) -> dict:
    checked, failed, hits = 0, [], []
    for f in pick(records, rng):
        try:
            sub = client.get_text(submission_url(f["issuer_cik"], f["accession"]))
            if sub is None:
                raise ValueError("신고서 404")
            found = wide_hits(extract_xml(sub))
        except (ValueError, ET.ParseError, SecError):
            failed.append(f["accession"])
            continue
        checked += 1
        hits += [{"accession": f["accession"], "ticker": f["ticker"], "url": f["url"], **h} for h in found]
    return {"checked": checked, "failed": failed, "hits": hits}
