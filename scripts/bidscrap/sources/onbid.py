"""차세대 온비드 공고목록 조회서비스 (임대 공고)."""
from __future__ import annotations
from datetime import date, timedelta

from ..httpx import data_go_items, get_text
from ..model import Notice, parse_dt, to_int

URL = "https://apis.data.go.kr/B010003/OnbidPbancListSrvc2/getPbancList2"
ONBID_HOME = "https://www.onbid.co.kr/"
DETAIL = "https://www.onbid.co.kr/op/cltrpbancinf/pbanc/pbancdtlinf/PbancDtlInqController/mvmnPbancDtl.do"


def _detail_url(it: dict) -> str:
    """온비드 공고상세는 내부번호 2개(onbidPbancNo·pbctNo)가 모두 있어야 열린다(하나만 주면 500)."""
    a, b = str(it.get("onbidPbancNo") or ""), str(it.get("pbctNo") or "")
    if a.isdigit() and b.isdigit():
        return f"{DETAIL}?onbidPbancNo={a}&pbctNo={b}"
    return ONBID_HOME
ROWS = 100


def parse_onbid(text: str) -> list[Notice]:
    items, _ = data_go_items(text, "온비드")
    out = []
    for it in items:
        mng = it.get("pbancMngNo") or it.get("onbidPbancNo")
        if not mng:
            continue
        no = str(it.get("pbancMngNo") or it.get("onbidPbancNo"))  # 온비드 화면의 공고번호(예: 202611-42838-00)
        kind = it.get("pbancKindNm") or ""
        status = "취소" if "취소" in kind else "정정" if "정정" in kind else "정상"
        qual = f"온비드 공고번호 {no}"
        if it.get("dspsMthodNm"):
            qual += f", {it['dspsMthodNm']}"
        out.append(Notice(
            uid=f"onbid:{mng}", source="온비드", no=no, ord=to_int(it.get("pbctNsq")) or 0,
            title=(it.get("onbidPbancNm") or "").strip(), org=it.get("orgNm") or "",
            demand_org=it.get("rspbSbrNm") or "",
            posted=parse_dt(it.get("pbancYmd")), close=parse_dt(it.get("cltrBidEndDt")),
            open_=parse_dt(it.get("cltrOpbdDt")), price=None, url=_detail_url(it),
            qual=qual, status=status,
        ))
    return out


def fetch_onbid(key: str, pbanc_start: date, today: date, get=get_text) -> list[Notice]:
    best: dict[str, Notice] = {}
    for cltr in ("0001", "0003"):
        page = 1
        while True:
            params = {"serviceKey": key, "pageNo": page, "numOfRows": ROWS, "resultType": "json",
                      "cltrTypeCd": cltr, "prptDivCd": "0002,0005,0010,0011", "dspsMthodCd": "0002",
                      "opbdDtStart": today.strftime("%Y%m%d"),
                      "opbdDtEnd": (today + timedelta(days=120)).strftime("%Y%m%d"),
                      "pbancYmdStart": pbanc_start.strftime("%Y%m%d"), "pbancYmdEnd": today.strftime("%Y%m%d")}
            text = get(URL, params)
            ns = parse_onbid(text)
            _, total = data_go_items(text, "온비드")
            for n in ns:
                cur = best.get(n.uid)
                if cur is None or n.ord >= cur.ord:
                    best[n.uid] = n
            if not ns or page * ROWS >= total:
                break
            page += 1
    return list(best.values())
