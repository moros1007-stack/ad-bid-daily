import unittest
from tests import FIX, ROOT
from bidscrap.sources import transit
from bidscrap.classify import classify, load_config

def fx(n): return (FIX / n).read_text(encoding="utf-8")

class TransitTest(unittest.TestCase):
    def test_parse_seoul(self):
        rows = transit.parse_seoul(fx("transit_seoul_list.html"))
        self.assertGreaterEqual(len(rows), 2)
        a = rows[0]
        self.assertEqual(a.title, "3호선 차내 행선안내기 광고대행 사업")
        self.assertEqual(a.org, "서울교통공사"); self.assertEqual(a.no, "제 2026-079호")
        self.assertTrue(a.url.startswith("http://www.seoulmetro.co.kr/kr/noticeView.do?"))
        self.assertIn("tender_seq=41134", a.url)
        self.assertEqual(a.open_, "2026-12-14 00:00")
        self.assertTrue(all(r.status != "완료" for r in rows))  # 입찰완료 행은 제외

    def test_seoul_detail_deadline(self):
        self.assertEqual(transit.extract_deadline(fx("transit_seoul_view.html")), "2026-12-11 16:00")

    def test_fetch_seoul_uses_detail(self):
        def get(url, params=None):
            return fx("transit_seoul_view.html") if "noticeView" in url else fx("transit_seoul_list.html")
        rows = transit.fetch_seoul(get=get, sleep=lambda s: None)
        self.assertEqual(rows[0].close, "2026-12-11 16:00")

    def test_parse_busan(self):
        rows = transit.parse_busan(fx("transit_busan_list.html"))
        titles = [r.title for r in rows]
        self.assertIn("부산도시철도 1호선 전동차내 음성광고 대항사업 입찰 재공고", titles)
        self.assertNotIn("부산도시철도 2호선 수영역 임대시설물 31호 임대 입찰 공고", titles)  # 광고 아닌 임대는 제외
        r = rows[titles.index("부산도시철도 1호선 전동차내 음성광고 대항사업 입찰 재공고")]
        self.assertEqual(r.close, "2026-12-09 23:59"); self.assertEqual(r.posted, "2026-12-03 00:00")
        self.assertIn("NO=67616", r.url)

    def test_parse_daejeon(self):
        html = fx("transit_daejeon_list.html") + '<tr><td class="num">999</td><td class="title subject txtL"><a title="대전 1호선 역사 광고대행 사업자 선정 입찰" href="board.do?menuIdx=356&bbsIdx=30001">대전 1호선…</a></td><td class="attach"></td><td class="reg_name"> 마케팅팀 </td><td class="reg_dt">2026-12-04</td><td class="hits">1</td></tr>'
        rows = transit.parse_daejeon(html)
        self.assertEqual([r.title for r in rows], ["대전 1호선 역사 광고대행 사업자 선정 입찰"])
        self.assertEqual(rows[0].url, "https://www.djtc.kr/kor/board.do?menuIdx=356&bbsIdx=30001")

    def test_extract_deadline_variants(self):
        self.assertEqual(transit.extract_deadline("<td>입찰마감일시</td><td>2026. 12. 18.(금) 17:00</td>"), "2026-12-18 17:00")
        self.assertEqual(transit.extract_deadline("입찰서 제출 마감 : 2026년 12월 9일 10:00까지"), "2026-12-09 10:00")
        self.assertIsNone(transit.extract_deadline("마감 일정은 추후 공지"))

    def test_classified_as_concession(self):
        cfg = load_config(ROOT)
        for r in transit.parse_busan(fx("transit_busan_list.html")) + transit.parse_seoul(fx("transit_seoul_list.html")):
            c = classify(r, cfg)
            self.assertIsNotNone(c, r.title); self.assertEqual(c.kind, "사업권"); self.assertTrue(c.media)

    def test_daejeon_default_today_is_kst(self):
        from datetime import datetime
        row = '<tr><td class="num">999</td><td class="title subject txtL"><a title="대전 1호선 역사 광고대행 사업자 선정 입찰" href="board.do?menuIdx=356&bbsIdx=30001">x</a></td><td class="reg_dt">2026-12-04</td></tr>'
        get = lambda u, p=None: row if p and "bbsIdx" not in p else ""
        old = transit.kst_now
        try:
            transit.kst_now = lambda: datetime(2099, 1, 1)
            self.assertEqual(transit.fetch_daejeon(get=get, sleep=lambda s: None), [])
            transit.kst_now = lambda: datetime(2026, 12, 6, 6, 30)
            self.assertEqual(len(transit.fetch_daejeon(get=get, sleep=lambda s: None)), 1)
        finally:
            transit.kst_now = old

if __name__ == "__main__":
    unittest.main()
