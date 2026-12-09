"""광고 공공입찰 데일리 — 수집·분류·누적·HTML 생성.

사용:
  python scripts/run_daily.py            # 매일 실행 (최근 3일 재조회)
  python scripts/run_daily.py --init     # 첫 적재 (최근 60일)
  python scripts/run_daily.py --sample   # 인증키 없이 샘플로 미리보기 (out/sample.html)
"""
from __future__ import annotations
import argparse
import json
import os
import sys
import urllib.parse
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bidscrap import signals as sg, store  # noqa: E402
from bidscrap.classify import classify, load_config  # noqa: E402
from bidscrap.model import kst_now  # noqa: E402
from bidscrap.render import render  # noqa: E402
from bidscrap.sources.g2b import fetch_g2b, parse_g2b  # noqa: E402
from bidscrap.sources.onbid import fetch_onbid, parse_onbid  # noqa: E402
from bidscrap.sources.nuri import fetch_nuri  # noqa: E402
from bidscrap.sources import transit as tr  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
NO_KEY = "실패: 인증키 없음"
MAX_BACK = timedelta(days=60)


def reclassify(d: dict, cfg: dict) -> dict:
    """저장된 공고도 현재 사전으로 다시 판정한다(키워드 조정이 기존 오탐에도 적용되게)."""
    out = {}
    for k, n in d.items():
        c = classify(n, cfg)
        if c is not None:
            out[k] = c
    return out


def _load_state(path: Path) -> dict:
    try:
        st = json.loads(path.read_text(encoding="utf-8"))
        return st if isinstance(st, dict) else {}
    except (OSError, ValueError):
        return {}


def _start_for(name: str, state: dict, now: datetime, init: bool) -> datetime:
    """소스별 조회 시작 시각: 마지막 성공 1일 전부터(최소 3일, 최대 60일). 기록이 없으면 60일."""
    floor = now - MAX_BACK
    last = state.get("last_success", {}).get(name)
    if init or not last:
        return floor
    try:
        last_dt = datetime.strptime(last, "%Y-%m-%d %H:%M")
    except ValueError:
        return floor
    return max(floor, min(now - timedelta(days=3), last_dt - timedelta(days=1)))


KEY_NAME = "DATA_GO_KR_KEY"
SIG_NAME = "재입찰 예고"


