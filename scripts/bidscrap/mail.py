"""매일 아침 메일 본문: 오늘 신규 + 3일 안 마감 + 재입찰 예고(새로 잡힌 원가조사 계약) + 수집 문제."""
from __future__ import annotations
import html
import re
from datetime import datetime
from email.message import EmailMessage

from .model import Notice

WD = "월화수목금토일"
SOON_DAYS = 3


def _dt(s: str | None) -> datetime | None:
    try:
        return datetime.strptime(s, "%Y-%m-%d %H:%M") if s else None
    except ValueError:
        return None


def _md(d: datetime) -> str:
    return f"{d.month}/{d.day}({WD[d.weekday()]})"


def _active(n: Notice, now: datetime) -> bool:
    """마감일이 없으면 개찰일로 판단한다(나라장터가 마감일 없이 개찰일만 주는 공고가 있음)."""
    c = _dt(n.close) or _dt(n.open_)
    return not n.suspect and n.status != "취소" and (c is None or c >= now)


def _by_close(n: Notice):
    c = _dt(n.close)
    return (c is None, c or datetime.max)


def pick(notices: list[Notice], now: datetime) -> tuple[list[Notice], list[Notice]]:
    """(오늘 신규, 오늘 신규를 뺀 3일 안 마감). 제외 의심·취소·마감 지난 공고는 뺀다."""
    today = now.date().isoformat()
    act = [n for n in notices if _active(n, now)]
    new = sorted((n for n in act if n.first_seen == today), key=_by_close)
    soon = sorted((n for n in act if n.first_seen != today and _dt(n.close)
                   and (_dt(n.close).date() - now.date()).days <= SOON_DAYS), key=_by_close)
    return new, soon


def _won(v: int | None) -> str:
    if v is None:
        return "금액 미정"
    if v >= 100_000_000:
        return f"{v / 1e8:.1f}".rstrip("0").rstrip(".") + "억"
    return f"{round(v / 1e4):,}만"


def _dday(n: Notice, now: datetime) -> str:
    c = _dt(n.close)
    if c is None:
        return "미정"
    d = (c.date() - now.date()).days
    return "D-day" if d == 0 else f"D-{d}"


def _meta(n: Notice) -> str:
    c = _dt(n.close)
    parts = [n.org, "·".join(n.media) or (n.kind or ""), _won(n.price),
             f"마감 {_md(c)} {c:%H:%M}" if c else "마감 미정", n.source]
    return " · ".join(p for p in parts if p)


def _tag(n: Notice) -> str:
    return "민간" if n.source == "누리장터" else ""


def _safe(u: str) -> str:
    return u if isinstance(u, str) and u.lower().startswith(("http://", "https://")) else ""


SIG_NOTE = "광고 사업권을 다시 입찰하기 전에 기관이 적정 광고료를 산정하는 계약입니다. 2025~2026년 사례에서는 이 계약 뒤 2~6주 안에 온비드 개찰이 있었습니다."


def _sig_md(s: dict) -> str:
    d = (s.get("date") or "")[:10]
    try:
        return _md(datetime.strptime(d, "%Y-%m-%d"))
    except ValueError:
        return d or "날짜 미상"


def _sig_meta(s: dict) -> str:
    parts = [s.get("org"), f"계약 {_sig_md(s)}", _won(s.get("amount")) if s.get("amount") else "", s.get("who")]
    return " · ".join(p for p in parts if p)


MAIN = ("나라장터", "온비드", "누리장터")   # 공공데이터포털에서 받는 공고 출처
NONE_NEW = "오늘 새로 올라온 공고가 없습니다."
UNKNOWN_NEW = "공공데이터포털에 연결되지 않아 새 공고를 확인하지 못했습니다. 다음 실행에서 밀린 날짜까지 다시 조회합니다."


def _down(status: dict[str, str]) -> bool:
    """공고 출처 세 곳을 모두 못 받았는지 — 이때 '신규 0건'은 '없음'이 아니라 '모름'이다."""
    return all(status.get(n, "정상") != "정상" for n in MAIN)


def _why(v: str) -> str:
    """상태 문구에서 긴 주소를 떼고 시간 초과를 우리말로."""
    v = re.sub(r"\s*\(https?://\S*$", "", v)
    return re.sub(r"(URLError|TimeoutError): .*timed out", "연결 시간 초과", v)


def _text(new, soon, problems, now, page_url, sig=(), none_new=NONE_NEW) -> str:
    def rows(ns):
        return "\n".join(f"[{_dday(n, now)}] {('[' + _tag(n) + '] ') if _tag(n) else ''}{n.title}\n"
                         f"    {_meta(n)}\n    {_safe(n.url)}" for n in ns)
    out = [f"광고 공공입찰 데일리 — {_md(now)} {now:%H:%M} 기준", f"전체 보기: {page_url}", "",
           f"■ 오늘 새로 올라온 공고 {len(new)}건", rows(new) or none_new, "",
           f"■ 3일 안에 마감 {len(soon)}건", rows(soon) or "3일 안에 마감되는 공고가 없습니다."]
    if sig:
        out += ["", f"■ 재입찰 예고(원가조사 계약) {len(sig)}건", SIG_NOTE]
        out += ["\n    ".join([f"[원가조사] {s.get('title')}", _sig_meta(s), _safe(s.get("url"))]) for s in sig]
    if problems:
        out += ["", "■ 수집 문제"] + [f"{k}: {v}" for k, v in problems]
    out += ["", "제외 의심 공고와 지역·매체별 보기는 페이지에서 확인하세요."]
    return "\n".join(out) + "\n"


