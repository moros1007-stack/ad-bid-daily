"""2026-12-06 나라장터 실데이터 60일(34건) 검수에서 나온 오탐·누락 사례."""
import unittest
from tests import ROOT
from bidscrap.model import Notice
from bidscrap.classify import classify, load_config

CFG = load_config(ROOT)


def G(title, org="서울특별시"):
    return Notice(uid="g2b:x", source="나라장터", no="x", title=title, org=org, url="u")


class RealG2bReviewTest(unittest.TestCase):
    def test_substring_false_hits_dropped(self):
        self.assertIsNone(classify(G("2027학년도 부광고등학교 2학년 제주도 수학여행 위탁용역", "인천광역시교육청 부광고등학교"), CFG))
        self.assertIsNone(classify(G("서울대학교병원 [전산용역비]SMICU 이송 출동 애플리케이션 개발", "서울대학교병원"), CFG))

    def test_spaced_compound_still_matches(self):
        n = classify(G("시정 방송 광고 송출 대행"), CFG)
        self.assertIn("방송", n.media)

    def test_display_hardware_is_suspect(self):
        for t, o in [("2027년 본회의장 전광판·영상표출시스템 유지관리", "서울특별시"),
                     ("여의도한강공원 1주차장 전광판 구매 설치", "서울특별시 미래한강본부"),
                     ("울산시내버스 LED행선지전광판 물품구매 요청(수의계약)", "울산광역시버스운송사업조합"),
                     ("관광홍보 디지털 전광판 설치공사 관급자재(독립형 LED 전광판) 제작, 설치", "울산광역시"),
                     ("부평IC 노후 전광판 교체", "인천광역시 계양구"),
                     ("2027년 교통정보전광판 예방정비 용역", "부산광역시")]:
            n = classify(G(t, o), CFG)
            self.assertIsNotNone(n, t); self.assertTrue(n.suspect, t)

    def test_ad_business_not_suspect(self):
        for t, o in [("2027년 대형영상시설(계산오거리 전광판)  관리·운영 용역", "대구광역시"),
                     ("2027학년도 입시 홍보를 위한 서울 버스 TV 광고 대행", "명지전문대학"),
                     ("2027년 서울주택도시개발공사 종합광고홍보 협력사 선정", "한국언론진흥재단"),
                     ("온라인 광고 매체 구매 대행", "서울특별시")]:
            n = classify(G(t, o), CFG)
            self.assertIsNotNone(n, t); self.assertFalse(n.suspect, t)

    def test_non_media_services_suspect(self):
        for t, o in [("역구내 고소부위 조명광고 및 부속설비 철거 용역", "서울교통공사"),
                     ("2027년 서울교통공사 광고심의 용역", "서울교통공사"),
                     ("문화체육본부 시립체육시설 2027년 광고사용료 원가조사 용역", "서울시설공단"),
                     ("2026대구경북 농특산물 상생장터 화합 한마당 평가위원회 위원 공개 모집광고", "대구광역시")]:
            n = classify(G(t, o), CFG)
            self.assertIsNotNone(n, t); self.assertTrue(n.suspect, t)


if __name__ == "__main__":
    unittest.main()
