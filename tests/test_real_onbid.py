"""2026-12-06 온비드 실제 수집분(383건) 검수에서 나온 사례."""
import json, unittest
from tests import ROOT
from bidscrap.model import Notice
from bidscrap.classify import classify, load_config, region_of
from bidscrap.sources.onbid import parse_onbid

CFG = load_config(ROOT)


def O(title, org):
    return Notice(uid="onbid:x", source="온비드", no="x", title=title, org=org, url="u")


class RealOnbidReviewTest(unittest.TestCase):
    def test_lease_without_region_dropped(self):
        self.assertIsNone(classify(O("2027년 1분기 공영유료주차장 위탁관리 입찰 공고", "진주시시설관리공단"), CFG))

    def test_lease_without_ad_word_always_suspect(self):
        for t, o in [("부산도시철도 1호선 온천장역 임대시설물(7호) 임대 입찰 공고", "부산교통공사"),
                     ("부평역 임대시설물 NO.1 임차인 선정 입찰 재공고", "인천교통공사"),
                     ("서울어린이대공원 커피‧캔음료 자동판매기 설치‧운영의 사용‧수익 수허가자 선정", "서울시설공단")]:
            n = classify(O(t, o), CFG)
            self.assertIsNotNone(n, t); self.assertTrue(n.suspect, t)

    def test_ad_titles_not_suspect(self):
        for t, o in [("부산도시철도 업무부적합 임대시설물 래핑광고 대행사업", "부산교통공사"),
                     ("[1차감액] 9호선(언주~중앙보훈병원) 역사 광고대행(공유재산 사용 수익허가)", "서울교통공사"),
                     ("마곡광장 LED 전광판 광고대행자 선정 입찰 공고", "재단법인 서울경제진흥원")]:
            n = classify(O(t, o), CFG)
            self.assertIsNotNone(n, t); self.assertFalse(n.suspect, t)

    def test_district_names_map_to_city(self):
        for org, reg in [("노원구시설관리공단", "서울"), ("마포구시설관리공단", "서울"), ("용산구시설관리공단", "서울"),
                         ("강화군시설관리공단", "인천"), ("울주군청", "울산"), ("수성구청", "대구"),
                         ("유성구청", "대전"), ("광산구청", "광주"), ("기장군청", "부산")]:
            self.assertEqual(region_of(org, "", "", CFG), reg, org)

    def test_shared_district_names_stay_unknown(self):
        for org in ("중구시설관리공단", "강서구청", "북구청"):
            self.assertIsNone(region_of(org, "", "", CFG), org)

    def test_subway_ad_titles_are_outdoor(self):
        for t, o in [("3호선 차내 행선안내기 광고대행 사업", "서울교통공사"),
                     ("부산도시철도 1호선 외부 출입구 계단 상단 조명 광고대행사업", "부산교통공사")]:
            self.assertEqual(classify(O(t, o), CFG).media, ["옥외"], t)

    def test_display_number_is_public_notice_number(self):
        doc = {"header": {"resultCode": "00"}, "body": {"totalCount": 1, "items": {"item": [
            {"pbancMngNo": "202612-43803-00", "onbidPbancNo": 917400, "pbctNo": 10127112,
             "onbidPbancNm": "울산공항 광고물 운영자 선정", "orgNm": "한국공항공사 울산공항"}]}}}
        n, = parse_onbid(json.dumps(doc, ensure_ascii=False))
        self.assertEqual(n.no, "202612-43803-00")
        self.assertIn("202612-43803-00", n.qual)
        self.assertTrue(n.url.endswith("onbidPbancNo=917400&pbctNo=10127112"))


if __name__ == "__main__":
    unittest.main()
