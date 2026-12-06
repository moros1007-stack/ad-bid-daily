import unittest, os, json, re
from datetime import datetime
from bidscrap.model import Notice
from bidscrap.render import render

GEN = datetime(2026, 12, 5, 7, 30)

def N(uid, **kw):
    base = dict(uid=uid, source="나라장터", no=uid, title="서울시 옥외 전광판 광고 대행", org="서울특별시", url="https://www.g2b.go.kr/x",
                close="2026-12-12 10:00", price=88000000, region="서울", media=["옥외"], kind="대행 용역", first_seen="2026-12-05")
    base.update(kw); return Notice(**base)

def data_of(html):
    m = re.search(r'<script type="application/json" id="data">(.*?)</script>', html, re.S)
    return json.loads(m.group(1))

class RenderTest(unittest.TestCase):
    def test_contains_title_and_counts(self):
        h = render([N("a"), N("b", first_seen="2026-12-01"), N("c", close="2026-12-06 10:00")], {"나라장터": "정상"}, [], GEN)
        self.assertIn("<title>광고 공공입찰 데일리</title>", h)
        d = data_of(h)
        self.assertEqual(d["generated_at"], "2026-12-05 07:30")
        self.assertEqual(sum(1 for r in d["rows"] if r["new"]), 2)

    def test_script_injection_escaped(self):
        h = render([N("x", title='</script><b>x</b>&"')], {}, [], GEN)
        self.assertNotIn("</script><b>", h)
        self.assertEqual(data_of(h)["rows"][0]["title"], '</script><b>x</b>&"')

    def test_missing_price_and_close(self):
        h = render([N("p", price=None, close=None)], {}, [], GEN)
        r = data_of(h)["rows"][0]
        self.assertIsNone(r["price"]); self.assertIsNone(r["close"])

    def test_failed_source_shown(self):
        h = render([], {"온비드": "실패: 인증키 없음", "나라장터": "정상"}, [{"name": "대구<교통>", "url": "https://x"}], GEN)
        self.assertIn("실패: 인증키 없음", h); self.assertIn("대구&lt;교통&gt;", h)

    def test_noindex(self):
        self.assertIn('<meta name="robots" content="noindex, nofollow">', render([], {}, [], GEN))

    def test_no_close_uses_opening_time(self):
        # 마감일이 없으면 개찰일이 지났는지로 '마감' 탭을 가른다
        h = render([N("a", close=None, open_="2026-12-03 12:00")], {}, [], GEN)
        self.assertEqual(data_of(h)["rows"][0]["open"], "2026-12-03 12:00")
        self.assertIn("r.close ? pdt(r.close) < now : (r.open && pdt(r.open) < now)", h)

    def test_explains_nationwide_region(self):
        h = render([], {}, [], GEN)
        self.assertIn("전국 기관의 광고대행", h)
        self.assertIn("'전국'은", h)

    def test_uncollected_source_is_warning_not_failure(self):
        h = render([], {"서울교통공사": "미수집: timed out", "온비드": "정상"}, [], GEN)
        self.assertIn('class="chip warn"', h)
        self.assertNotIn("chip bad", h)

    def test_private_tab(self):
        h = render([N("a"), N("nuri:1", source="누리장터", region="그 외", kind="민간", title="승강기광고 관리대행")], {}, [], GEN)
        self.assertIn('data-tab="private"', h); self.assertIn("민간(누리장터)", h)
        self.assertIn("<option>민간</option>", h)
        self.assertRegex(h, r"r\.source === '누리장터' \? 'private'")

    def test_no_key_leak(self):
        os.environ["DATA_GO_KR_KEY"] = "LEAKCHECK987"
        try:
            h = render([N("a")], {"나라장터": "정상"}, [], GEN)
        finally:
            del os.environ["DATA_GO_KR_KEY"]
        self.assertNotIn("LEAKCHECK987", h)

    def test_bad_url_dropped(self):
        r = data_of(render([N("u", url="javascript:alert(1)")], {}, [], GEN))["rows"][0]
        self.assertEqual(r["url"], "")

if __name__ == "__main__":
    unittest.main()
