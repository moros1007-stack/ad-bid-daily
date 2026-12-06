"""교통공사 자체 입찰 게시판 수집기 (서울·부산·대전).

인천·광주: 자체 목록 없음(나라장터·온비드로 연결) → links.json
대구: 자동 접속 차단 장치(쿠키 확인)가 있어 자동 수집하지 않음 → links.json
"""
from __future__ import annotations
import html as _html
import re
import time
from datetime import date, timedelta

from ..httpx import get_text
from ..model import Notice, kst_now, parse_close, parse_dt

AD_WORDS = ("광고", "전광판", "사이니지", "매체", "랩핑", "래핑", "역명병기", "역명부기", "미디어")


def _clean(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", _html.unescape(s)).strip()


def _is_ad(title: str) -> bool:
    return any(w in title for w in AD_WORDS)


def _concession(**kw) -> Notice:
    return Notice(media=["옥외"], kind="사업권", **kw)


_DATE = r"(\d{4})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})\s*[.일]?\s*(?:\([^)]{1,3}\))?\s*(?:(\d{1,2})\s*[:시]\s*(\d{2}))?"


def extract_deadline(text: str) -> str | None:
    """상세 페이지 텍스트에서 '마감' 뒤 첫 날짜(시각)를 찾는다."""
    t = _clean(text)
    for m in re.finditer(r"마감", t):
        d = re.search(_DATE, t[m.end(): m.end() + 60])
        if d:
            y, mo, dd, hh, mi = d.groups()
            if hh is None:
                return f"{int(y):04d}-{int(mo):02d}-{int(dd):02d} 23:59"
            return f"{int(y):04d}-{int(mo):02d}-{int(dd):02d} {int(hh):02d}:{mi}"
    return None


# ── 서울교통공사: 입찰공고 및 결과 > 광고(tender_kind=4) ──
SEOUL_LIST = "http://www.seoulmetro.co.kr/kr/noticeList.do"
SEOUL_VIEW = "http://www.seoulmetro.co.kr/kr/noticeView.do"


def parse_seoul(text: str) -> list[Notice]:
    body = re.search(r"<tbody.*?</tbody>", text, re.S)
    out = []
    for tr in re.findall(r"<tr>(.*?)</tr>", body.group(0) if body else "", re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        m = re.search(r"goView\('(\d+)','(\d+)'\)\">(.*?)</a>", tr, re.S)
        if len(tds) < 5 or not m:
            continue
        if "완료" in _clean(tds[4]):
            continue
        seq, kind, title = m.group(1), m.group(2), _clean(m.group(3))
        out.append(_concession(
            uid=f"seoul:{seq}", source="서울교통공사", no=_clean(tds[0]), title=title, org="서울교통공사",
            url=f"{SEOUL_VIEW}?menuIdx=419&tender_seq={seq}&tender_kind={kind}",
            open_=parse_dt(_clean(tds[3])), qual=_clean(tds[2])))
    return out


def fetch_seoul(get=get_text, sleep=time.sleep) -> list[Notice]:
    rows = parse_seoul(get(SEOUL_LIST, {"menuIdx": "419", "tender_kind": "4"}))
    for r in rows:
        sleep(1)
        seq = re.search(r"tender_seq=(\d+)", r.url).group(1)
        r.close = extract_deadline(get(SEOUL_VIEW, {"menuIdx": "419", "tender_seq": seq, "tender_kind": "4"}))
    return rows


# ── 부산교통공사: 입찰공고 > 임대/광고/기타 ──
BUSAN_LIST = "https://www.humetro.busan.kr/homepage/default/Ipchal/list.do"
BUSAN_VIEW = "https://www.humetro.busan.kr/homepage/default/Ipchal/view.do"


def parse_busan(text: str) -> list[Notice]:
    body = re.search(r"<tbody.*?</tbody>", text, re.S)
    out = []
    for tr in re.findall(r"<tr>(.*?)</tr>", body.group(0) if body else "", re.S):
        m = re.search(r"onView\('(\d+)'\);\">(.*?)</a>", tr, re.S)
        tds = [_clean(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if not m or len(tds) < 5:
            continue
        title = _clean(m.group(2))
        if not _is_ad(title) or "진행" not in tds[4]:
            continue
        no = m.group(1)
        out.append(_concession(
            uid=f"busan:{no}", source="부산교통공사", no=no, title=title, org="부산교통공사",
            url=f"{BUSAN_VIEW}?menu_no=100104060401&NO={no}",
            posted=parse_dt(tds[2]), close=parse_close(tds[3])))
    return out


def fetch_busan(get=get_text, sleep=time.sleep) -> list[Notice]:
    out = []
    for page in (1, 2):
        out += parse_busan(get(BUSAN_LIST, {"menu_no": "100104060401", "C_PAGE": str(page)}))
        sleep(1)
    return list({n.uid: n for n in out}.values())


# ── 대전교통공사: 계약정보 > 광고/임대/매각 ──
DJ_BASE = "https://www.djtc.kr/kor/board.do"


def parse_daejeon(text: str) -> list[Notice]:
    out = []
    for tr in re.findall(r"<tr>(.*?)</tr>", text, re.S):
        m = re.search(r'<a title="([^"]*)" href="board\.do\?menuIdx=356&(?:amp;)?bbsIdx=(\d+)"', tr)
        d = re.search(r'class="reg_dt">\s*([\d-]+)\s*<', tr)
        if not m:
            continue
        title = _clean(m.group(1))
        if not _is_ad(title) or "결과" in title:
            continue
        idx = m.group(2)
        out.append(_concession(
            uid=f"daejeon:{idx}", source="대전교통공사", no=idx, title=title, org="대전교통공사",
            url=f"{DJ_BASE}?menuIdx=356&bbsIdx={idx}", posted=parse_dt(d.group(1)) if d else None))
    return out


def fetch_daejeon(get=get_text, sleep=time.sleep, today: date | None = None) -> list[Notice]:
    today = today or kst_now().date()
    rows = parse_daejeon(get(DJ_BASE, {"menuIdx": "356"}))
    recent = []
    for r in rows:
        if r.posted and r.posted[:10] < (today - timedelta(days=60)).isoformat():
            continue
        sleep(1)
        r.close = extract_deadline(get(DJ_BASE, {"menuIdx": "356", "bbsIdx": r.no}))
        recent.append(r)
    return recent


TRANSIT = {"서울교통공사": fetch_seoul, "부산교통공사": fetch_busan, "대전교통공사": fetch_daejeon}
