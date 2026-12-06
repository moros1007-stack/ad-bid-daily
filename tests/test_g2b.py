import unittest
from datetime import datetime, timedelta
from tests import FIX
from bidscrap.httpx import SourceError
from bidscrap.sources.g2b import parse_g2b, fetch_g2b

def fx(n): return (FIX / n).read_text(encoding="utf-8")
KEY = "SECRETKEY123"

class G2bTest(unittest.TestCase):
    def test_parse_servc(self):
        ns = parse_g2b(fx("g2b_servc.json"))
        self.assertEqual(len(ns), 2)
        a = ns[0]
        self.assertEqual(a.uid, "g2b:R26BK00000001"); self.assertEqual(a.source, "나라장터")
        self.assertEqual(a.price, 88000000); self.assertEqual(a.close, "2026-12-12 10:00")
        self.assertEqual(a.org, "서울특별시"); self.assertTrue(a.url.startswith("https://"))
        self.assertIn("지역제한(서울특별시)", a.qual); self.assertIn("업종제한", a.qual)
        b = ns[1]
        self.assertIsNone(b.price); self.assertIsNone(b.close); self.assertEqual(b.url, "https://www.g2b.go.kr/x2")

    def test_latest_ord_wins(self):
        def get(url, params):
            if params.get("bidNtceNm") == "광고": return fx("g2b_servc.json")
            if params.get("bidNtceNm") == "전광판" and "Servc" in url: return fx("g2b_servc_ord1.json")
            return fx("g2b_empty.json")
        ns = fetch_g2b(KEY, datetime(2026, 12, 1), datetime(2026, 12, 5), get=get)
        hit = [n for n in ns if n.no == "R26BK00000001"]
        self.assertEqual(len(hit), 1); self.assertEqual(hit[0].ord, 1); self.assertEqual(hit[0].status, "정정")

    def test_single_item_dict(self):
        ns = parse_g2b(fx("g2b_single.json"))
        self.assertEqual(len(ns), 1); self.assertEqual(ns[0].no, "R26BK00000003")

    def test_empty_items_returns_empty(self):
        self.assertEqual(parse_g2b(fx("g2b_empty.json")), [])

    def test_error_xml_raises(self):
        with self.assertRaises(SourceError) as cm:
            fetch_g2b(KEY, datetime(2026, 12, 1), datetime(2026, 12, 2), get=lambda u, p: fx("g2b_error.xml"))
        self.assertIn("SERVICE_KEY", str(cm.exception)); self.assertNotIn(KEY, str(cm.exception))

    def test_windows_7days(self):
        seen = set()
        def get(url, params):
            seen.add((params["inqryBgnDt"], params["inqryEndDt"])); return fx("g2b_empty.json")
        fetch_g2b(KEY, datetime(2026, 11, 20), datetime(2026, 12, 5, 23, 59), get=get)
        self.assertEqual(len(seen), 3)
        for b, e in seen:
            span = datetime.strptime(e, "%Y%m%d%H%M") - datetime.strptime(b, "%Y%m%d%H%M")
            self.assertLessEqual(span.days, 7)

    def test_windows_within_7_calendar_dates(self):
        """2026-12-06 실측: 조회 구간이 날짜로 8일에 걸치면(25일 11:50~2일 11:49) API가 0건을 준다."""
        seen = []
        def get(url, params):
            seen.append((params["inqryBgnDt"], params["inqryEndDt"])); return fx("g2b_empty.json")
        start, end = datetime(2026, 10, 7, 11, 50), datetime(2026, 12, 6, 11, 50)
        fetch_g2b(KEY, start, end, get=get, words={"servc": ["광고"]})
        ws = sorted(seen)
        P = lambda s: datetime.strptime(s, "%Y%m%d%H%M")
        self.assertEqual(P(ws[0][0]), start); self.assertEqual(P(ws[-1][1]), end)
        for b, e in ws:
            self.assertLessEqual((P(e).date() - P(b).date()).days, 6, (b, e))
        for (b1, e1), (b2, e2) in zip(ws, ws[1:]):
            self.assertEqual(P(b2) - P(e1), timedelta(minutes=1))  # 빈틈·겹침 없음

if __name__ == "__main__":
    unittest.main()
