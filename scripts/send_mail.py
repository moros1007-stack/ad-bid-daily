"""수집 결과를 메일로 보낸다 (GitHub Actions에서 매일 수집 뒤 실행).

환경변수 (GitHub 저장소 Settings → Secrets and variables → Actions 에 등록):
  MAIL_USER          보내는 Gmail 주소
  MAIL_APP_PASSWORD  Gmail 앱 비밀번호 (Google 계정 → 보안 → 앱 비밀번호)
  MAIL_TO            받는 사람, 쉼표로 구분
실행 설정이 넘겨 주는 값: PAGE_URL(페이지 주소), STATUS_JSON(출처별 수집 상태)
세 가지 메일 설정 중 하나라도 없으면 보내지 않고 넘어간다.
"""
from __future__ import annotations
import json
import os
import re
import smtplib
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bidscrap import mail, signals as sg, store  # noqa: E402
from bidscrap.model import kst_now  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def main(environ=None, smtp_factory=smtplib.SMTP_SSL, now: datetime | None = None, notices=None,
         root: Path = ROOT, signals=None) -> int:
    env = os.environ if environ is None else environ
    user = (env.get("MAIL_USER") or "").strip()
    pw = (env.get("MAIL_APP_PASSWORD") or "").replace(" ", "").strip()
    to = [a for a in re.split(r"[,;\s]+", env.get("MAIL_TO") or "") if a]
    if not (user and pw and to):
        print("::notice title=메일::메일 설정(MAIL_USER·MAIL_APP_PASSWORD·MAIL_TO)이 없어 보내지 않음")
        return 0
    if notices is None:
        d, _ = store.load(root / "data" / "notices.json")
        notices = list(d.values())
    try:
        status = json.loads(env.get("STATUS_JSON") or "{}")
    except ValueError:
        status = {}
    now = now or kst_now()
    if signals is None:
        signals = sg.new_today(sg.load(root / "data" / "signals.json"), now.date())
    msg = mail.build(notices, status if isinstance(status, dict) else {}, now, env.get("PAGE_URL") or "", signals=signals)
    msg["From"] = f"광고 공공입찰 데일리 <{user}>"
    msg["To"] = ", ".join(to)
    try:
        with smtp_factory("smtp.gmail.com", 465) as s:
            s.login(user, pw)
            s.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        print("::error title=메일::Gmail 로그인 실패 — MAIL_USER와 앱 비밀번호(MAIL_APP_PASSWORD)를 확인하세요")
        return 1
    except Exception as e:  # 받는 사람 주소 등은 기록에 남기지 않음
        print(f"::error title=메일::발송 실패 ({type(e).__name__})")
        return 1
    print(f"::notice title=메일::메일 발송 완료: 받는 사람 {len(to)}명 · {msg['Subject']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
