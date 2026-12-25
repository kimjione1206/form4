"""정적 HTML 생성. 목록·상세 페이지는 금지어 검사를 통과해야 쓴다."""

import json
import re
import shutil
from collections import Counter
from datetime import date, datetime, time, timedelta
from email.utils import format_datetime
from importlib.resources import files
from pathlib import Path
from zoneinfo import ZoneInfo

from jinja2 import Environment, PackageLoader, select_autoescape

from form4 import config, weekly
from form4.briefing import recent
from form4.rank import last_trade
from form4.tables import company_line, korean_name

TAG_RE = re.compile(r"<[^>]+>")
SENTENCE_GAP_RE = re.compile(r"(?<=\.) ")


def fmt_usd(v: float) -> str:
    if round(v / 1e3) >= 1000:
        return f"${v / 1e6:.1f}M"
    if v >= 1e4:
        return f"${v / 1e3:.0f}K"
    return f"${v:,.0f}"


def fmt_krw_short(usd: float, rate: float) -> str:
    won = usd * rate
    if round(won / 1e8) >= 10000:
        jo = won / 1e12
        s = f"{jo:.0f}" if jo >= 10 else f"{jo:.1f}".rstrip("0").rstrip(".")
        return f"{s}조"
    if round(won / 1e4) >= 10000:
        eok = won / 1e8
        s = f"{eok:,.0f}" if eok >= 10 else f"{eok:.1f}".rstrip("0").rstrip(".")
        return f"{s}억"
    return f"{won / 1e4:,.0f}만"


def fmt_krw(usd: float, rate: float) -> str:
    return f"약 {fmt_krw_short(usd, rate)} 원"


def fmt_increase(x) -> str:
    if x is None:
        return "-"
    if x == "new":
        return "신규 보유"
    return f"+{x * 100:.0f}%"


def fmt_decrease(x) -> str:
    if not x:
        return "-"
    if x < 0.01:
        return "\u22121% 미만"
    if x < 1:
        return f"\u2212{min(x * 100, 99):.0f}%"  # 다 판 게 아니면 반올림으로 −100%가 되지 않게
    return "\u2212100%"


def fmt_price(v: float) -> str:
    """주당 가격. 100달러 이상은 소수점 없이, 1달러 미만은 소수 넷째 자리까지."""
    if v >= 100:
        return f"${v:,.0f}"
    if v >= 1:
        return f"${v:.2f}"
    return f"${v:.4f}"


def fmt_shares(v: float) -> str:
    return f"{v:,.0f}주"


def fmt_md(iso: str) -> str:
    _, m, d = iso.split("-")
    return f"{int(m)}/{int(d)}"


def summary_segments(c: dict, rate: float) -> list[tuple[str, bool]]:
    top = c["top"]
    if top is None:
        return [(f"최근 {config.WINDOW_DAYS}일 동안 임원·이사의 장내 매수 신고는 없어요. ", False),
                *_sale_segments(c, rate)]
    segs = [
        (f"최근 {config.WINDOW_DAYS}일 동안 임원·이사 {c['people']}명이 시장에서 직접 "
         f"{fmt_krw(c['total_usd'], rate)}({fmt_usd(c['total_usd'])})어치를 샀어요. 가장 큰 매수는 ",
         False),
        (f"{top['who']}의 {fmt_krw(top['value'], rate)}", True),
    ]
    inc = top["increase"]
    if isinstance(inc, float):
        segs += [("으로, 기존 보유 주식의 ", False), (fmt_increase(inc), True), ("를 늘린 거예요. ", False)]
    elif inc == "new":
        segs.append(("으로, 새로 보유를 시작한 거예요. ", False))
    else:
        segs.append(("이에요. ", False))
    if c["avg_price"]:
        segs.append((f"임원·이사가 산 평균 가격은 주당 약 {fmt_price(c['avg_price'])}예요. ", False))
    if c["top_person"]:
        tp = c["top_person"]
        segs.append((f"가장 많이 산 1명({tp['label']})이 전체 매수 금액의 약 {tp['share']}%를 차지해요. ", False))
    return segs + _sale_segments(c, rate)


