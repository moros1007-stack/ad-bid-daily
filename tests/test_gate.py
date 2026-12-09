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
            ok, _ = gate.decide(ev, NOW, [RUN(1)], lambda i: JOBS(), run_id=9)
            self.assertTrue(ok, ev)

    def test_first_schedule_today_runs(self):
        ok, why = gate.decide("schedule", NOW, [], lambda i: JOBS(), run_id=9)
        self.assertTrue(ok)
        self.assertIn("첫", why)

    def test_already_mailed_today_skips(self):
        ok, why = gate.decide("schedule", NOW, [RUN(1)], lambda i: JOBS(), run_id=9)
        self.assertFalse(ok)
        self.assertIn("1", why)

    def test_mail_failed_or_skipped_runs_again(self):
        for c in ("failure", "skipped", "cancelled", None):
            ok, _ = gate.decide("schedule", NOW, [RUN(1)], lambda i, c=c: JOBS(c), run_id=9)
            self.assertTrue(ok, c)

    def test_ignores_current_run_yesterday_and_other_events(self):
        runs = [RUN(9), RUN(2, created="2026-12-08T14:59:59Z"), RUN(3, event="workflow_dispatch")]
        seen = []
        ok, _ = gate.decide("schedule", NOW, runs, lambda i: seen.append(i) or JOBS(), run_id="9")
        self.assertTrue(ok)
        self.assertEqual(seen, [])   # 볼 필요 없는 실행은 작업 목록도 조회하지 않음

    def test_before_start_hour_skips(self):
        ok, why = gate.decide("schedule", datetime(2026, 12, 9, 2, 0), [], lambda i: JOBS(), run_id=9)
        self.assertFalse(ok)
        self.assertIn("05", why)


class MainTest(unittest.TestCase):
    def run_main(self, get, event="schedule", now=NOW):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "out.txt")
            env = {"GITHUB_EVENT_NAME": event, "GITHUB_REPOSITORY": "o/r", "GITHUB_RUN_ID": "9",
                   "GITHUB_WORKFLOW_REF": "o/r/.github/workflows/daily.yml@refs/heads/main",
                   "GH_TOKEN": "tok", "GITHUB_OUTPUT": out}
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = gate.main(env, get=get, now=now)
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
        self.assertEqual(out.strip(), "run=false")
        url, params, headers = calls[0]
        self.assertTrue(url.endswith("/repos/o/r/actions/workflows/daily.yml/runs"))
        self.assertEqual(params["event"], "schedule")
        self.assertEqual(params["created"], ">=" + SINCE)
        self.assertEqual(headers["Authorization"], "Bearer tok")
        self.assertTrue(calls[1][0].endswith("/repos/o/r/actions/runs/1/jobs"))
        self.assertNotIn("tok", log)

    def test_run_when_nothing_today(self):
        code, out, _ = self.run_main(lambda url, **kw: json.dumps({"workflow_runs": []}))
        self.assertEqual((code, out.strip()), (0, "run=true"))

    def test_push_needs_no_api(self):
        def get(*a, **kw):
            raise AssertionError("조회하면 안 됨")
        code, out, _ = self.run_main(get, event="push")
        self.assertEqual((code, out.strip()), (0, "run=true"))

    def test_fails_open_on_api_error(self):
        def get(*a, **kw):
            raise SourceError("HTTP 403 (https://api.github.com/...)")
        code, out, log = self.run_main(get)
        self.assertEqual((code, out.strip()), (0, "run=true"))
        self.assertIn("::warning", log)

    def test_fails_open_on_bad_json(self):
        code, out, _ = self.run_main(lambda url, **kw: "<html>")
        self.assertEqual((code, out.strip()), (0, "run=true"))


if __name__ == "__main__":
    unittest.main()
