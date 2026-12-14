from datetime import date

from form4.index import parse_company_index

SAMPLE = """Description:           Daily Index of EDGAR Dissemination Feed by Company Name
Last Data Received:    Dec 7, 2026
Comments:              webmaster@sec.gov
Anonymous FTP:         ftp://ftp.sec.gov/edgar/




Company Name                                                  Form Type   CIK
      Date Filed  File Name
-------------------------------------------------------------------------------------------------------------------------------------------------
10x Genomics, Inc.                                            SCHEDULE 13G/A   1770787     20261207    edgar/data/1770787/0000080255-26-000749.txt
ROYAL BANK OF CANADA                                          424B2            1000275     20261207    edgar/data/1000275/0000950103-26-014973.txt
WATERS CORP /DE/                                              4                1000697     20261207    edgar/data/1000697/0001000697-26-000136.txt
REPORTING PERSON                                              4                1867980     20261207    edgar/data/1867980/0001000697-26-000136.txt
BROOKFIELD Corp /ON/                                          4/A              1001085     20261207    edgar/data/1001085/0001193125-26-412127.txt
A VERY LONG COMPANY NAME THAT FILLS THE WHOLE NAME COLUMN 4 LP 4                1999999     20261207    edgar/data/1999999/0001999999-26-000001.txt
SMALL CO                                                      S-4              1888888     20261207    edgar/data/1888888/0001888888-26-000001.txt
"""


def test_keeps_only_form4_and_dedupes_by_accession():
    refs = parse_company_index(SAMPLE)
    assert [r.accession for r in refs] == [
        "0001000697-26-000136", "0001193125-26-412127", "0001999999-26-000001"]
    assert [r.form for r in refs] == ["4", "4/A", "4"]
    assert refs[0].filed == date(2026, 12, 7)
    assert refs[0].url == "https://www.sec.gov/Archives/edgar/data/1000697/0001000697-26-000136.txt"


def test_header_lines_are_ignored():
    assert parse_company_index(SAMPLE.split("-----")[0]) == []