def _sale_segments(c: dict, rate: float) -> list[tuple[str, bool]]:
    if c["sale_people"]:
        outside = _sale_share(c, "공모·장외 매도")
        text = (f"같은 기간 임원·이사 {c['sale_people']}명이 {fmt_krw(c['sale_usd'], rate)}어치를 "
                f"{'' if outside else '장내 '}매도했어요.")
        if outside:
            text += f" 매도 금액 중 {outside} 공모 때 팔거나 시장 밖에서 따로 판 거예요."
        if c["sale_usd"] > 0:
            text += " " + _planned_sale_sentence(c)
        return [(text, False)]
    return [("같은 기간 장내 매도 신고는 없어요.", False)]


def _sale_share(c: dict, tag: str) -> str:
    """매도 금액 중 그 꼬리표가 붙은 매도의 비율("약 3%는"), 없으면 빈 문자열. 저장된 매도 줄의 표시·금액만 쓴다."""
    tagged = sum(r["value"] for r in c["sale_rows"] if tag in r["tags"])
    if not tagged:
        return ""
    share = tagged / c["sale_usd"] * 100
    return "1% 미만은" if share < 1 else f"약 {round(share)}%는"


def _planned_sale_sentence(c: dict) -> str:
    """미리 정한 계획(10b5-1) 매도의 비율."""
    part = _sale_share(c, "계획 매도")
    return (f"매도 금액 중 {part} 미리 정한 계획(10b5-1)에 따른 매도예요." if part
            else "미리 정한 계획(10b5-1) 매도 표시는 없어요.")


def company_description(c: dict, k: str, rate: float) -> str:
    """회사 페이지 검색·공유 미리보기 설명(자르기 전)."""
    buy = (f"매수 {c['people']}명·{fmt_krw_short(c['total_usd'], rate)} 원, 가장 큰 매수는 {c['top']['who']}"
           if c["top"] else "매수 없음")
    top_sale = max(c["sale_rows"], key=lambda r: r["value"], default=None)
    sale = (f"매도 {c['sale_people']}명·{fmt_krw_short(c['sale_usd'], rate)} 원, 가장 큰 매도는 {top_sale['who']}"
            if top_sale and c["sale_usd"] > 0 else "매도 없음")
    # 검색어에 직함이 자주 들어가서(예: '엔비디아 부사장 매도') 가장 큰 매수·매도의 직함을 넣는다
    return (f"{k or c['name']}({c['ticker']}) 임원·이사 거래, SEC 공시 기준 최근 {config.WINDOW_DAYS}일: "
            f"{buy}. {sale}. 매일 아침 한국어로 정리 · 무료 · 광고 없음")


def page_description(text: str, limit: int = 150) -> str:
    """검색·공유 미리보기 설명. 길면 문장 단위로 자르고, 첫 문장부터 길면 글자로 자른다."""
    if len(text) <= limit:
        return text
    out = ""
    for sentence in SENTENCE_GAP_RE.split(text):
        joined = f"{out} {sentence}" if out else sentence
        if len(joined) > limit:
            break
        out = joined
    return out or text[:limit - 1] + "…"


