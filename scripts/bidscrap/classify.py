"""지역·매체·유형·잡음 판정. 단어 사전은 config/keywords.json, 지역은 config/regions.json."""
from __future__ import annotations
import json
from dataclasses import replace
from pathlib import Path

from .model import Notice

API_SOURCES = ("나라장터", "온비드", "누리장터")
PRIVATE_SOURCES = ("누리장터",)


def load_config(root: Path) -> dict:
    root = Path(root)
    cfg = json.loads((root / "config" / "keywords.json").read_text(encoding="utf-8"))
    cfg.update(json.loads((root / "config" / "regions.json").read_text(encoding="utf-8")))
    return cfg


def _hit(w: str, text: str) -> bool:
    """띄어쓰기 차이('방송 광고'/'방송광고', '사용 수익허가')를 무시하고 포함 여부 확인.
    두 글자 단어는 붙여 비교하지 않는다('이송 출동'→'송출' 같은 오탐, 2026-12-06 실데이터)."""
    if w in text:
        return True
    c = w.replace(" ", "")
    return len(c) >= 3 and c in text.replace(" ", "")


def _text(n: Notice, cfg: dict) -> str:
    """판정용 제목: '부광고등학교'처럼 단어 속에 '광고'가 끼는 부분을 지운다(config text_strip)."""
    t = n.title or ""
    for w in cfg.get("text_strip", []):
        t = t.replace(w, " ")
    return t


def _suspect(text: str, cfg: dict) -> bool:
    """제외 의심: 광고 매체가 아닐 가능성이 큰 공고. 전광판 장비 구매·유지관리는 제목에 광고·매체가 없을 때만."""
    if _any(cfg["exclude"], text):
        return True
    return _any(cfg.get("hardware_exclude", []), text) and not _any(cfg.get("ad_strong", []), text)


def _any(words, text: str) -> bool:
    return any(_hit(w, text) for w in words)


def _match_region(text: str, cfg: dict) -> str | None:
    if not text:
        return None
    regions = cfg["regions"]
    # 통합된 시(2026 전남광주통합특별시): 통합시 이름을 지운 나머지에 전남 쪽 단어가 있으면 범위 밖,
    # 없으면(광주청사·광주 자치구·본청·이름으로 알 수 없는 산하기관) 그 지역. config regions.<지역>.merged
    for name, r in regions.items():
        m = r.get("merged")
        if m and any(x in text for x in m["names"]):
            rest = text
            for x in m["names"]:
                rest = rest.replace(x, " ")
            return None if any(w in rest for w in m["exclude"]) else name
    for name, r in regions.items():
        if any(a in text for a in r["agencies"]):
            return name
    aliases = sorted(((a, name) for name, r in regions.items() for a in r["aliases"] + r.get("districts", [])),
                     key=lambda x: -len(x[0]))
    for a, name in aliases:
        if a in text:
            return name
    return None


def region_of(org: str, demand_org: str, title: str, cfg: dict) -> str | None:
    org, demand_org = org or "", demand_org or ""
    # 조달청(지방조달청 포함)이 대신 낸 공고는 수요기관이 실제 발주처다
    owner = demand_org if "조달청" in org else org
    for t in ((demand_org,) if "조달청" in org else (org, demand_org)):
        r = _match_region(t, cfg)
        if r:
            return r
    if any(owner.startswith(p) for p in cfg.get("non_target_prefixes", [])):
        return None
    return _match_region(title, cfg)


def _national(n: Notice, text: str, cfg: dict) -> str | None:
    """지역이 안 잡히는 전국 기관의 광고대행 공고 → '전국'. 다른 시·도 기관·제목이거나 대행 단어가 없으면 버린다.
    조달청이 대신 낸 공고는 지방조달청 이름(예: 강원지방조달청) 대신 수요기관을 본다."""
    owner = n.demand_org if "조달청" in (n.org or "") else f"{n.org or ''} {n.demand_org or ''}"
    if any((owner or "").strip().startswith(p) for p in cfg.get("non_target_prefixes", [])):
        return None
    if any(w in f"{owner} {text}" for w in cfg.get("other_region_words", [])):
        return None
    return "전국" if _any(cfg.get("national_words", []), text) else None


def _media(text: str, cfg: dict) -> list[str]:
    amb, co = set(cfg["ambiguous"]), cfg["cooccur"]
    out = []
    for bucket, words in cfg["media"].items():
        for w in words:
            if not _hit(w, text):
                continue
            if w in amb and not any(c != w and _hit(c, text) for c in co):
                continue
            out.append(bucket)
            break
    return out


def _lease_rule(n: Notice, text: str, cfg: dict) -> Notice | None:
    """온비드: 교통공사·시설공단 임대 공고는 제목에 광고 단어가 없어도 누락 방지용으로 '제외 의심'에 남긴다."""
    if n.source != "온비드" or not any(w in (n.org or "") for w in cfg.get("lease_agency_words", [])):
        return None
    region = region_of(n.org, n.demand_org, text, cfg)
    if not region:
        return None
    qual = n.qual if "상세 확인 필요" in (n.qual or "") else (n.qual + ", " if n.qual else "") + "상세 확인 필요"
    # 실데이터(12/6) 확인: 실제 광고 공고는 모두 제목에 '광고'가 있었음 → 광고 단어 없는 임대는 '제외 의심' 탭으로
    return replace(n, region=region, media=["옥외"], kind="사업권", qual=qual, suspect=True)


def _classify_private(n: Notice, text: str, cfg: dict) -> Notice | None:
    """민간(누리장터): 전국 대상, 광고 핵심 단어가 있어야 하고, 분양대행·채용·영상 제작 등은 '제외 의심'."""
    if not _any(cfg["ad_core"], text):
        return None
    media = _media(text, cfg) or [cfg.get("fallback_media", "기타")]
    region = (_match_region(n.org, cfg) or _match_region(text, cfg) or _match_region(n.demand_org, cfg)
              or cfg.get("private_region_other", "그 외"))
    suspect = _suspect(text, cfg) or _any(cfg.get("private_exclude", []), text)
    return replace(n, region=region, media=media, kind="민간", suspect=suspect)


def classify(n: Notice, cfg: dict) -> Notice | None:
    text = _text(n, cfg)
    if n.source in PRIVATE_SOURCES:
        return _classify_private(n, text, cfg)
    is_transit = n.source not in API_SOURCES
    has_core = _any(cfg["ad_core"], text)
    has_conc = _any(cfg["concession"], text)
    media = _media(text, cfg)
    if not media and is_transit and n.media:
        media = list(n.media)  # 교통공사 광고 게시판: 수집기가 매체를 미리 지정
    if not media and has_core:
        media = [cfg.get("fallback_media", "기타")]  # 광고 공고인데 매체 단어가 없으면 버리지 않는다
    if not media:
        return _lease_rule(n, text, cfg)
    if not (has_core or has_conc or is_transit):
        return None
    region = region_of(n.org, n.demand_org, text, cfg) or (None if is_transit else _national(n, text, cfg))
    if not region:
        return None
    preset = n.kind if is_transit else None
    kind = preset or ("사업권" if (has_conc or n.source == "온비드") else "대행 용역")
    return replace(n, region=region, media=media, kind=kind, suspect=_suspect(text, cfg))
