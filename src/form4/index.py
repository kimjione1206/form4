"""SEC 일일 색인(company.YYYYMMDD.idx)에서 양식 4 신고서 목록을 뽑는다.

SEC가 2026-12-07~14에 master 일일 색인만 올리지 않은 적이 있어(나중에 채워 넣음) company 색인을 읽는다.
칸이 글자 폭으로 나뉘지만 긴 양식 이름이 칸을 밀어내므로 줄 끝(CIK·날짜·파일)부터 읽는다.
같은 신고서가 회사와 신고자 아래 두 번 나오므로 접수번호로 중복을 지운다.
"""

import re

from dataclasses import dataclass
from datetime import date, datetime

FORMS = {"4", "4/A"}


@dataclass(frozen=True)
class FilingRef:
    accession: str
    form: str
    filed: date
    path: str

    @property
    def url(self) -> str:
        return "https://www.sec.gov/Archives/" + self.path


LISTED = re.compile(r'"name":\s*"(\w+)\.(\d{8})\.')
LINE = re.compile(r"^.*\S\s+(?P<form>\S+)\s+\d+\s+(?P<filed>\d{8})\s+(?P<path>edgar/\S+)\s*$")


def parse_company_index(text: str) -> list[FilingRef]:
    refs, seen = [], set()
    for line in text.splitlines():
        m = LINE.match(line)
        if not m or m["form"] not in FORMS:
            continue
        path = m["path"]
        accession = path.rsplit("/", 1)[-1].removesuffix(".txt")
        if accession in seen:
            continue
        seen.add(accession)
        filed = datetime.strptime(m["filed"], "%Y%m%d").date()
        refs.append(FilingRef(accession, m["form"], filed, path))
    return refs


def parse_listing(text: str) -> dict[date, set[str]]:
    """SEC 일일 색인 폴더의 파일 목록(index.json) → 날짜별로 올라와 있는 색인 종류."""
    days = {}
    for kind, day in LISTED.findall(text):
        days.setdefault(datetime.strptime(day, "%Y%m%d").date(), set()).add(kind)
    return days