def group_rows(rows: list[dict]) -> list[dict]:
    """회사 표: 붙어 있는 줄 중 거래일·주당 가격(센트 단위)이 같은 줄이 3개 이상이면 한 묶음으로.
    가격 없는 줄은 묶지 않는다. 묶음이 아닌 줄은 그대로 돌려준다(표 순서 그대로)."""
    out, i = [], 0
    while i < len(rows):
        r, j = rows[i], i + 1
        if r["avg_price"]:
            key = (r["date"], round(r["avg_price"], 2))
            while j < len(rows) and rows[j]["avg_price"] and (rows[j]["date"], round(rows[j]["avg_price"], 2)) == key:
                j += 1
        if j - i >= 3:
            rs = rows[i:j]
            out.append({"group": True, "rows": rs, "date": r["date"], "filed": max(x["filed"] for x in rs),
                        "avg_price": round(r["avg_price"], 2), "value": sum(x["value"] for x in rs),
                        "shares": sum(x["shares"] for x in rs),
                        "people": len({c for x in rs for c in x["ciks"]}),
                        "tags": list(dict.fromkeys(t for x in rs for t in x["tags"]))})
        else:
            out.extend(rows[i:j])
        i = j
    return out


def timeline(rows: list[dict], sale_rows: list[dict], as_of: date) -> dict | None:
    """회사 페이지 60일 띠. 신고 줄마다 거래일에 점 하나: 매수는 선 위로, 매도는 선 아래로 쌓는다.
    하루 한쪽에 5개까지 그리고 넘으면 '+'. x 는 SVG 폭의 %, y 는 px(점 크기가 화면 폭과 상관없이 같게)."""
    if not rows and not sale_rows:
        return None
    start = as_of - timedelta(days=config.WINDOW_DAYS - 1)
    buys, sells = Counter(r["date"] for r in rows), Counter(r["date"] for r in sale_rows)

    def room(days: Counter) -> int:  # 선에서 바깥쪽으로 필요한 높이
        most = max(days.values(), default=0)
        return 13 + 9 * (min(most, 5) - 1) + (12 if most > 5 else 0) if most else 6
    up = room(buys)
    marks, plus = [], []
    for days, buy in ((buys, True), (sells, False)):
        for d, n in sorted(days.items()):
            x = f"{(date.fromisoformat(d) - start).days / (config.WINDOW_DAYS - 1) * 100:.2f}%"
            sign = -1 if buy else 1
            marks += [{"x": x, "y": up + sign * (8 + 9 * k), "buy": buy} for k in range(min(n, 5))]
            if n > 5:
                plus.append({"x": x, "y": up - 50 if buy else up + 60})
    return {"start": fmt_md(start.isoformat()), "end": fmt_md(as_of.isoformat()), "base": up,
            "height": up + room(sells), "marks": marks, "plus": plus,
            "label": f"최근 {config.WINDOW_DAYS}일 거래 시점: 매수 {len(rows)}건({len(buys)}일), "
                     f"매도 {len(sale_rows)}건({len(sells)}일)"}


def bar_width(n: int, most: int) -> int:
    """목록 인원 옆 회색 막대 폭(px): 목록에서 가장 많은 인원이 48, 최소 4."""
    return max(4, round(48 * n / most))


def find_forbidden(html: str) -> list[str]:
    text = TAG_RE.sub(" ", html)
    return [w for w in config.FORBIDDEN_WORDS if w in text]


def _env() -> Environment:
    env = Environment(loader=PackageLoader("form4", "templates"), autoescape=select_autoescape())
    env.filters.update(usd=fmt_usd, krw=fmt_krw, krw_short=fmt_krw_short,
                       increase=fmt_increase, decrease=fmt_decrease, md=fmt_md,
                       price=fmt_price, shares=fmt_shares)
    env.filters["group_rows"] = group_rows
    env.globals["bar_width"] = bar_width
    env.globals["site"] = config.SITE_URL
    env.globals["site_name"] = config.SITE_NAME
    env.globals["site_tagline"] = config.SITE_TAGLINE
    env.globals["naver_verification"] = config.NAVER_SITE_VERIFICATION
    return env


