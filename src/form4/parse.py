"""Form 4 신고서 XML → 거래 줄(P·S만). 신고자 이름은 저장하지 않는다."""

import re
import xml.etree.ElementTree as ET
from datetime import date

# 시장 밖 거래: 공모·사모 등 증자로 사거나 판 것과, 회사·다른 주주·가족·신탁과 따로 맺은 거래
OFFERING_RE = re.compile(
    r"public offering|private placement|directed share|underwrit|registered direct|\bIPO\b|\boffering\b"
    r"|capital increase|subscription agreement|(securities|stock|share) purchase agreement"
    r"|privately[- ]negotiated (transaction|purchase|sale)|private (sale|purchase|transaction)|promissory note", re.I
)
# 공모 이야기지만 이번 거래가 공모라는 뜻은 아닌 말: 상장 전에 산 주식, 공모 때 맺은 매도 제한 약속(lock-up)
NOT_OFFERING_RE = re.compile(r"\bprior to [^.]{0,40}\b(offering|IPO)\b|\block-?up\b[^.]*", re.I)
WARRANT_RE = re.compile(r"\bwarrants?\b", re.I)  # 워런트와 묶어 산 주식은 회사에서 받은 것(판 것은 워런트 자체일 수 있어 안 본다)
# 본인이 때를 골라 산 게 아닌 매수: 배당 재투자, 직원 주식 매수 제도(ESPP)·퇴직연금(401(k)), 스톡옵션 행사를 P로 적은 것
DRIP_RE = re.compile(
    r"reinvest\w*\s+(of\s+)?(the\s+)?dividends?|dividends?\s+reinvest\w*|\bDRIP\b|dividend equivalent"
    r"|\bESPP\b|employee (stock|share) purchase plan|401\s?\(k\)|exercise of ([\w-]+ ){0,3}options?", re.I
)
PLAN_RE = re.compile(r"10b-?5|pre-?arranged", re.I)  # 10b5-1 계획. 신고서에 "10b-5 plan"·"pre-arranged trading plan"으로도 적힌다
# 주식 보상(RSU 등)을 받을 때 생긴 세금을 내려고 판 매도(sell-to-cover). 예: "sold to satisfy ... tax withholding obligations",
# "sold to cover taxes ... upon the vesting of restricted stock units"
TAX_RE = re.compile(r"tax(es)?\s+withholding|withholding\s+tax|sell[- ]to[- ]cover"
                    r"|\b(cover|satisf\w+|pay)\b[^.]{0,80}\btax\w*\b[^.]{0,120}\b(vest|settle|release)", re.I)
RSU_RE = re.compile(r"restricted\s+stock\s+unit", re.I)
# 신고자 이름에 이 단어가 있으면 사람이 아닌 법인(펀드·회사)으로 본다. 이름 자체는 저장하지 않는다.
ENTITY_RE = re.compile(
    r"(?<![A-Z0-9])(?:LLC|L\.L\.C\.|LP|L\.P\.|FUNDS?|PARTNERS|PARTNERSHIP|TRUST|HOLDINGS|CAPITAL"
    r"|INC\.?|CORP|CORPORATION|LTD|LIMITED|MANAGEMENT|GROUP|VENTURES|ADVISORS|ADVISERS"
    r"|ASSOCIATES|LLLP|PLC|AG|SA|GMBH)(?![A-Z0-9])", re.I
)


def extract_xml(submission_text: str) -> str:
    start = submission_text.find("<XML>")
    end = submission_text.find("</XML>", start)
    if start < 0 or end < 0:
        raise ValueError("신고서에 <XML> 블록이 없음")
    return submission_text[start + len("<XML>"):end].strip()


def filing_url(issuer_cik: str, accession: str) -> str:
    return (
        f"https://www.sec.gov/Archives/edgar/data/{int(issuer_cik)}/"
        f"{accession.replace('-', '')}/{accession}-index.htm"
    )


def _t(el, path: str) -> str:
    if el is None:
        return ""
    found = el.find(path)
    return (found.text or "").strip() if found is not None else ""


def _b(el, path: str) -> bool:
    return _t(el, path).lower() in ("1", "true")


def _f(el, path: str) -> float | None:
    try:
        return float(_t(el, path))
    except ValueError:
        return None


def _cik(text: str) -> str:
    return str(int(text)) if text.isdigit() else text


