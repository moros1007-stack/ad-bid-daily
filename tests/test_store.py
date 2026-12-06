import unittest, tempfile, json
from datetime import date
from pathlib import Path
from bidscrap.model import Notice
from bidscrap import store

def N(uid, ord_=0, title="서울 지하철 광고 대행", org="서울교통공사", close="2026-12-10 10:00", source="나라장터", fs=""):
    return Notice(uid=uid, source=source, no=uid, ord=ord_, title=title, org=org, url="https://x", close=close, first_seen=fs)

T = date(2026, 12, 5)

class StoreTest(unittest.TestCase):
    def test_first_seen_preserved(self):
        d = store.merge({"a": N("a", fs="2026-12-01")}, [N("a")], T)
        self.assertEqual(d["a"].first_seen, "2026-12-01")
        d = store.merge({}, [N("b")], T)
        self.assertEqual(d["b"].first_seen, "2026-12-05")

    def test_higher_ord_replaces(self):
        d = store.merge({"a": N("a", 1, title="새 제목", fs="2026-12-01")}, [N("a", 0, title="옛 제목")], T)
        self.assertEqual(d["a"].title, "새 제목")
        d = store.merge(d, [N("a", 2, title="정정 제목")], T)
        self.assertEqual(d["a"].title, "정정 제목"); self.assertEqual(d["a"].first_seen, "2026-12-01")

    def test_cross_source_dedupe(self):
        a = N("onbid:1", title="3호선 차내 행선안내기 광고대행 사업", source="온비드")
        b = N("seoul:9", title="3호선 차내 행선안내기 광고대행(사업)", source="서울교통공사")
        d = store.merge({}, [b, a], T)
        self.assertEqual(list(d), ["onbid:1"])

    def test_prune_30_days(self):
        d = {"old": N("old", close="2026-11-04 10:00"), "keep": N("keep", close="2026-11-06 10:00"),
             "noclose_old": N("noclose_old", close=None), "noclose_new": N("noclose_new", close=None)}
        d["noclose_old"].posted = "2026-08-01 00:00"; d["noclose_new"].posted = "2026-11-01 00:00"
        out = store.prune(d, T)
        self.assertEqual(sorted(out), ["keep", "noclose_new"])

    def test_missing_file(self):
        with tempfile.TemporaryDirectory() as t:
            d, warn = store.load(Path(t) / "none.json")
            self.assertEqual(d, {}); self.assertEqual(warn, [])

    def test_corrupt_file_backed_up(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "n.json"; p.write_text("{broken", encoding="utf-8")
            d, warn = store.load(p)
            self.assertEqual(d, {}); self.assertTrue(warn); self.assertTrue((Path(t) / "n.json.bak").exists())

    def test_save_roundtrip(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "n.json"; store.save(p, {"a": N("a", fs="2026-12-01")})
            d, _ = store.load(p); self.assertEqual(d["a"].first_seen, "2026-12-01")

if __name__ == "__main__":
    unittest.main()


class FuzzyDedupeTest(unittest.TestCase):
    """2026-12-06 실데이터: 부산교통공사 게시판과 온비드에 같은 공고가 제목만 조금 다르게 올라옴."""
    PAIRS = [
        ("부산도시철도 업무부적합 임대시설물 래핑광고 대행사업", "업무부적합 임대시설물 래핑광고 대행사업 입찰 공고", "2026-12-04"),
        ("부산도시철도 1호선 외부 출입구 계단 상단 조명 광고대행사업", "부산도시철도 1호선 외부 출입구 계단 상단 조명 광고대행사업 입찰 공고", "2026-12-07"),
        ("부산도시철도 1호선 전동차내 음성광고 대행사업 재공고 입찰", "부산도시철도 1호선 전동차내 음성광고 대항사업 입찰 재공고", "2026-12-09"),
    ]

    def test_transit_copy_of_onbid_dropped(self):
        inc = []
        for i, (a, b, day) in enumerate(self.PAIRS):
            inc.append(N(f"onbid:{i}", title=a, org="부산교통공사", close=f"{day} 16:00", source="온비드"))
            inc.append(N(f"busan:{i}", title=b, org="부산교통공사", close=f"{day} 23:59", source="부산교통공사"))
        d = store.merge({}, inc, T)
        self.assertEqual(sorted(d), ["onbid:0", "onbid:1", "onbid:2"])

    def test_different_ad_items_kept(self):
        inc = [N("onbid:1", title="부산도시철도 1호선 전동차내 음성광고 대행사업", org="부산교통공사", close="2026-12-09 16:00", source="온비드"),
               N("busan:1", title="부산도시철도 2호선 역사 조명광고 대행사업", org="부산교통공사", close="2026-12-09 23:59", source="부산교통공사")]
        self.assertEqual(sorted(store.merge({}, inc, T)), ["busan:1", "onbid:1"])
