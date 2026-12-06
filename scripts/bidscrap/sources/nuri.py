"""조달청 누리장터 민간입찰공고서비스 (민간 발주 입찰, 전국)."""
from __future__ import annotations
from datetime import datetime

from ..httpx import data_go_items, get_text
from ..model import Notice, parse_dt, to_int
from .g2b import fetch_pps

BASE = "https://apis.data.go.kr/1230000/ao/PrvtBidNtceService"
OPS = {"servc": "getPrvtBidPblancListInfoServcPPSSrch", "thng": "getPrvtBidPblancListInfoThngPPSSrch",
       "etc": "getPrvtBidPblancListInfoEtcPPSSrch"}
DEFAULT_WORDS = {"servc": ["광고", "전광판", "사이니지"], "thng": ["전광판", "사이니지"]}
NURI_HOME = "https://nuri.g2b.go.kr/"


def _status(it: dict, ord_: int) -> str:
    k = it.get("ntceDivNm") or ""
    if "취소" in k:
        return "취소"
    if "변경" in k or "정정" in k or ord_ > 0:
        return "정정"
    return "정상"


def _doc_url(it: dict) -> str:
    """상세 화면 주소가 없어 공고문 파일 링크를 쓴다(로그인 없이 내려받기 확인, .pdf 우선)."""
    docs = [(it.get(f"ntceSpecDocNm{i}") or "", it.get(f"ntceSpecDocUrl{i}") or "") for i in range(1, 11)]
    docs = [(nm, u) for nm, u in docs if u.startswith("https://")]
    for nm, u in docs:
        if nm.lower().endswith(".pdf"):
            return u
    return docs[0][1] if docs else NURI_HOME


def _qual(it: dict) -> str:
    q = [it.get("cntrctMthdNm") or "", it.get("sucsfbidMthdNm") or ""]
    b = it.get("bidQlfctNm") or ""
    q.append("참가자격 공고서 참조" if b == "공고서 참조" else b)
    return ", ".join(x for x in q if x)


def parse_nuri(text: str) -> list[Notice]:
    items, _ = data_go_items(text, "누리장터")
    out = []
    for it in items:
        no = it.get("bidNtceNo")
        if not no:
            continue
        o = to_int(it.get("bidNtceOrd")) or 0
        out.append(Notice(
            uid=f"nuri:{no}", source="누리장터", no=no, ord=o,
            title=(it.get("ntceNm") or "").strip(), org=it.get("ntceInsttNm") or "",
            # 민간 발주처 이름에는 지역이 거의 없어 주소(아파트 주소 > 개찰 장소)를 지역 판정에만 쓴다
            demand_org=it.get("aptCeoAdrs") or it.get("opengPlce") or "",
            posted=parse_dt(it.get("nticeDt")), close=parse_dt(it.get("bidClseDt")),
            open_=parse_dt(it.get("opengDt")),
            price=to_int(it.get("refAmt")) or to_int(it.get("asignBdgtAmt")) or None,
            url=_doc_url(it), qual=_qual(it), status=_status(it, o),
        ))
    return out


def fetch_nuri(key: str, start: datetime, end: datetime, get=get_text,
               words: dict[str, list[str]] | None = None) -> list[Notice]:
    """words: config/keywords.json의 nuri_search."""
    return fetch_pps(key, start, end, get, words or DEFAULT_WORDS, BASE, OPS, parse_nuri, "누리장터")
