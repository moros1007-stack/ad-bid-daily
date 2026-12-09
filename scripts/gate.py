"""예약 실행을 하루 한 번만 — 오늘(한국시간) 이미 메일을 보낸 예약 실행이 있으면 이번 실행은 건너뛴다.

GitHub 예약 실행은 몇 시간씩 늦거나 빠지기도 해서 하루에 여러 시각을 예약해 두고,
가장 먼저 도착한 실행만 수집·게시·메일을 하고 나머지는 여기서 멈춘다.
결과는 GITHUB_OUTPUT 에 run=true|false.
GitHub 조회가 안 되면 run=true — 메일이 빠지는 것보다 한 번 더 가는 편이 낫다.
"""
from __future__ import annotations
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bidscrap.httpx import get_text  # noqa: E402
from bidscrap.model import kst_now  # noqa: E402

API = "https://api.github.com"
START_HOUR = 5   # 한국시간 이 시각 전에 도착한 예약 실행은 전날 예약이 늦게 온 것 → 건너뜀
MAIL_JOB = "mail"


def day_start_utc(now_kst: datetime) -> str:
    """한국시간 오늘 0시를 UTC 'YYYY-MM-DDTHH:MM:SSZ'로."""
    start = now_kst.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(hours=9)
    return start.strftime("%Y-%m-%dT%H:%M:%SZ")


def decide(event: str, now_kst: datetime, runs: list[dict], jobs_of, run_id) -> tuple[bool, str]:
    """(이번 실행을 할지, 이유). runs: 오늘 생긴 예약 실행 목록, jobs_of(run_id) → 그 실행의 작업 목록."""
    if event != "schedule":
        return True, "예약 실행이 아님"
    if now_kst.hour < START_HOUR:
        return False, f"한국시간 {START_HOUR:02d}시 전 — 전날 예약이 늦게 도착한 것으로 보고 건너뜀"
    since = day_start_utc(now_kst)
    for r in runs:
        if str(r.get("id")) == str(run_id) or r.get("event") != "schedule":
            continue
        if (r.get("created_at") or "") < since:
            continue
        if any(j.get("name") == MAIL_JOB and j.get("conclusion") == "success" for j in jobs_of(r["id"])):
            return False, f"오늘 이미 메일을 보낸 예약 실행이 있음 (실행 {r['id']})"
    return True, "오늘 첫 예약 실행"


def _workflow_file(env) -> str:
    ref = (env.get("GITHUB_WORKFLOW_REF") or "").split("@")[0]
    return ref.rsplit("/", 1)[-1] or "daily.yml"


def main(environ=None, get=get_text, now: datetime | None = None) -> int:
    env = os.environ if environ is None else environ
    now = now or kst_now()
    event = env.get("GITHUB_EVENT_NAME") or ""
    repo = env.get("GITHUB_REPOSITORY") or ""
    token = env.get("GH_TOKEN") or env.get("GITHUB_TOKEN") or ""
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    def fetch(path: str, params: dict | None = None) -> dict:
        return json.loads(get(f"{API}/repos/{repo}{path}", params=params, headers=headers))

    try:
        runs: list[dict] = []
        if event == "schedule" and now.hour >= START_HOUR:
            runs = fetch(f"/actions/workflows/{_workflow_file(env)}/runs",
                         {"event": "schedule", "created": ">=" + day_start_utc(now), "per_page": 100})["workflow_runs"]
        ok, why = decide(event, now, runs, lambda i: fetch(f"/actions/runs/{i}/jobs")["jobs"],
                         env.get("GITHUB_RUN_ID"))
    except Exception as e:  # 조회 실패 → 그냥 실행 (토큰·주소는 기록하지 않음)
        ok, why = True, f"실행 기록 확인 실패({type(e).__name__}) — 그냥 실행"
        print(f"::warning title=하루 한 번 확인::{why}")
    print(f"::notice title=하루 한 번 확인::{'실행' if ok else '건너뜀'} — {why}")
    out = env.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"run={'true' if ok else 'false'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
