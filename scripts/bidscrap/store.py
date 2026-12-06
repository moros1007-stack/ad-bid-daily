"""누적 공고 저장소: 병합(차수·중복)·보관기간·원자적 저장."""
from __future__ import annotations
import json
import os
import re
from difflib import SequenceMatcher
import tempfile
from datetime import date, timedelta
from pathlib import Path

from .model import Notice

PRIMARY = ("나라장터", "온비드")


def load(path: Path) -> tuple[dict[str, Notice], list[str]]:
    path = Path(path)
    if not path.exists():
        return {}, []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return {k: Notice.from_dict(v) for k, v in raw.items()}, []
    except (json.JSONDecodeError, TypeError, ValueError) as e:
        bak = path.with_name(path.name + ".bak")
        os.replace(path, bak)
        return {}, [f"누적 데이터 파일이 손상되어 {bak.name}으로 옮기고 새로 시작했습니다 ({type(e).__name__})"]


def save(path: Path, d: dict[str, Notice]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({k: v.to_dict() for k, v in d.items()}, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _norm(title: str) -> str:
    return re.sub(r"[\s\W_]+", "", title or "")


_FILLER = re.compile(r"재공고|공고|입찰|부산도시철도|도시철도")


def _core(title: str) -> str:
    return _FILLER.sub("", _norm(title))


def _same_notice(a: Notice, b: Notice) -> bool:
    """출처가 달라 제목 꼬리('입찰 공고')·오탈자가 조금 다른 같은 공고인지 (같은 기관·같은 마감일 전제)."""
    if (a.org or "")[:4] != (b.org or "")[:4] or (a.close or "")[:10] != (b.close or "")[:10]:
        return False
    x, y = _core(a.title), _core(b.title)
    if not x or not y:
        return False
    return x in y or y in x or SequenceMatcher(None, x, y).ratio() >= 0.9


def merge(existing: dict[str, Notice], incoming: list[Notice], today: date) -> dict[str, Notice]:
    d = dict(existing)
    for n in incoming:
        cur = d.get(n.uid)
        if cur is None:
            n.first_seen = n.first_seen or today.isoformat()
            d[n.uid] = n
        elif n.ord >= cur.ord:
            n.first_seen = cur.first_seen or today.isoformat()
            d[n.uid] = n
    # 교통공사 자체 게시판 건이 나라장터·온비드 건과 같으면 교통공사 건을 버린다
    primary = [n for n in d.values() if n.source in PRIMARY]
    return {k: n for k, n in d.items()
            if n.source in PRIMARY or not any(_same_notice(n, p) for p in primary)}


def prune(d: dict[str, Notice], today: date) -> dict[str, Notice]:
    close_cut = (today - timedelta(days=30)).isoformat()
    open_cut = (today - timedelta(days=90)).isoformat()
    out = {}
    for k, n in d.items():
        if n.close:
            if n.close[:10] < close_cut:
                continue
        else:
            ref = (n.posted or n.first_seen or "")[:10]
            if ref and ref < open_cut:
                continue
        out[k] = n
    return out
