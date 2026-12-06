import unittest
from tests import ROOT
from bidscrap.model import Notice, parse_dt
from bidscrap.classify import classify, load_config

CFG = load_config(ROOT)

def N(title, org, source="나라장터", demand=""):
    return Notice(uid="t:1", source=source, no="1", title=title, org=org, demand_org=demand, url="https://x")

class ClassifyTest(unittest.TestCase):
    def test_ad_service_seoul(self):
        n = classify(N("서울특별시 시정홍보 옥외전광판 광고 송출 대행", "서울특별시"), CFG)
        self.assertEqual(n.region, "서울")
        self.assertIn("옥외", n.media); self.assertIn("방송", n.media)
        self.assertEqual(n.kind, "대행 용역"); self.assertFalse(n.suspect)

    def test_history_not_station(self):
        self.assertIsNone(classify(N("부산 근현대 역사 자료 조사 용역", "부산광역시"), CFG))

    def test_app_dev_excluded(self):
        self.assertIsNone(classify(N("대구시 민원 앱 고도화 용역", "대구광역시"), CFG))

    def test_station_ad_concession(self):
        n = classify(N("2호선 역사 내 디지털 광고매체 사용수익허가", "서울교통공사"), CFG)
        self.assertEqual(n.region, "서울"); self.assertIn("옥외", n.media); self.assertEqual(n.kind, "사업권")

    def test_exclude_marks_suspect(self):
        n = classify(N("인천시 홍보영상 제작 및 방송광고 송출", "인천광역시"), CFG)
        self.assertIsNotNone(n); self.assertTrue(n.suspect)

    def test_out_of_region(self):
        self.assertIsNone(classify(N("경기도 버스정류장 광고 대행", "경기도"), CFG))

    def test_gwangju_gyeonggi(self):
        self.assertIsNone(classify(N("시정 전광판 광고 운영", "경기도 광주시"), CFG))
        self.assertEqual(classify(N("시정 전광판 광고 운영", "광주광역시 북구"), CFG).region, "광주")

    def test_parse_dt(self):
        for s in ["2026-12-05 10:00:00", "2026-12-05 10:00", "202612051000"]:
            self.assertEqual(parse_dt(s), "2026-12-05 10:00")
        self.assertEqual(parse_dt("20261205"), "2026-12-05 00:00")
        self.assertIsNone(parse_dt("")); self.assertIsNone(parse_dt(None))

if __name__ == "__main__":
    unittest.main()


class RealOnbidTitlesTest(unittest.TestCase):
    """2026-12-06 온비드 웹에서 확인한 실제 광고 공고 제목 — 매체가 '기타'가 아니라 '옥외'여야 함."""
    def test_real_titles_are_outdoor(self):
        from pathlib import Path as _P
        from bidscrap.model import Notice as _N
        from bidscrap.classify import classify as _c, load_config as _l
        cfg = _l(ROOT)
        cases = [("3호선 PSD 액자 광고대행 입찰공고", "대구교통공사", "대구"),
                 ("잠실지하광장 지하도상가 내 천장방향안내 광고 사용권자 선정", "서울시설공단", "서울"),
                 ("울산공항 광고물 운영자 선정", "한국공항공사 울산공항", "울산")]
        for t, o, reg in cases:
            r = _c(_N(uid="onbid:x", source="온비드", no="x", title=t, org=o, url="u"), cfg)
            self.assertIsNotNone(r, t)
            self.assertEqual((r.region, r.media), (reg, ["옥외"]), t)
