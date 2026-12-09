"""재입찰 예고: 나라장터 계약정보에서 광고 사업권의 원가조사·광고료 산정 계약을 잡는다.

기관은 지하철·지하상가 광고 사업권을 다시 입찰하기 전에 적정 광고료를 산정하는 짧은 용역을 맺는다.
2025~2026년 실데이터에서는 이런 계약 뒤 2~6주 안에 온비드 개찰이 있었다(대구·부산교통공사, 남양주도시공사).
"""
from __future__ import annotations
import json
import os
import re
import tempfile
from datetime import date, timedelta
from pathlib import Path

from .httpx import data_go_items, get_text

URL = "https://apis.data.go.kr/1230000/ao/CntrctInfoService/getCntrctInfoListServcPPSSrch"
WORDS = ["광고"]
ROWS = 100
WINDOW_DAYS = 7          # 조달청 검색 API는 날짜 8개에 걸치면 0건을 준다 → 7개 날짜씩
KEEP_DAYS = 365
SHOW_DAYS = 90
LABEL = "나라장터 계약"

SIG = re.compile(r"(광고|매체|전광판|사이니지).{0,40}(원가|대행료|광고료|사용료|점용료|감정평가)"
                 r"|(원가|광고료|대행료|사용료).{0,20}(광고|매체)")
EXCL = re.compile(r"불법|방송광고|TV|선거|제작|유지보수|홍보물")


def _clean(s: str | None) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def is_signal(title: str) -> bool:
    t = _clean(title)
    return bool(SIG.search(t)) and not EXCL.search(t)


def _amount(it: dict) -> int | None:
    for k in ("thtmCntrctAmt", "totCntrctAmt"):
        try:
            v = int(float(it.get(k) or 0))
        except (TypeError, ValueError):
            v = 0
        if v > 0:
            return v
    return None


def _who(it: dict) -> str:
    p = (it.get("corpList") or "").split("^")
    return p[3].strip() if len(p) > 3 else ""


def _safe(u: str | None) -> str:
    return u if isinstance(u, str) and u.lower().startswith(("http://", "https://")) else ""


def parse(text: str) -> list[dict]:
    items, _ = data_go_items(text, LABEL)
    out = []
    for it in items:
        title = _clean(it.get("cntrctNm"))
        if not title or not is_signal(title):
            continue
        out.append({"title": title, "org": _clean(it.get("cntrctInsttNm")), "date": (it.get("cntrctCnclsDate") or "")[:10],
                    "amount": _amount(it), "who": _who(it), "url": _safe(it.get("cntrctDtlInfoUrl"))})
    return out


def _windows(start: date, end: date):
    b = start
    while b <= end:
        e = min(b + timedelta(days=WINDOW_DAYS - 1), end)
        yield b, e
        b = e + timedelta(days=1)


def fetch(key: str, start: date, end: date, get=get_text) -> list[dict]:
    out = []
    for b, e in _windows(start, end):
        for w in WORDS:
            page = 1
            while True:
                text = get(URL, {"serviceKey": key, "pageNo": page, "numOfRows": ROWS, "inqryDiv": "1", "type": "json",
                                 "inqryBgnDate": b.strftime("%Y%m%d"), "inqryEndDate": e.strftime("%Y%m%d"), "cntrctNm": w})
                items, total = data_go_items(text, LABEL)
                out += parse(text)
                if not items or page * ROWS >= total:
                    break
                page += 1
    return out


def key_of(s: dict) -> str:
    """같은 계약이 변경 계약으로 여러 번 올라와도 한 건으로 본다."""
    return s["org"] + "|" + re.sub(r"[\s\W_]+", "", s["title"])


def merge(existing: dict[str, dict], incoming: list[dict], today: date) -> dict[str, dict]:
    d = dict(existing)
    for s in incoming:
        k = key_of(s)
        cur = d.get(k)
        if cur is None:
            d[k] = {**s, "first_seen": today.isoformat()}
        else:
            d[k] = {**s, "date": min(cur.get("date") or s["date"], s["date"] or cur.get("date") or ""),
                    "first_seen": cur.get("first_seen") or today.isoformat()}
    return d


def prune(d: dict[str, dict], today: date) -> dict[str, dict]:
    cut = (today - timedelta(days=KEEP_DAYS)).isoformat()
    return {k: s for k, s in d.items() if (s.get("date") or s.get("first_seen") or "") >= cut}


def recent(d: dict[str, dict], today: date, days: int = SHOW_DAYS) -> list[dict]:
    cut = (today - timedelta(days=days)).isoformat()
    return sorted((s for s in d.values() if (s.get("date") or "") >= cut), key=lambda s: s.get("date") or "", reverse=True)


def new_today(d, today: date) -> list[dict]:
    vals = d.values() if isinstance(d, dict) else d
    t = today.isoformat()
    return sorted((s for s in vals if s.get("first_seen") == t), key=lambda s: s.get("date") or "", reverse=True)


def load(path: Path) -> dict[str, dict]:
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, ValueError):
        return {}


def save(path: Path, d: dict[str, dict]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
