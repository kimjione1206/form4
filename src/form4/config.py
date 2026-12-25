"""사이트 전체가 쓰는 기준값. 숫자를 바꿀 때는 이 파일만 고친다."""

USER_AGENT = "form4.jmheo.com form4@jmheo.com"
REQS_PER_SEC = 8

WINDOW_DAYS = 60
MIN_PERSON_USD = 10_000
MIN_PEOPLE = 3
SAME_DAY_TOLERANCE = 1.2
BULK_MIN_PEOPLE = 10  # 같은 거래일에 이만큼 이상이 사면 '하루 N명 일괄 매수' 꼬리표
MAX_FAIL_RATIO = 0.05
MAX_DAILY_DAYS = 5  # daily 한 번에 따라잡는 최대 영업일 수
MAX_INDEX_WAIT = 3  # 새 일일 색인이 이만큼의 영업일째 안 올라오면 실패로 알린다
MAX_PRICE_PER_SHARE = 20_000  # 주당 가격이 이보다 크면 신고서 원문 오류로 보고 계산에서 뺀다
PRICE_CHECK_EXEMPT = {"BRK.A"}  # 실제로 주당 2만 달러가 넘는 종목
MAX_PRICE_SPREAD = 3  # 매수 가격이 이보다 크게 벌어지면 다른 증권(보통주·ADR·우선주)이 섞인 것으로 보고 평균을 내지 않는다
PLACEHOLDER_TICKERS = {"", "NONE", "N/A"}  # 종목 코드 칸에 코드 대신 적힌 값

FORBIDDEN_WORDS = ("주목", "급등", "신호", "기회", "유망", "추천", "성장", "손절", "고점", "경고")

# 사이트 이름: 바꿀 때는 이 두 줄만 고친다(페이지·공유 카드가 모두 여기서 가져감)
SITE_NAME = "미국 임원 거래 정리"
SITE_TAGLINE = "내부자 거래 공시(Form 4) 한국어 정리"

# 기준 페이지 '기준 개정 이력'(최근 것이 위)
CRITERIA_HISTORY = [
    ("2026-12-26", "직원 주식 매수 제도·스톡옵션 행사·시장 밖에서 따로 맺은 거래로 적힌 매수를 세지 않음"),
    ("2026-10-20", "'세금 납부용 매도' 꼬리표 추가 · 회사가 주는 주식 보상(RSU) 지급은 '옵션 행사'로 보지 않음 · "
                   "계획 매도(10b5-1)를 거래 줄마다 붙은 각주로 판단"),
    ("2026-10-05", "매도 목록 추가(매수와 같은 기준) · '하루 N명 일괄 매수/매도' 꼬리표 · "
                   "'같은 날 여러 명 매수'를 접수일이 아닌 거래일 기준으로"),
    ("2026-10-04", "사이트 개설 · 배당 재투자·증자 참여·종목 코드 없는 회사 제외 · "
                   "주당 2만 달러 초과 가격은 원문 오류로 제외(BRK.A 예외)"),
]

# 첫 화면 '많이 찾는 종목' 바로가기(한국 투자자가 많이 가진 미국 종목, 페이지가 있는 것만 보인다)
POPULAR_TICKERS = ("NVDA", "TSLA", "PLTR", "AAPL", "MSFT", "GOOGL", "AMZN", "META", "AVGO", "IONQ")

# 검색에서 함께 알아듣는 다른 이름('/'로 구분). 한국어 이름 표에는 한 회사에 이름이 하나뿐이거나 비어 있어서 따로 둔다
SEARCH_ALIASES = {
    "GOOGL": "구글", "GOOG": "구글", "META": "페이스북", "TSM": "대만반도체", "JNJ": "존슨앤존슨/J&J",
    "PG": "피앤지/P&G", "CVX": "셰브론", "CEG": "컨스텔레이션", "MSTR": "마이크로스트래티지", "JPM": "제이피모건/JP모간",
    "MS": "모간스탠리", "DIS": "월트디즈니", "MMM": "쓰리엠", "ZM": "줌", "ANT": "앤트로픽", "CBRS": "세레브라스",
    "IOT": "삼사라", "BMNR": "비트마인", "SBET": "샤프링크", "CLSK": "클린스파크", "APLD": "어플라이드 디지털",
    "DOCN": "디지털오션", "LUNR": "인튜이티브 머신스", "RDW": "레드와이어", "NNE": "나노 뉴클리어", "INFQ": "인플렉션",
}

REPO_URL = "https://github.com/kimjione1206/form4"
SITE_URL = "https://form4.jmheo.com"

# 네이버 서치어드바이저 소유 확인(공개 값, 페이지 소스에 그대로 보임)
NAVER_SITE_VERIFICATION = "76ff0971f874a151b2def597c7325102fc0b6f7d"
