"""최종 검토 지적사항 재현 테스트."""
import unittest, tempfile, shutil, os, json
from datetime import datetime, timedelta
from pathlib import Path
from tests import ROOT, FIX
from bidscrap.model import Notice
from bidscrap.classify import classify, load_config
from bidscrap.sources import transit
from bidscrap.sources.g2b import fetch_g2b
from bidscrap import store
import run_daily

CFG = load_config(ROOT)
def N(title, org, demand="", source="나라장터"):
    return Notice(uid="t:1", source=source, no="1", title=title, org=org, demand_org=demand, url="https://x")

class F1_NoSilentDrop(unittest.TestCase):
    def test_ad_titles_kept(self):
        for t in ["부산광역시 시내버스 외부광고 대행 사업자 선정", "택시 표시등 광고 사업자 선정", "2027년 시정 방송 광고 대행 용역",
                  "온라인 광고 대행 용역", "유튜브 광고 집행 대행", "OO역 광고매체 사용 수익허가"]:
            self.assertIsNotNone(classify(N(t, "부산광역시" if "부산" in t else "서울교통공사"), CFG), t)
    def test_spaced_concession_is_concession(self):
        self.assertEqual(classify(N("OO역 광고매체 사용 수익허가", "서울교통공사"), CFG).kind, "사업권")
    def test_broadcast_spaced(self):
        self.assertIn("방송", classify(N("2027년 시정 방송 광고 대행 용역", "대전광역시"), CFG).media)

class F2_DateOnlyDeadline(unittest.TestCase):
    def test_busan_close_end_of_day(self):
        rows = transit.parse_busan((FIX / "transit_busan_list.html").read_text(encoding="utf-8"))
        r = [x for x in rows if x.no == "67616"][0]
        self.assertEqual(r.close, "2026-12-09 23:59")
    def test_extract_date_only(self):
        self.assertEqual(transit.extract_deadline("입찰마감일 : 2026. 12. 18."), "2026-12-18 23:59")

class F3_Lookback(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp()); shutil.copytree(ROOT / "config", self.t / "config")
    def tearDown(self): shutil.rmtree(self.t)
    def test_start_from_last_success(self):
        now = datetime(2026, 12, 5, 7, 30); seen = {}
        (self.t / "data").mkdir()
        (self.t / "data" / "state.json").write_text(json.dumps({"last_success": {"A": "2026-11-25 07:30"}}), encoding="utf-8")
        def a(ctx): seen["A"] = ctx["start"]; return []
        run_daily.main(["--root", str(self.t)], now=now, sources={"A": a})
        self.assertLessEqual(seen["A"], datetime(2026, 11, 24, 7, 30))
    def test_failure_keeps_old_last_success(self):
        now = datetime(2026, 12, 5, 7, 30)
        def boom(ctx): raise RuntimeError("x")
        run_daily.main(["--root", str(self.t)], now=now, sources={"A": lambda c: [], "B": boom})
        st = json.loads((self.t / "data" / "state.json").read_text(encoding="utf-8"))
        self.assertIn("A", st["last_success"]); self.assertNotIn("B", st["last_success"])
    def test_first_run_goes_60_days(self):
        now = datetime(2026, 12, 5, 7, 30); seen = {}
        def a(ctx): seen["A"] = ctx["start"]; return []
        run_daily.main(["--root", str(self.t)], now=now, sources={"A": a})
        self.assertEqual(seen["A"], now - timedelta(days=60))

class F4_G2bWordsFromConfig(unittest.TestCase):
    def test_words_param(self):
        used = set()
        def get(url, p): used.add(p["bidNtceNm"]); return (FIX / "g2b_empty.json").read_text(encoding="utf-8")
        fetch_g2b("K", datetime(2026, 12, 1), datetime(2026, 12, 2), get=get, words=CFG["g2b_search"])
        self.assertIn("역명부기", used); self.assertIn("게시대", used)

class F5_Reclassify(unittest.TestCase):
    def test_stored_rejected_removed_and_idempotent(self):
        good = classify(Notice(uid="onbid:1", source="온비드", no="1", title="부산교통공사 역사 상가 임대", org="부산교통공사", url="https://x"), CFG)
        bad = Notice(uid="g2b:2", source="나라장터", no="2", title="청사 청소 용역", org="서울특별시", url="https://x", media=["옥외"], kind="대행 용역")
        out = run_daily.reclassify({"onbid:1": good, "g2b:2": bad}, CFG)
        self.assertEqual(list(out), ["onbid:1"])
        self.assertEqual(out["onbid:1"].qual.count("상세 확인 필요"), 1)

class F6_ProcurementOffice(unittest.TestCase):
    def test_demand_first_for_pps(self):
        self.assertIsNone(classify(N("포항시 버스정류장 광고 대행", "조달청 대구지방조달청", "경상북도 포항시"), CFG))
        self.assertIsNone(classify(N("공주시 시정 전광판 광고", "대전지방조달청", "충청남도 공주시"), CFG))
        self.assertEqual(classify(N("시정 전광판 광고 송출", "조달청 서울지방조달청", "서울특별시 강남구"), CFG).region, "서울")

class F7_AgencyLeaseScope(unittest.TestCase):
    def O(self, t, org): return Notice(uid="o", source="온비드", no="o", title=t, org=org, url="https://x")
    def test_non_transit_agency_dropped(self):
        self.assertIsNone(classify(self.O("OO지구 근린생활시설 임대", "서울주택도시공사"), CFG))
        self.assertIsNone(classify(self.O("대극장 로비 공간 임대", "세종문화회관"), CFG))
    def test_facility_kiosk_suspect(self):
        self.assertTrue(classify(self.O("OO공원 매점 사용수익허가", "부산시설공단"), CFG).suspect)

if __name__ == "__main__":
    unittest.main()
