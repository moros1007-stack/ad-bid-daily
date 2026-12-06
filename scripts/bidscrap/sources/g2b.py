"""나라장터 입찰공고정보서비스 (용역·물품, 검색조건 조회)."""
from __future__ import annotations
from datetime import datetime, timedelta

from ..httpx import data_go_items, get_text
from ..model import Notice, parse_dt, to_int

BASE = "https://apis.data.go.kr/1230000/ad/BidPublicInfoService02"
OP_NAMES = {"servc": "getBidPblancListInfoServcPPSSrch02", "thng": "getBidPblancListInfoThngPPSSrch02"}
DEFAULT_WORDS = {"servc": ["광고", "전광판", "사이니지", "미디어폴", "송출", "매체"], "thng": ["전광판", "사이니지"]}
ROWS = 100
WINDOW = timedelta(days=7)


def _status(it: dict, ord_: int) -> str:
    k = it.get("ntceKindNm") or ""
    if "취소" in k:
        return "취소"
    if "변경" in k or "정정" in k or ord_ > 0:
        return "정정"
    return "정상"


def _qual(it: dict) -> str:
    q = []
    if it.get("rgnLmtBidLocplcJdgmBssNm"):
        q.append(f"지역제한({it['rgnLmtBidLocplcJdgmBssNm']})")
    if it.get("indstrytyLmtYn") == "Y":
        q.append("업종제한")
    if it.get("cntrctCnclsMthdNm"):
        q.append(it["cntrctCnclsMthdNm"])
    return ", ".join(q)


def parse_g2b(text: str) -> list[Notice]:
    items, _ = data_go_items(text, "나라장터")
    out = []
    for it in items:
        no = it.get("bidNtceNo")
        if not no:
            continue
        o = to_int(it.get("bidNtceOrd")) or 0
        out.append(Notice(
            uid=f"g2b:{no}", source="나라장터", no=no, ord=o,
            title=(it.get("bidNtceNm") or "").strip(), org=it.get("ntceInsttNm") or "",
            demand_org=it.get("dminsttNm") or "",
            posted=parse_dt(it.get("bidNtceDt")), close=parse_dt(it.get("bidClseDt")),
            open_=parse_dt(it.get("opengDt")),
            price=to_int(it.get("presmptPrce")) or to_int(it.get("asignBdgtAmt")),
            url=it.get("bidNtceDtlUrl") or it.get("bidNtceUrl") or "https://www.g2b.go.kr/",
            qual=_qual(it), status=_status(it, o),
        ))
    return out


def _windows(start: datetime, end: datetime):
    """조회 구간을 '날짜 7개 이내'로 자른다. API는 시각이 아니라 날짜로 7일을 세서,
    8개 날짜에 걸친 구간(예: 25일 11:50~2일 11:49)은 오류 없이 0건을 준다(2026-12-06 실측)."""
    cur = start
    while cur <= end:
        last_day = datetime.combine(cur.date() + WINDOW - timedelta(days=1), datetime.max.time()).replace(second=0, microsecond=0)
        nxt = min(last_day, end)
        yield cur, nxt
        cur = nxt + timedelta(minutes=1)


def fetch_pps(key: str, start: datetime, end: datetime, get, words: dict[str, list[str]],
              base: str, ops: dict[str, str], parse, label: str) -> list[Notice]:
    """조달청 'PPSSrch' 방식(7일 창 × 오퍼레이션 × 제목 단어 × 페이지) 공통 수집. 같은 공고는 최신 차수만."""
    best: dict[str, Notice] = {}
    for b, e in _windows(start, end):
        for kind_, ws in words.items():
            op = ops[kind_]
            for w in ws:
                page = 1
                while True:
                    params = {"serviceKey": key, "pageNo": page, "numOfRows": ROWS, "inqryDiv": "1",
                              "inqryBgnDt": b.strftime("%Y%m%d%H%M"), "inqryEndDt": e.strftime("%Y%m%d%H%M"),
                              "bidNtceNm": w, "type": "json"}
                    text = get(f"{base}/{op}", params)
                    ns = parse(text)
                    _, total = data_go_items(text, label)
                    for n in ns:
                        cur = best.get(n.uid)
                        if cur is None or n.ord >= cur.ord:
                            best[n.uid] = n
                    if not ns or page * ROWS >= total:
                        break
                    page += 1
    return list(best.values())


def fetch_g2b(key: str, start: datetime, end: datetime, get=get_text,
              words: dict[str, list[str]] | None = None) -> list[Notice]:
    """words: {"servc": [...], "thng": [...]} — config/keywords.json의 g2b_search."""
    return fetch_pps(key, start, end, get, words or DEFAULT_WORDS, BASE, OP_NAMES, parse_g2b, "나라장터")