def _html(new, soon, problems, now, page_url, sig=(), none_new=NONE_NEW) -> str:
    e = html.escape

    def row(n):
        url = _safe(n.url)
        title = e(n.title)
        title = f'<a href="{e(url, quote=True)}" style="color:#10223a;font-weight:700;text-decoration:none">{title}</a>' if url \
            else f'<b>{title}</b>'
        tag = f'<span style="background:#eef6fc;color:#0b1d33;border-radius:4px;padding:1px 6px;font-size:12px;margin-right:4px">{_tag(n)}</span>' \
            if _tag(n) else ""
        hot = "#b34700" if _dday(n, now) in ("D-day", "D-1", "D-2", "D-3") else "#4b5d72"
        td = 'padding:10px 0;border-bottom:1px solid #e3ebf2;vertical-align:top'
        return (f'<tr><td width="60" style="{td};font-weight:700;color:{hot};white-space:nowrap">{e(_dday(n, now))}</td>'
                f'<td style="{td}">{tag}{title}<div style="color:#4b5d72;font-size:13px;margin-top:2px">{e(_meta(n))}</div></td></tr>')

    def section(head, ns, empty):
        body = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse">'
                f'{"".join(row(n) for n in ns)}</table>') if ns else f'<p style="color:#4b5d72">{empty}</p>'
        return f'<h2 style="font-size:17px;margin:24px 0 4px">{head} {len(ns)}건</h2>{body}'

    def sig_section():
        if not sig:
            return ""
        td = 'padding:10px 0;border-bottom:1px solid #e3ebf2;vertical-align:top'
        rows_ = []
        for s in sig:
            url = _safe(s.get("url"))
            t = e(s.get("title") or "")
            t = f'<a href="{e(url, quote=True)}" style="color:#10223a;font-weight:700;text-decoration:none">{t}</a>' if url else f'<b>{t}</b>'
            rows_.append(f'<tr><td width="60" style="{td};font-weight:700;color:#0b6fa8;white-space:nowrap">예고</td>'
                         f'<td style="{td}">{t}<div style="color:#4b5d72;font-size:13px;margin-top:2px">{e(_sig_meta(s))}</div></td></tr>')
        return (f'<h2 style="font-size:17px;margin:24px 0 4px">재입찰 예고(원가조사 계약) {len(sig)}건</h2>'
                f'<p style="color:#4b5d72;font-size:13px;margin:0 0 4px">{e(SIG_NOTE)}</p>'
                f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse">{"".join(rows_)}</table>')

    prob = ""
    if problems:
        prob = ('<h2 style="font-size:17px;margin:24px 0 4px">수집 문제</h2><ul style="color:#c4221b;padding-left:18px">'
                + "".join(f"<li>{e(k)}: {e(v)}</li>" for k, v in problems) + "</ul>")
    link = e(page_url, quote=True)
    return (f'<!DOCTYPE html><html lang="ko"><body style="margin:0;background:#ffffff">'
            f'<div style="max-width:680px;margin:0 auto;padding:20px;font-family:\'Malgun Gothic\',sans-serif;color:#10223a;font-size:15px;line-height:1.5">'
            f'<div style="background:#4fb3e8;color:#0b1d33;border-radius:10px;padding:16px 18px">'
            f'<div style="font-size:20px;font-weight:700">광고 공공입찰 데일리</div>'
            f'<div>{e(_md(now))} {now:%H:%M} 기준 · 오늘 신규 {len(new)}건 · 3일 내 마감 {len(soon)}건</div>'
            f'<a href="{link}" style="display:inline-block;margin-top:10px;background:#0b1d33;color:#ffffff;border-radius:6px;padding:7px 14px;text-decoration:none;font-weight:700">전체 페이지 열기</a></div>'
            f'{section("오늘 새로 올라온 공고", new, none_new)}'
            f'{section("3일 안에 마감", soon, "3일 안에 마감되는 공고가 없습니다.")}'
            f'{sig_section()}{prob}<p style="color:#4b5d72;font-size:13px;margin-top:24px">제외 의심 공고와 지역·매체별 보기는 '
            f'<a href="{link}">페이지</a>에서 확인하세요.</p></div></body></html>')


def build(notices: list[Notice], status: dict[str, str], now: datetime, page_url: str,
          signals=None) -> EmailMessage:
    """signals: 오늘 새로 잡힌 재입찰 예고(원가조사 계약) 목록. 없으면 그 칸을 빼고 제목도 그대로."""
    new, soon = pick(notices, now)
    sig = list(signals or [])
    problems = [(k, _why(v)) for k, v in status.items() if v != "정상"]
    down = _down(status)
    none_new = UNKNOWN_NEW if down else NONE_NEW
    head = "새 공고 확인 못 함(공공데이터포털 연결 실패)" if down and not new else f"신규 {len(new)}건"
    msg = EmailMessage()
    msg["Subject"] = (f"[광고입찰] {_md(now)} {head} · {SOON_DAYS}일 내 마감 {len(soon)}건"
                      + (f" · 재입찰 예고 {len(sig)}건" if sig else ""))
    msg.set_content(_text(new, soon, problems, now, page_url, sig, none_new))
    msg.add_alternative(_html(new, soon, problems, now, page_url, sig, none_new), subtype="html")
    return msg
