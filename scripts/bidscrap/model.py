"""공통 공고 레코드와 날짜 파싱."""
from __future__ import annotations
import re
from dataclasses import dataclass, field, asdict, fields
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))


def kst_now() -> datetime:
    """한국시간(UTC+9, 서머타임 없음). GitHub 서버처럼 시간대가 UTC인 곳에서도 같은 값."""
    return datetime.now(KST).replace(tzinfo=None)



@dataclass
class Notice:
    uid: str
    source: str
    no: str
    title: str
    org: str
    url: str
    ord: int = 0
    demand_org: str = ""
    posted: str | None = None
    close: str | None = None
    open_: str | None = None
    price: int | None = None
    qual: str = ""
    status: str = "정상"
    region: str | None = None
    media: list[str] = field(default_factory=list)
    kind: str | None = None
    suspect: bool = False
    first_seen: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Notice":
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in names})


def parse_dt(s) -> str | None:
    """여러 날짜 형식을 'YYYY-MM-DD HH:MM'(KST)으로 통일."""
    if not s:
        return None
    digits = re.sub(r"\D", "", str(s))
    if len(digits) >= 12:
        d = digits[:12]
    elif len(digits) == 8:
        d = digits + "0000"
    else:
        return None
    return f"{d[0:4]}-{d[4:6]}-{d[6:8]} {d[8:10]}:{d[10:12]}"


def parse_close(s) -> str | None:
    """마감일시용: 시각 없이 날짜만 있으면 그날 23:59로 본다(당일 아침에 '마감' 처리되지 않게)."""
    if not s:
        return None
    digits = re.sub(r"\D", "", str(s))
    if len(digits) == 8:
        return f"{digits[0:4]}-{digits[4:6]}-{digits[6:8]} 23:59"
    return parse_dt(s)


def to_int(v) -> int | None:
    if v is None:
        return None
    s = re.sub(r"[^\d.]", "", str(v))
    if not s:
        return None
    try:
        n = int(float(s))
    except ValueError:
        return None
    return n or None
