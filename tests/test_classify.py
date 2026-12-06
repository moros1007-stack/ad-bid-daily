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


class NationalAdTest(unittest.TestCase):
    """2026-12-06: 지역이 안 잡히는 전국 기관의 광고대행 공고(60일 실데이터 제목)는 '전국'으로 살린다."""
    def test_national_agency_ad_service_is_nationwide(self):
        cases = [("2027년 한국전력공사 종합광고대행사 선정", "한국언론진흥재단", ""),
                 ("2027학년도 입시 홍보를 위한 지하철 광고 대행", "명지전문대학", ""),
                 ("2027년 전광판 국가광고 표출 지원 사업 용역", "조달청", "문화체육관광부"),
                 ("2027년 과학기술정보통신부 종합광고홍보협력사 선정", "한국언론진흥재단", ""),
                 ("2027년 상반기 정부광고 온라인 키워드광고 협력업체 선정", "한국언론진흥재단", "")]
        for t, o, d in cases:
            r = classify(N(t, o, demand=d), CFG)
            self.assertIsNotNone(r, t)
            self.assertEqual((r.region, r.kind, r.suspect), ("전국", "대행 용역", False), t)

    def test_procurement_office_region_does_not_block(self):
        # 조달청 강원지방조달청이 대신 낸 공고: 실제 발주처(한국도로교통공단)로 판단한다
        r = classify(N("2027년도 교통안전 온라인 매체 운영 대행", "조달청 강원지방조달청", demand="한국도로교통공단"), CFG)
        self.assertIsNotNone(r)
        self.assertEqual(r.region, "전국")

    def test_other_region_stays_out(self):
        cases = [("수원시 옥외광고물 특정구역 지정 · 관리 계획 수립 학술용역", "경기도 수원시"),
                 ("2027년 전북특별자치도 광고․홍보 컨설팅", "한국언론진흥재단"),
                 ("2027년 상반기 정부광고4팀(광주·전라·제주·강원권역) 온라인 협력업체 선정", "한국언론진흥재단"),
                 ("교암리 공공 옥외광고 및 경관개선 통로암거 벽화 조성 용역", "강원특별자치도 고성군")]
        for t, o in cases:
            self.assertIsNone(classify(N(t, o), CFG), t)

    def test_not_ad_agency_work_stays_out(self):
        cases = [("인터넷 불편광고 금지행위 모니터링", "사단법인 한국정보통신진흥협회"),
                 ("본사 로비 LED전광판 구매", "한국전력거래소"),
                 ("2027년 산업방송 채널i 송출대행 및 분배망 사업자 선정", "(재)한국산업기술문화재단"),
                 ("2027년 정부광고 트렌드 리포트 제작 용역", "한국언론진흥재단")]
        for t, o in cases:
            self.assertIsNone(classify(N(t, o), CFG), t)

    def test_suspect_rule_unchanged(self):
        r = classify(N("제4회 전국동시조합장선거 방송광고 및 선거정보영상 제작", "중앙선거관리위원회"), CFG)
        self.assertIsNotNone(r)
        self.assertEqual(r.region, "전국"); self.assertTrue(r.suspect)

    def test_transit_and_private_unchanged(self):
        r = classify(N("광고 대행 입찰", "어느 교통공사", source="서울교통공사"), CFG)
        self.assertIsNone(r)  # 교통공사 게시판은 지역이 안 잡히면 지금처럼 버린다


class MergedGwangjuTest(unittest.TestCase):
    """2026-12-06: 광주가 '전남광주통합특별시'로 통합돼 기관명이 '전남…'으로 시작한다(60일 실데이터 기관명).
    광주 쪽·통합시 본청은 '광주', 전남 쪽(전남동부청사·무안청사·전남 시군)은 지금처럼 범위 밖."""
    AD = "시정홍보 옥외 전광판 광고 송출 대행"

    def test_gwangju_side_is_gwangju(self):
        for org, demand in [("전남광주통합특별시 북구", ""), ("전남광주통합특별시 광주도서관", ""),
                            ("전남광주통합특별시", ""), ("전남광주통합특별시교육청 광주청사", ""),
                            ("조달청 광주지방조달청", "전남광주통합특별시교육청 광주청사")]:
            r = classify(N(self.AD, org, demand=demand), CFG)
            self.assertIsNotNone(r, org)
            self.assertEqual(r.region, "광주", org)

    def test_jeonnam_side_stays_out(self):
        for org in ["전남광주통합특별시 전남동부청사", "전남광주통합특별시 무안청사", "전남광주통합특별시 목포시",
                    "전남광주통합특별시교육청 전남광주통합특별시교육청전남창의융합교육원"]:
            self.assertIsNone(classify(N(self.AD, org), CFG), org)
            self.assertIsNone(classify(N("2027년 종합광고대행사 선정", org), CFG), org)  # '전국'으로도 넣지 않음

    def test_old_name_still_works(self):
        self.assertEqual(classify(N(self.AD, "광주광역시 북구"), CFG).region, "광주")

    def test_equipment_design_is_suspect(self):
        # 60일 실데이터: 전광판 설치 통신공사 설계는 광고 입찰이 아니라 장비 공고 → 제외 의심
        r = classify(N("광주교육연수원 실내전광판 설치 통신공사 설계용역 수의계약 안내공고", "전남광주통합특별시교육청 광주청사"), CFG)
        self.assertEqual((r.region, r.suspect), ("광주", True))