def search_index(profiles: list[dict], knames: dict, gone: list[dict] = (), gone_knames: dict | None = None,
                 moved: dict[str, str] | None = None) -> list[dict]:
    """검색 목록. a = 함께 알아듣는 다른 이름(config.SEARCH_ALIASES)과 옛 종목 코드, 있는 회사에만."""
    index = sorted([*({"t": c["ticker"], "n": c["name"], "k": knames[c["issuer_cik"]], "s": c["slug"],
                       "q": c["qualified"], "qs": c["sell_qualified"]} for c in profiles),
                    *({"t": g["t"], "n": g["n"], "k": (gone_knames or {})[g["slug"]], "s": g["slug"],
                       "q": False, "qs": False} for g in gone)],
                   key=lambda e: (e["t"], e["s"]))
    for e in index:
        others = [config.SEARCH_ALIASES.get(e["t"]), *(old for old, new in (moved or {}).items() if new == e["s"])]
        if any(others):
            e["a"] = "/".join(filter(None, others))
    return index


def letter_groups(entries: list[dict]) -> list[tuple[str, str, list[dict]]]:
    """전체 회사 목록: 종목 코드 첫 글자별 묶음 (앵커 id, 보이는 이름, 회사들). 숫자 등은 맨 앞 '0-9'."""
    groups: dict[str, list[dict]] = {}
    for e in entries:
        first = e["t"][:1].upper()
        groups.setdefault(first if "A" <= first <= "Z" else "n0", []).append(e)
    return [(key, "0-9" if key == "n0" else key, groups[key]) for key in sorted(groups, key=lambda k: (k != "n0", k))]


def related(profiles: list[dict], limit: int = 5) -> dict[str, list[dict]]:
    """회사 페이지 끝 '같은 날 임원 거래가 있었던 회사': 마지막 거래일(매수·매도 중 늦은 날)이 같은 회사를
    인원 많은 순(같으면 금액 큰 순)으로 줄 세우고, 자기 다음 차례부터 최대 limit곳(끝에 닿으면 처음으로).
    상위 몇 곳에만 링크가 몰리지 않고 같은 날 회사가 모두 서로 이어지게 하려는 것."""
    by_day: dict[str, list[dict]] = {}
    for c in profiles:
        day = last_trade(c)
        if day:
            by_day.setdefault(day, []).append(c)
    for cs in by_day.values():
        cs.sort(key=lambda c: (-(c["people"] + c["sale_people"]), -(c["total_usd"] + c["sale_usd"]), c["slug"]))
    out = {}
    for day, cs in by_day.items():
        for i, c in enumerate(cs):
            out[c["slug"]] = {"day": day, "companies": (cs[i + 1:] + cs[:i])[:limit]}
    return out


CITE = f"출처: {config.SITE_NAME}({config.SITE_URL.removeprefix('https://')}), SEC EDGAR 공시"


def feed(weeks: list[dict]) -> str:
    """주간 정리 알림 주소(RSS 2.0). 최신 20주."""
    items = ""
    for w in weeks[:20]:
        url = f"{config.SITE_URL}/week/{weekly.slug(w)}/"
        end = datetime.combine(date.fromisoformat(w["end"]), time(22), ZoneInfo("America/New_York"))
        items += (f"<item><title>{weekly.label(w)} 미국 임원 매수·매도 주간 정리</title><link>{url}</link>"
                  f"<guid>{url}</guid><pubDate>{format_datetime(end)}</pubDate>"
                  f"<description>장내 매수가 있는 회사 {w['buy_count']}곳, 장내 매도가 있는 회사 {w['sell_count']}곳"
                  f"</description></item>\n")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
            f"<title>{config.SITE_NAME} 주간 정리</title><link>{config.SITE_URL}/week/</link>"
            f"<description>미국 상장사 임원·이사 장내 매수·매도 주간 정리 (SEC EDGAR 공시)</description>"
            f"<language>ko</language>\n{items}</channel></rss>\n")


