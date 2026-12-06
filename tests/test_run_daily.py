import unittest, tempfile, shutil, json, os
from datetime import datetime
from pathlib import Path
from tests import ROOT
from bidscrap.model import Notice
from bidscrap import store
import run_daily

NOW = datetime(2026, 12, 5, 7, 30)

def ad(uid, org="서울특별시"):
    return Notice(uid=uid, source="나라장터", no=uid, title="서울시 옥외 전광판 광고 대행", org=org, url="https://x", close="2026-12-12 10:00")

class RunDailyTest(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        shutil.copytree(ROOT / "config", self.t / "config")
        self.old = os.environ.pop("DATA_GO_KR_KEY", None)
        self.old_reg = run_daily._registry_key
        run_daily._registry_key = lambda: None  # 실제 PC에 등록된 키를 테스트가 쓰지 않도록
    def tearDown(self):
        shutil.rmtree(self.t)
        run_daily._registry_key = self.old_reg
        if self.old is not None: os.environ["DATA_GO_KR_KEY"] = self.old

    def status(self):
        return json.loads((self.t / "out" / "status.json").read_text(encoding="utf-8"))

    def test_partial_failure_keeps_going(self):
        def boom(ctx): raise RuntimeError("down")
        rc = run_daily.main(["--root", str(self.t)], now=NOW, sources={"A": lambda ctx: [ad("g2b:1")], "B": boom})
        self.assertEqual(rc, 0)
        s = self.status()
        self.assertEqual(s["status"]["A"], "정상"); self.assertTrue(s["status"]["B"].startswith("실패"))
        self.assertEqual(s["counts"]["total"], 1)
        self.assertIn("서울시 옥외 전광판 광고 대행", (self.t / "out" / "index.html").read_text(encoding="utf-8"))

    def test_all_fail_keeps_old_data(self):
        store.save(self.t / "data" / "notices.json", {f"g2b:{i}": ad(f"g2b:{i}") for i in range(3)})
        def boom(ctx): raise RuntimeError("down")
        rc = run_daily.main(["--root", str(self.t)], now=NOW, sources={"A": boom, "B": boom})
        self.assertEqual(rc, 2)
        self.assertEqual(self.status()["counts"]["total"], 3)
        self.assertTrue((self.t / "out" / "index.html").exists())

    def test_no_key(self):
        rc = run_daily.main(["--root", str(self.t)], now=NOW, sources=None, transit={})
        s = self.status()["status"]
        self.assertEqual(s["나라장터"], "실패: 인증키 없음"); self.assertEqual(s["온비드"], "실패: 인증키 없음")
        self.assertEqual(s["누리장터"], "실패: 인증키 없음")
        self.assertEqual(rc, 2)

    def test_key_from_registry_when_env_missing(self):
        run_daily._registry_key = lambda: "REGKEY"
        self.assertEqual(run_daily._read_key({}), "REGKEY")

    def test_env_key_wins_and_is_trimmed(self):
        run_daily._registry_key = lambda: "REGKEY"
        self.assertEqual(run_daily._read_key({"DATA_GO_KR_KEY": "  ENVKEY \n"}), "ENVKEY")

    def test_blank_env_falls_back_to_registry(self):
        run_daily._registry_key = lambda: "REGKEY"
        self.assertEqual(run_daily._read_key({"DATA_GO_KR_KEY": "   "}), "REGKEY")

    def test_unrelated_dropped(self):
        n = Notice(uid="g2b:9", source="나라장터", no="9", title="청사 청소 용역", org="서울특별시", url="https://x")
        run_daily.main(["--root", str(self.t)], now=NOW, sources={"A": lambda ctx: [n, ad("g2b:1")]})
        self.assertEqual(self.status()["counts"]["total"], 1)

    def test_default_now_is_kst(self):
        old = run_daily.kst_now
        run_daily.kst_now = lambda: datetime(2026, 12, 6, 6, 30)
        try:
            run_daily.main(["--root", str(self.t)], sources={"A": lambda ctx: []})
        finally:
            run_daily.kst_now = old
        self.assertEqual(self.status()["generated_at"], "2026-12-06 06:30")

    def test_transit_failure_is_uncollected_not_failed(self):
        def down(): raise TimeoutError("timed out")
        run_daily.main(["--root", str(self.t)], now=NOW, sources=None, transit={"서울교통공사": down})
        s = self.status()["status"]["서울교통공사"]
        self.assertTrue(s.startswith("미수집"), s)


class KstTest(unittest.TestCase):
    def test_kst_now_is_utc_plus_9(self):
        from datetime import timezone, timedelta
        from bidscrap.model import kst_now
        want = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=9)
        got = kst_now()
        self.assertIsNone(got.tzinfo)
        self.assertLess(abs((got - want).total_seconds()), 5)

if __name__ == "__main__":
    unittest.main()
