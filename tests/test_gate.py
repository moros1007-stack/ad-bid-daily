import contextlib, io, json, os, tempfile, unittest
from datetime import datetime
import gate
from bidscrap.httpx import SourceError

NOW = datetime(2026, 12, 9, 12, 0)          # 한국시간 낮 12시
SINCE = "2026-12-08T15:00:00Z"               # 한국시간 12/9 0시 = UTC 12/8 15시


def RUN(i, created="2026-12-08T20:23:10Z", event="schedule"):
    return {"id": i, "event": event, "created_at": created}


def JOBS(mail="success"):
    return [{"name": "gate", "conclusion": "success"}, {"name": "build", "conclusion": "success"},
            {"name": "mail", "conclusion": mail}]


class DecideTest(unittest.TestCase):
    def test_day_start_utc(self):
        self.assertEqual(gate.day_start_utc(NOW), SINCE)
        self.assertEqual(gate.day_start_utc(datetime(2026, 12, 9, 0, 5)), SINCE)

    def test_not_schedule_always_runs(self):
        for ev in ("push", "workflow_dispatch"):
            ok, _, _ = gate.decide(ev, NOW, [RUN(1)], lambda i: JOBS(), run_id=9)
            self.assertTrue(ok, ev)

    def test_first_schedule_today_runs(self):
        ok, why, _ = gate.decide("schedule", NOW, [], lambda i: JOBS(), run_id=9)
        self.assertTrue(ok)
        self.assertIn("첫", why)

    def test_already_mailed_today_skips(self):
        ok, why, _ = gate.decide("schedule", NOW, [RUN(1)], lambda i: JOBS(), run_id=9)
        self.assertFalse(ok)
        self.assertIn("1", why)

    def test_mail_failed_or_skipped_runs_again(self):
        for c in ("failure", "skipped", "cancelled", None):
            ok, _, _ = gate.decide("schedule", NOW, [RUN(1)], lambda i, c=c: JOBS(c), run_id=9)
            self.assertTrue(ok, c)

    def test_ignores_current_run_yesterday_and_other_events(self):
        runs = [RUN(9), RUN(2, created="2026-12-08T14:59:59Z"), RUN(3, event="workflow_dispatch")]
        seen = []
        ok, _, _ = gate.decide("schedule", NOW, runs, lambda i: seen.append(i) or JOBS(), run_id="9")
        self.assertTrue(ok)
        self.assertEqual(seen, [])   # 볼 필요 없는 실행은 작업 목록도 조회하지 않음

    def test_before_start_hour_skips(self):
        ok, why, _ = gate.decide("schedule", datetime(2026, 12, 9, 2, 0), [], lambda i: JOBS(), run_id=9)
        self.assertFalse(ok)
        self.assertIn("05", why)


    def test_mailed_but_portal_failed_retries(self):
        ok, why, retry = gate.decide("schedule", NOW, [RUN(1)], lambda i: JOBS(), run_id=9, portal_ok=False)
        self.assertEqual((ok, retry), (True, True))
        self.assertIn("다시", why)

    def test_first_run_is_not_retry(self):
        self.assertEqual(gate.decide("schedule", NOW, [], lambda i: JOBS(), run_id=9, portal_ok=False)[::2], (True, False))

    def test_portal_ok_today(self):
        def st(**kw): return {"last_success": kw}
        ok = "2026-12-09 09:10"
        self.assertTrue(gate.portal_ok_today(st(온비드=ok, 나라장터=ok, 누리장터=ok), NOW))
        for name in ("온비드", "나라장터", "누리장터"):   # 하나만 못 받아도 그날 다시 시도 (2026-12-29 온비드 사례)
            got = {"온비드": ok, "나라장터": ok, "누리장터": ok, name: "2026-12-08 09:00"}
            self.assertFalse(gate.portal_ok_today(st(**got), NOW), name)
        # 재입찰 예고·교통공사만 못 받은 날은 메일을 또 보내지 않는다
        self.assertTrue(gate.portal_ok_today(st(온비드=ok, 나라장터=ok, 누리장터=ok,
                                                **{"재입찰 예고": "2026-12-08 09:00", "서울교통공사": "2026-12-08 09:00"}), NOW))
        self.assertFalse(gate.portal_ok_today(st(온비드="2026-12-08 09:10", 서울교통공사="2026-12-09 09:10"), NOW))
        self.assertTrue(gate.portal_ok_today({}, NOW))   # 기록을 못 읽으면 다시 돌리지 않음(메일 반복 방지)


class MainTest(unittest.TestCase):
    def run_main(self, get, event="schedule", now=NOW, last="2026-12-09 09:10"):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "out.txt")
            env = {"GITHUB_EVENT_NAME": event, "GITHUB_REPOSITORY": "o/r", "GITHUB_RUN_ID": "9",
                   "GITHUB_WORKFLOW_REF": "o/r/.github/workflows/daily.yml@refs/heads/main",
                   "GH_TOKEN": "tok", "GITHUB_OUTPUT": out}
            state = os.path.join(d, "state.json")
            with open(state, "w", encoding="utf-8") as f:
                json.dump({"last_success": {"온비드": last}}, f)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = gate.main(env, get=get, now=now, state_path=state)
            with open(out, encoding="utf-8") as f:
                return code, f.read(), buf.getvalue()

    def test_skip_when_mailed(self):
        calls = []

        def get(url, params=None, headers=None, **kw):
            calls.append((url, params, headers))
            if url.endswith("/jobs"):
                return json.dumps({"jobs": JOBS()})
            return json.dumps({"workflow_runs": [RUN(1)]})
        code, out, log = self.run_main(get)
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "run=false\nretry=false")
        url, params, headers = calls[0]
        self.assertTrue(url.endswith("/repos/o/r/actions/workflows/daily.yml/runs"))
        self.assertEqual(params["event"], "schedule")
        self.assertEqual(params["created"], ">=" + SINCE)
        self.assertEqual(headers["Authorization"], "Bearer tok")
        self.assertTrue(calls[1][0].endswith("/repos/o/r/actions/runs/1/jobs"))
        self.assertNotIn("tok", log)

    def test_retry_when_mailed_without_portal(self):
        def get(url, **kw):
            return json.dumps({"jobs": JOBS()} if url.endswith("/jobs") else {"workflow_runs": [RUN(1)]})
        code, out, _ = self.run_main(get, last="2026-12-08 09:10")
        self.assertEqual((code, out.strip()), (0, "run=true\nretry=true"))

    def test_run_when_nothing_today(self):
        code, out, _ = self.run_main(lambda url, **kw: json.dumps({"workflow_runs": []}))
        self.assertEqual((code, out.strip()), (0, "run=true\nretry=false"))

    def test_push_needs_no_api(self):
        def get(*a, **kw):
            raise AssertionError("조회하면 안 됨")
        code, out, _ = self.run_main(get, event="push")
        self.assertEqual((code, out.strip()), (0, "run=true\nretry=false"))

    def test_fails_open_on_api_error(self):
        def get(*a, **kw):
            raise SourceError("HTTP 403 (https://api.github.com/...)")
        code, out, log = self.run_main(get)
        self.assertEqual((code, out.strip()), (0, "run=true\nretry=false"))
        self.assertIn("::warning", log)

    def test_fails_open_on_bad_json(self):
        code, out, _ = self.run_main(lambda url, **kw: "<html>")
        self.assertEqual((code, out.strip()), (0, "run=true\nretry=false"))


if __name__ == "__main__":
    unittest.main()
