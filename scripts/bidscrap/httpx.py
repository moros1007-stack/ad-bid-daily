"""표준 라이브러리 기반 HTTP GET (재시도·타임아웃·키 마스킹)."""
from __future__ import annotations
import re
import time
import urllib.error
import urllib.parse
import urllib.request

UA = "bidscrap/1.0"


class SourceError(Exception):
    """수집 실패. 메시지에 인증키를 넣지 않는다."""


def mask(s: str) -> str:
    return re.sub(r"(serviceKey=)[^&\s]+", r"\1***", s, flags=re.I)


def _reason(e: urllib.error.HTTPError) -> str:
    """공공데이터포털 오류 본문(JSON/XML)의 returnAuthMsg — 예: '등록되지 않은 서비스키'(활용신청 안 됨)."""
    try:
        body = e.read(4000).decode("utf-8", errors="replace")
    except Exception:
        return ""
    m = re.search(r'"returnAuthMsg"\s*:\s*"([^"]{1,60})"', body) \
        or re.search(r"<returnAuthMsg>([^<]{1,60})</returnAuthMsg>", body)
    return m.group(1).strip() if m else ""


def get_text(url: str, params: dict | None = None, timeout: int = 30, retries: int = 2,
             headers: dict | None = None) -> str:
    full = url + ("?" + urllib.parse.urlencode(params, doseq=True) if params else "")
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(full, headers={"User-Agent": UA, **(headers or {})})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
                cs = r.headers.get_content_charset() or "utf-8"
            try:
                return raw.decode(cs)
            except (UnicodeDecodeError, LookupError):
                return raw.decode("cp949", errors="replace")
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
            why = _reason(e)
            if why:
                last += f" {why}"
            if e.code < 500:
                break
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last = type(e).__name__ + ": " + str(getattr(e, "reason", e))
        if attempt < retries:
            time.sleep(1)
    raise SourceError(mask(f"{last} ({url})"))


def data_go_items(text: str, label: str) -> tuple[list[dict], int]:
    """공공데이터포털 응답(JSON)에서 (items, totalCount). 오류면 SourceError."""
    import json
    t = (text or "").lstrip()
    if not t.startswith("{"):
        m = re.search(r"<returnAuthMsg>([^<]+)</returnAuthMsg>", t) or re.search(r"<errMsg>([^<]+)</errMsg>", t) \
            or re.search(r"<resultMsg>([^<]+)</resultMsg>", t)
        raise SourceError(f"{label} 응답 오류: {m.group(1) if m else t[:80]}")
    j = json.loads(t)
    resp = j.get("response", j)
    head = resp.get("header", {})
    code = str(head.get("resultCode", "00"))
    if code == "03":  # NO_DATA
        return [], 0
    if code not in ("00", "0", "000"):
        raise SourceError(f"{label} 응답 오류: {code} {head.get('resultMsg', '')}")
    body = resp.get("body", {}) or {}
    items = body.get("items", [])
    if isinstance(items, dict):
        items = items.get("item", [])
    if isinstance(items, dict):
        items = [items]
    if not isinstance(items, list):
        items = []
    try:
        total = int(body.get("totalCount") or len(items))
    except (TypeError, ValueError):
        total = len(items)
    return items, total