def sitemap(profiles: list[dict], as_of: str, gone: list[dict] = (), weeks: list[dict] = ()) -> str:
    """바뀐 날(lastmod)은 검색엔진이 다시 읽을 쪽을 고르게 정말 바뀐 날만 적는다(회사는 마지막 접수일). 모르면 비운다."""
    pages = [("/", as_of), ("/sell/", as_of), ("/companies/", as_of), ("/criteria/", None), ("/privacy/", None),
             ("/week/", weeks[0]["end"] if weeks else None)]
    pages += [(f"/c/{c['slug']}/", max((r["filed"] for r in c["rows"] + c["sale_rows"]), default=None))
              for c in profiles]
    pages += [(f"/c/{g['slug']}/", None) for g in gone] + [(f"/week/{weekly.slug(w)}/", w["end"]) for w in weeks]
    urls = "".join(f"<url><loc>{config.SITE_URL}{p}</loc>{f'<lastmod>{d}</lastmod>' if d else ''}</url>\n"
                   for p, d in pages)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n')


def render_site(profiles: list[dict], brief: dict, meta: dict, companies: dict, out_dir: Path,
                names: dict | None = None, industries: dict | None = None,
                sells: list[dict] | None = None, sell_brief: dict | None = None,
                gone: list[dict] | None = None, weeks: list[dict] | None = None,
                moved: dict[str, str] | None = None) -> None:
    """profiles: 회사 페이지를 만들 모든 회사. 그중 qualified 인 것이 첫 화면 목록(순서 그대로).
    names: 종목 코드 → 한국어 회사 이름 표(data/korean_names.json).
    industries: SEC 영어 업종 → 한국어 업종 표(data/industries.json).
    sells: 매도 목록(rank.sell_list 순서 그대로), sell_brief: 매도 목록의 '오늘의 정리'.
    gone: 전에 페이지가 있었지만 지금 60일 안에 거래가 없는 회사(past.gone). 주소를 지우지 않고 '거래 없음' 페이지로 남긴다.
    weeks: 저장된 주간 정리(weekly.update, 최신 순). 주마다 바뀌지 않는 페이지와 알림 주소(feed.xml)를 만든다.
    moved: 종목 코드가 바뀐 회사의 옛 주소 → 새 주소(past.moved). Cloudflare 가 읽는 _redirects 파일로 잇는다."""
    env = _env()
    results = [c for c in profiles if c["qualified"]]
    sells = sells or []
    sell_brief = sell_brief or {"count": 0, "new": [], "dropped": [], "top": None}
    lines = {c["issuer_cik"]: company_line(c["issuer_cik"], companies, industries) for c in profiles}
    knames = {c["issuer_cik"]: korean_name(c["ticker"], names or {}) for c in profiles}
    new_ciks = {c["issuer_cik"] for c in brief["new"]}
    recent_buys = [] if brief["new"] else recent(results, date.fromisoformat(meta["as_of"]))
    recent_sells = [] if sell_brief["new"] else recent(sells, date.fromisoformat(meta["as_of"]),
                                                       last="sell_last_date", people="sell_people")
    gone = gone or []
    gone_knames = {g["slug"]: korean_name(g["t"], names or {}) for g in gone}
    index = search_index(profiles, knames, gone, gone_knames, moved)
    by_ticker = {}
    for e in index:
        by_ticker.setdefault(e["t"], e)
    popular = [by_ticker[t] for t in config.POPULAR_TICKERS if t in by_ticker]
    near = related(profiles)
    weeks = weeks or []
    carded = {c["slug"] for c in results + sells}  # 공유 카드를 따로 만드는 회사(두 목록에 있는 회사)
    checked = {"index.html": env.get_template("index.html").render(
        meta=meta, path="/", brief=brief, results=results, lines=lines, knames=knames, new_ciks=new_ciks,
        recent=recent_buys, sell_count=len(sells), popular=popular,
        last_week=weekly.slug(weeks[0]) if weeks else None, og_image=f"{config.SITE_URL}/og/home.png"),
        "sell/index.html": env.get_template("sell.html").render(
        meta=meta, path="/sell/", brief=sell_brief, results=sells, lines=lines, knames=knames,
        new_ciks={c["issuer_cik"] for c in sell_brief["new"]}, recent=recent_sells, buy_count=len(results),
        cfg=config, og_image=f"{config.SITE_URL}/og/sell.png")}
    for c in profiles:
        summary = summary_segments(c, meta["fx_rate"])
        checked[f"c/{c['slug']}/index.html"] = env.get_template("company.html").render(
            meta=meta, path=f"/c/{c['slug']}/", c=c, k=knames[c["issuer_cik"]], line=lines[c["issuer_cik"]],
            summary=summary, timeline=timeline(c["rows"], c["sale_rows"], date.fromisoformat(meta["as_of"])),
            description=page_description(company_description(c, knames[c["issuer_cik"]], meta["fx_rate"])),
            og_image=f"{config.SITE_URL}/og/c/{c['slug']}.png" if c["slug"] in carded else None,
            near=near.get(c["slug"]), knames=knames)
    for g in gone:
        checked[f"c/{g['slug']}/index.html"] = env.get_template("gone.html").render(
            meta=meta, path=f"/c/{g['slug']}/", g=g, k=gone_knames[g["slug"]],
            line=company_line(g["cik"], companies, industries))
    slugs = [weekly.slug(w) for w in weeks]
    for i, w in enumerate(weeks):
        checked[f"week/{slugs[i]}/index.html"] = env.get_template("week.html").render(
            meta=meta, path=f"/week/{slugs[i]}/", w=w, label=weekly.label(w), names=names or {}, cite=CITE,
            prev=slugs[i + 1] if i + 1 < len(weeks) else None, next=slugs[i - 1] if i else None)
    for name, html in checked.items():
        bad = find_forbidden(html)
        if bad:
            raise ValueError(f"{name}: 금지어 {bad}")
    pages = dict(checked)
    pages["companies/index.html"] = env.get_template("companies.html").render(
        meta=meta, path="/companies/", groups=letter_groups(index), total=len(index))
    pages["week/index.html"] = env.get_template("weeks.html").render(
        meta=meta, path="/week/", items=[(weekly.slug(w), weekly.label(w), w) for w in weeks])
    pages["criteria/index.html"] = env.get_template("criteria.html").render(meta=meta, path="/criteria/", cfg=config,
                                                                            cite=CITE)
    pages["privacy/index.html"] = env.get_template("privacy.html").render(meta=meta, path="/privacy/")
    pages["404.html"] = env.get_template("404.html").render(meta=meta)

    if out_dir.exists():
        shutil.rmtree(out_dir)
    for name, html in pages.items():
        path = out_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(html)
    (out_dir / "search.json").write_text(
        json.dumps(index, ensure_ascii=False, separators=(",", ":")))
    (out_dir / "sitemap.xml").write_text(sitemap(profiles, meta["as_of"], gone, weeks))
    (out_dir / "feed.xml").write_text(feed(weeks))
    # 코드가 되돌아갈 수도 있어서(BRK.A ↔ BRK.B) 브라우저가 기억하지 않는 임시 이동(302)
    (out_dir / "_redirects").write_text("".join(
        f"/c/{old}{end} /c/{new}/ 302\n" for old, new in (moved or {}).items() for end in ("", "/")))
    (out_dir / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {config.SITE_URL}/sitemap.xml\n")
    static = files("form4") / "static"
    for name in ("style.css", "typing.js", "search.js", "share.js", "sort.js"):
        (out_dir / name).write_text((static / name).read_text())
    for name in ("favicon.svg", "favicon.ico", "apple-touch-icon.png"):
        (out_dir / name).write_bytes((static / name).read_bytes())
    from form4.og import write_cards  # og 가 이 파일의 금액 표기 함수를 쓰므로 여기서 불러온다(서로 부르기)
    write_cards(out_dir, meta, results, sells, knames)
