"""누리장터 민간입찰공고 (2026-12-06 실제 응답으로 만든 샘플, 담당자 정보는 지움)."""
import json, unittest
from datetime import datetime
from tests import FIX, ROOT
from bidscrap.httpx import SourceError
from bidscrap.model import Notice
from bidscrap.classify import classify, load_config
from bidscrap.sources.nuri import parse_nuri, fetch_nuri, NURI_HOME

CFG = load_config(ROOT)


def fx(n): return (FIX / n).read_text(encoding="utf-8")


def doc(**kw):
    it = {"bidNtceNo": "R26BK00000001", "bidNtceOrd": "000", "ntceNm": "승강기광고 관리대행업체 선정", "ntceInsttNm": "(주)테스트",
          "ntceDivNm": "등록공고", "nticeDt": "2026-12-01 09:00:00", "bidClseDt": "2026-12-10 15:00:00",
          "opengDt": "2026-12-11 10:00:00", "refAmt": "", "asignBdgtAmt": "0", "cntrctMthdNm": "제한경쟁",
          "sucsfbidMthdNm": "최저가낙찰제", "bidQlfctNm": "공고서 참조", "opengPlce": "", "aptCeoAdrs": ""}
    it.update(kw)
    return json.dumps({"response": {"header": {"resultCode": "00"}, "body": {"totalCount": 1, "items": [it]}}}, ensure_ascii=False)


def P(title, org="(주)테스트", addr=""):
    return Notice(uid="nuri:x", source="누리장터", no="x", title=title, org=org, demand_org=addr, url="u")


class ParseNuriTest(unittest.TestCase):
    def test_fixture(self):
        a, b = parse_nuri(fx("nuri_servc.json"))
        self.assertEqual(a.uid, "nuri:R26BK01868972"); self.assertEqual(a.source, "누리장터")
        self.assertEqual(a.title, "광고홍보업무대행")
        self.assertEqual(a.close, "2026-12-09 15:00"); self.assertEqual(a.posted, "2026-12-01 13:46")
        self.assertIsNone(a.price)  # 기준금액 없음·배정예산 0
        self.assertTrue(a.url.endswith("fileSeq=2&prcmBsneSeCd=22"))  # .hwp보다 .pdf 공고문
        self.assertIn("서울특별시 관악구", a.demand_org)  # 개찰 장소 주소 → 지역 판정용
        self.assertEqual(b.uid, "nuri:R26BK01880638")

    def test_price_status_and_links(self):
        n, = parse_nuri(doc(refAmt="88335400", ntceDivNm="취소공고", ntceSpecDocUrl1="https://www.g2b.go.kr/f1",
                            ntceSpecDocNm1="공고.hwp", aptCeoAdrs="부산광역시 해운대구 우동", opengPlce="담당자PC"))
        self.assertEqual(n.price, 88335400); self.assertEqual(n.status, "취소")
        self.assertEqual(n.url, "https://www.g2b.go.kr/f1")
        self.assertEqual(n.demand_org, "부산광역시 해운대구 우동")  # 아파트 주소가 개찰 장소보다 우선
        n2, = parse_nuri(doc(ntceDivNm="변경공고"))
        self.assertEqual(n2.status, "정정"); self.assertEqual(n2.url, NURI_HOME)

    def test_error_xml_raises(self):
        with self.assertRaises(SourceError):
            parse_nuri(fx("g2b_error.xml"))


class FetchNuriTest(unittest.TestCase):
    def test_ops_words_windows(self):
        calls = []
        def get(url, params):
            calls.append((url.rsplit("/", 1)[1], params["bidNtceNm"], params["inqryBgnDt"]))
            return fx("nuri_servc.json") if len(calls) == 1 else doc(bidNtceNo="R26BK09999999", bidNtceOrd="001")
        ns = fetch_nuri("K", datetime(2026, 12, 1, 0, 0), datetime(2026, 12, 10, 0, 0), get=get,
                        words={"servc": ["광고"], "thng": ["전광판"]})
        self.assertEqual(len(calls), 4)  # 7일 창 2개 × 2개 오퍼레이션
        self.assertEqual({c[0] for c in calls}, {"getPrvtBidPblancListInfoServcPPSSrch", "getPrvtBidPblancListInfoThngPPSSrch"})
        self.assertEqual({n.uid for n in ns}, {"nuri:R26BK01868972", "nuri:R26BK01880638", "nuri:R26BK09999999"})


class ClassifyPrivateTest(unittest.TestCase):
    def test_nationwide_kept_as_private(self):
        n = classify(P("승강기광고 및 행사부스 관리대행업체 선정 공고", "(주)썬앤문"), CFG)
        self.assertIsNotNone(n)
        self.assertEqual((n.region, n.kind, n.media, n.suspect), ("그 외", "민간", ["옥외"], False))

    def test_region_from_address(self):
        n = classify(P("광고홍보업무대행", "신림1재정비촉진구역재개발정비사업조합", "조합 사무실(서울특별시 관악구 양지길 94 (신림동))"), CFG)
        self.assertEqual((n.region, n.suspect), ("서울", False))

    def test_non_target_address_still_kept(self):
        n = classify(P("LED 전광판 광고대행", "(주)테스트", "경기도 성남시 분당구 정자동"), CFG)
        self.assertEqual(n.region, "그 외")

    def test_noise_goes_to_suspect(self):
        for t in ("분양대행(광고포함)용역 업체 선정 입찰공고", "마케팅(분양,광고)업체선정입찰공고",
                  "홈큐(HomeQ) 서비스 홍보영상(CF형 광고소재) 제작", "총회 홍보요원 채용 광고"):
            n = classify(P(t), CFG)
            self.assertIsNotNone(n, t); self.assertTrue(n.suspect, t)

    def test_no_ad_word_dropped(self):
        self.assertIsNone(classify(P("정보시스템 취약점 진단 및 수탁사 점검업체 선정"), CFG))


if __name__ == "__main__":
    unittest.main()