def _tx_note_ids(tx) -> set[str]:
    """이번 거래(증권 종류·날짜·코드·수량·가격)에 붙은 각주만 본다. 보유 수량 각주는 과거 취득분 설명이라 제외."""
    return {f.get("id") for part in ("securityTitle", "transactionDate", "transactionCoding", "transactionAmounts")
            for el in tx.findall(part) for f in el.iter("footnoteId")}


def is_offering(note: str) -> bool:
    return bool(OFFERING_RE.search(NOT_OFFERING_RE.sub("", note)))


def parse_form4(xml_text: str, accession: str, filed: date) -> list[dict]:
    root = ET.fromstring(xml_text)
    issuer = root.find("issuer")
    issuer_cik = _cik(_t(issuer, "issuerCik"))
    owners = []
    for ro in root.findall("reportingOwner"):
        rel = ro.find("reportingOwnerRelationship")
        owners.append({
            "cik": _cik(_t(ro, "reportingOwnerId/rptOwnerCik")),
            "is_director": _b(rel, "isDirector"),
            "is_officer": _b(rel, "isOfficer"),
            "is_ten_pct": _b(rel, "isTenPercentOwner"),
            "title": _t(rel, "officerTitle"),
            "is_entity": bool(ENTITY_RE.search(_t(ro, "reportingOwnerId/rptOwnerName"))),
        })
    notes = {fn.get("id"): "".join(fn.itertext()) for fn in root.findall("footnotes/footnote")}
    base = {
        "accession": accession,
        "form": _t(root, "documentType") or "4",
        "filed": filed.isoformat(),
        "issuer_cik": issuer_cik,
        "issuer_name": _t(issuer, "issuerName"),
        "ticker": _t(issuer, "issuerTradingSymbol").upper(),
        "owners": owners,
        "url": filing_url(issuer_cik, accession),
    }
    lines = root.findall("nonDerivativeTable/nonDerivativeTransaction")
    deriv = root.findall("derivativeTable/derivativeTransaction")

    def m_dates(txs):
        return {_t(tx, "transactionDate/value")[:10] for tx in txs
                if _t(tx, "transactionCoding/transactionCode") == "M"}

    # 같은 날 스톡옵션 행사(M)가 있으면 그날 판 것은 '옵션 행사 후 매도'로 본다.
    # 회사가 주는 주식 보상(RSU)이 지급되는 것도 코드 M이지만 옵션 행사가 아니므로 뺀다.
    rsu = [tx for tx in deriv if RSU_RE.search(_t(tx, "securityTitle/value"))]
    options = [tx for tx in deriv if tx not in rsu]
    exercise_dates = m_dates(options) | (m_dates(lines) - m_dates(rsu))
    # 계획(10b5-1) 각주를 줄마다 단 신고서면 줄별 각주로 판단하고, 그런 각주가 없을 때만 문서 표시를 쓴다.
    doc_plan = _b(root, "aff10b5One")
    plan_by_note = any(PLAN_RE.search(notes.get(i, "")) for tx in lines for i in _tx_note_ids(tx))
    records = []
    for tx in lines:
        code = _t(tx, "transactionCoding/transactionCode")
        if code not in ("P", "S"):
            continue
        ids = _tx_note_ids(tx)
        records.append({
            **base,
            "code": code,
            "date": _t(tx, "transactionDate/value")[:10],
            "shares": _f(tx, "transactionAmounts/transactionShares/value") or 0.0,
            "price": _f(tx, "transactionAmounts/transactionPricePerShare/value") or 0.0,
            "after": _f(tx, "postTransactionAmounts/sharesOwnedFollowingTransaction/value"),
            "direct": _t(tx, "ownershipNature/directOrIndirectOwnership/value") or "D",
            "offering": any(is_offering(notes.get(i, "")) or (code == "P" and WARRANT_RE.search(notes.get(i, "")))
                            for i in ids),
            "drip": any(DRIP_RE.search(notes.get(i, "")) for i in ids),
            "exercise": _t(tx, "transactionDate/value")[:10] in exercise_dates,
            "plan": any(PLAN_RE.search(notes.get(i, "")) for i in ids) if plan_by_note else doc_plan,
            "tax": any(TAX_RE.search(notes.get(i, "")) for i in ids),
        })
    return records