def _registry_key() -> str | None:
    """사용자 환경변수(HKCU\\Environment)에서 직접 읽는다.
    키를 등록한 뒤 Claude 앱을 다시 켜지 않아도 예약 실행이 키를 쓰게 하려는 것."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            v, _ = winreg.QueryValueEx(k, KEY_NAME)
        return str(v).strip() or None
    except (ImportError, OSError):
        return None


def _read_key(environ=None) -> str | None:
    env = os.environ if environ is None else environ
    return (env.get(KEY_NAME) or "").strip() or _registry_key()


def _api_sources(key: str | None) -> dict:
    if key and "%" in key:  # 포털의 Encoding 키를 넣은 경우 이중 인코딩 방지
        key = urllib.parse.unquote(key)

    def g2b(ctx):
        if not key:
            raise KeyError(NO_KEY)
        return fetch_g2b(key, ctx["start"], ctx["now"], words=ctx["cfg"].get("g2b_search"))

    def onbid(ctx):
        if not key:
            raise KeyError(NO_KEY)
        return fetch_onbid(key, ctx["start"].date(), ctx["now"].date())

    def nuri(ctx):
        if not key:
            raise KeyError(NO_KEY)
        return fetch_nuri(key, ctx["start"], ctx["now"], words=ctx["cfg"].get("nuri_search"))

    return {"나라장터": g2b, "온비드": onbid, "누리장터": nuri}


def _signal_source(key: str | None):
    """나라장터 계약정보에서 원가조사·광고료 산정 계약(재입찰 예고)을 가져온다."""
    if key and "%" in key:
        key = urllib.parse.unquote(key)

    def fn(ctx):
        if not key:
            raise KeyError(NO_KEY)
        return sg.fetch(key, ctx["start"].date(), ctx["now"].date())
    return fn


def _sample_sources() -> dict:
    fx = ROOT / "tests" / "fixtures"
    read = lambda n: (fx / n).read_text(encoding="utf-8")  # noqa: E731
    return {
        "나라장터": lambda ctx: parse_g2b(read("g2b_servc.json")) + parse_g2b(read("g2b_single.json")),
        "온비드": lambda ctx: parse_onbid(read("onbid_list.json")),
        "서울교통공사": lambda ctx: tr.fetch_seoul(
            get=lambda u, p=None: read("transit_seoul_view.html" if "View" in u else "transit_seoul_list.html"),
            sleep=lambda s: None),
        "부산교통공사": lambda ctx: tr.parse_busan(read("transit_busan_list.html")),
    }


def main(argv: list[str] | None = None, now: datetime | None = None, sources: dict | None = None,
         transit: dict | None = None, signal_source=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--init", action="store_true")
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--root", default=str(ROOT))
    a = ap.parse_args(argv)
    root = Path(a.root)
    now = now or kst_now()

    secondary: set[str] = set()  # 교통공사 게시판: 온비드가 같은 공고를 받쳐 주는 보조 출처
    if a.sample:
        srcs = _sample_sources()
    elif sources is not None:
        srcs = sources
    else:
        key = _read_key()
        srcs = _api_sources(key)
        signal_source = signal_source or _signal_source(key)
        tmap = tr.TRANSIT if transit is None else transit
        srcs.update({name: (lambda f: lambda ctx: f())(f) for name, f in tmap.items()})
        secondary = set(tmap)

    cfg = load_config(root)
    state_path = root / "data" / "state.json"
    state = {} if a.sample else _load_state(state_path)
    state.setdefault("last_success", {})
    status, incoming = {}, []
    for name, fn in srcs.items():
        ctx = {"start": _start_for(name, state, now, a.init), "now": now, "cfg": cfg}
        try:
            got = fn(ctx)
            status[name] = "정상"
            incoming += got
            state["last_success"][name] = now.strftime("%Y-%m-%d %H:%M")
        except KeyError as e:
            status[name] = str(e.args[0]) if e.args and str(e.args[0]).startswith("실패") else f"실패: {e}"
        except Exception as e:  # 한 소스 실패가 전체를 멈추지 않게
            why = str(e)[:120] or type(e).__name__
            status[name] = f"미수집: {why}" if name in secondary else f"실패: {why}"

    sig_in = []
    if signal_source is not None:  # 재입찰 예고: 공고가 아니라 따로 저장한다
        ctx = {"start": _start_for(SIG_NAME, state, now, a.init), "now": now, "cfg": cfg}
        try:
            sig_in = signal_source(ctx)
            status[SIG_NAME] = "정상"
            state["last_success"][SIG_NAME] = now.strftime("%Y-%m-%d %H:%M")
        except KeyError as e:
            status[SIG_NAME] = str(e.args[0]) if e.args and str(e.args[0]).startswith("실패") else f"실패: {e}"
        except Exception as e:
            status[SIG_NAME] = f"실패: {str(e)[:120] or type(e).__name__}"

    kept = [c for c in (classify(n, cfg) for n in incoming) if c is not None]
    data_path = root / "data" / ("sample.json" if a.sample else "notices.json")
    existing, warnings = store.load(data_path)
    merged = store.prune(store.merge(reclassify(existing, cfg), kept, now.date()), now.date())
    store.save(data_path, merged)
    sig_path = root / "data" / "signals.json"
    sig_all = sg.prune(sg.merge(sg.load(sig_path), sig_in, now.date()), now.date())
    if not a.sample:
        sg.save(sig_path, sig_all)
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")

    links = json.loads((root / "config" / "links.json").read_text(encoding="utf-8"))
    notices = sorted(merged.values(), key=lambda n: (n.close is None, n.close or ""))
    note = "샘플 데이터로 만든 미리보기입니다." if a.sample else ""
    html = render(notices, status, links, now, note=note, signals=[] if a.sample else sg.recent(sig_all, now.date()))
    out = root / "out"
    out.mkdir(parents=True, exist_ok=True)
    (out / ("sample.html" if a.sample else "index.html")).write_text(html, encoding="utf-8")
    today = now.date().isoformat()
    summary = {"generated_at": now.strftime("%Y-%m-%d %H:%M"), "status": status, "warnings": warnings,
               "counts": {"total": len(merged), "new": sum(1 for n in merged.values() if n.first_seen == today),
                          "incoming": len(incoming), "kept": len(kept),
                          "signals_new": len(sg.new_today(sig_all, now.date()))}}
    (out / ("sample_status.json" if a.sample else "status.json")).write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass
    print(json.dumps(summary, ensure_ascii=False))
    main_status = [v for k, v in status.items() if k != SIG_NAME]  # 재입찰 예고는 보조 정보라 '전체 실패' 판단에서 뺀다
    all_failed = bool(main_status) and all(v != "정상" for v in main_status)
    return 2 if all_failed else 0


if __name__ == "__main__":
    sys.exit(main())
