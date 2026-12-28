"""수집 전에 공공데이터포털(apis.data.go.kr)에 연결되는지 확인한다.

GitHub가 빌려주는 서버에 따라 포털 연결이 처음부터 끝까지 안 되는 때가 있다(2026-12 기준 19일 중 7일).
같은 서버에서는 기다려도 풀리지 않아, 안 되면 수집을 건너뛰고 다음 작업(새 서버)으로 넘긴다.
결과(GITHUB_OUTPUT): go=이 서버에서 수집할지, next=새 서버로 넘길지.
LAST=true 면 넘길 곳이 없으므로 연결이 안 돼도 수집한다(교통공사 게시판과 페이지·메일은 그대로 나가게).
"""
from __future__ import annotations
import os
import socket
import sys
import time

HOST = "apis.data.go.kr"
TRIES = 3
TIMEOUT = 10


def _connect() -> None:
    socket.create_connection((HOST, 443), timeout=TIMEOUT).close()


def main(environ=None, connect=_connect, sleep=time.sleep) -> int:
    env = os.environ if environ is None else environ
    last = (env.get("LAST") or "").lower() == "true"
    ok, why = False, ""
    for i in range(TRIES):
        try:
            connect()
            ok = True
            break
        except OSError as e:  # TimeoutError 포함
            why = type(e).__name__
        if i < TRIES - 1:
            sleep(2)
    if ok:
        print("::notice title=포털 연결::정상")
    else:
        print(f"::warning title=포털 연결::연결 안 됨({why}) — {'마지막 시도라 나머지만 수집' if last else '새 서버에서 다시 시도'}")
    go = ok or last
    if env.get("GITHUB_OUTPUT"):
        with open(env["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"go={str(go).lower()}\nnext={str(not go).lower()}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
