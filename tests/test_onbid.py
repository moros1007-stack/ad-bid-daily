import unittest
from datetime import date
from tests import FIX, ROOT
from bidscrap.httpx import SourceError
from bidscrap.sources.onbid import parse_onbid, fetch_onbid
from bidscrap.classify import classify, load_config

def fx(n): return (FIX / n).read_text(encoding="utf-8")

class OnbidTest(unittest.TestCase):
    def test_parse_list(self):
        ns = parse_onbid(fx("onbid_list.json"))
        self.assertEqual(len(ns), 3)
        a = ns[0]
        self.assertEqual(a.uid, "onbid:202612-00101-00"); self.assertEqual(a.source, "온비드")
        self.assertEqual(a.close, "2026-12-12 17:00"); self.assertEqual(a.open_, "2026-12-15 11:00")
        self.assertEqual(a.posted, "2026-12-01 00:00"); self.assertIn("202612-00101-00", a.qual)
        self.assertEqual(ns[2].status, "정정")

    def test_detail_url_when_internal_ids_present(self):
        import json
        doc = {"header": {"resultCode": "00"}, "body": {"totalCount": 2, "items": {"item": [
            {"pbancMngNo": "202611-42838-00", "onbidPbancNo": "916440", "pbctNo": "10125108",
             "onbidPbancNm": "3호선 PSD 액자 광고대행 입찰공고", "orgNm": "대구교통공사"},
            {"pbancMngNo": "X1", "onbidPbancNo": "2026-1201-000101", "pbctNo": "1",
             "onbidPbancNm": "형식이 다른 번호", "orgNm": "서울교통공사"}]}}}
        a, b = parse_onbid(json.dumps(doc, ensure_ascii=False))
        self.assertEqual(a.url, "https://www.onbid.co.kr/op/cltrpbancinf/pbanc/pbancdtlinf/"
                                "PbancDtlInqController/mvmnPbancDtl.do?onbidPbancNo=916440&pbctNo=10125108")
        self.assertEqual(b.url, "https://www.onbid.co.kr/")  # 숫자 아닌 번호는 상세 링크를 만들지 않음

    def test_two_cltr_types_called(self):
        calls = []
        def get(url, params):
            calls.append(params); return fx("onbid_list.json")
        ns = fetch_onbid("K", date(2026, 10, 1), date(2026, 12, 5), get=get)
        self.assertEqual(sorted(c["cltrTypeCd"] for c in calls), ["0001", "0003"])
        self.assertTrue(all(c["dspsMthodCd"] == "0002" for c in calls))
        self.assertEqual(len(ns), 3)  # 두 유형에서 같은 공고 → 중복 제거

    def test_error_xml_raises(self):
        with self.assertRaises(SourceError):
            fetch_onbid("K", date(2026, 10, 1), date(2026, 12, 5), get=lambda u, p: fx("g2b_error.xml"))

    def test_agency_lease_without_ad_word(self):
        cfg = load_config(ROOT)
        ns = {n.no: classify(n, cfg) for n in parse_onbid(fx("onbid_list.json"))}
        ad = ns["202612-00101-00"]; self.assertEqual(ad.kind, "사업권"); self.assertFalse(ad.suspect)
        shop = ns["202612-00102-00"]
        self.assertIsNotNone(shop); self.assertTrue(shop.suspect); self.assertIn("상세 확인 필요", shop.qual)
        bus = ns["202612-00103-00"]; self.assertEqual(bus.region, "대구"); self.assertIn("옥외", bus.media)

if __name__ == "__main__":
    unittest.main()
