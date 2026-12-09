import json, os, shutil, tempfile, unittest
from datetime import date, datetime
from pathlib import Path
from tests import ROOT
from bidscrap import mail, signals as sg
from bidscrap.render import render
import run_daily

FX = (ROOT / "tests" / "fixtures" / "cntrct_signal.json").read_text(encoding="utf-8")
TODAY = date(2026, 12, 9)


def S(title="동대구역 역사 출입구 상단 대형조명광고 적정 광고대행료 산정", org="대구교통공사", d="2026-12-07", first_seen="2026-12-09"):
    return {"title": title, "org": org, "date": d, "amount": 3300000, "who": "영남대학교산학협력단",
            "url": "https://www.g2b.go.kr/link/x1", "first_seen": first_seen}


class SignalRuleTest(unittest.TestCase):
    def test_real_titles(self):
        # 2025~2026 나라장터 실제 계약명: 재입찰 전 원가조사·광고료 산정
        for t in ["1·2호선 계단 상단 비조명 광고대행사업 원가조사 용역",
                  "광복지하도상가와 롯데백화점 간 연결통로 내 기둥광고 광고료 원가분석 용역",
                  "문화체육본부 시립체육시설 2027년 광고사용료 원가조사 용역",
                  "2026년 광고판 등 사용료(점용료) 산정을 위한 감정평가",
                  "2호선 역구내 광고 적정 광고대행료 산정 외 3건"]:
            self.assertTrue(sg.is_signal(t), t)

    def test_not_signals(self):
        for t in ["2027년 정선군 LED 전광판 유지보수 원가계산용역",
                  "제21대 대통령선거 선거비용 보전 관련 TV방송광고 제작비 원가조사 용역",
                  "2026년 온라인 홍보 매체 운영 용역",
                  "불법광고물 자동경고 전화안내 발신시스템 임대 및 운영관리 용역"]:
            self.assertFalse(sg.is_signal(t), t)


class SignalParseTest(unittest.TestCase):
    def test_parse_keeps_only_signals(self):
        got = sg.parse(FX)
        self.assertEqual(len(got), 2)  # 원가조사 2건(변경 계약 포함), 홍보 매체·유지보수는 뺌
        s = got[0]
        self.assertEqual(s["org"], "대구교통공사")
        self.assertEqual(s["date"], "2026-12-07")
        self.assertEqual(s["amount"], 3300000)
        self.assertEqual(s["who"], "영남대학교산학협력단")
        self.assertEqual(got[1]["url"], "")  # http(s)가 아닌 주소는 버림

    def test_fetch_uses_7_date_windows(self):
        calls = []
        def get(url, params):
            calls.append(params)
            return FX
        got = sg.fetch("KEY", date(2026, 12, 1), date(2026, 12, 9), get=get)
        self.assertEqual([(c["inqryBgnDate"], c["inqryEndDate"]) for c in calls],
                         [("20261201", "20261207"), ("20261208", "20261209")])
        self.assertTrue(all(c["cntrctNm"] == "광고" and c["inqryDiv"] == "1" for c in calls))
        self.assertEqual(len(got), 4)

    def test_merge_collapses_changed_contract_and_keeps_first_seen(self):
        d = sg.merge({}, sg.parse(FX), TODAY)
        self.assertEqual(len(d), 1)  # 공백만 다른 변경 계약은 한 건
        only = next(iter(d.values()))
        self.assertEqual(only["first_seen"], "2026-12-09")
        self.assertEqual(only["date"], "2026-12-07")  # 처음 계약일 유지
        d2 = sg.merge(d, sg.parse(FX), date(2026, 12, 10))
        self.assertEqual(next(iter(d2.values()))["first_seen"], "2026-12-09")
        self.assertEqual(sg.new_today(d2, date(2026, 12, 10)), [])

    def test_prune_and_recent(self):
        d = {"a": S(d="2025-11-01"), "b": S(title="x 광고료 산정", d="2026-08-01"), "c": S(title="y 광고료 산정", d="2026-12-07")}
        kept = sg.prune(d, TODAY)
        self.assertEqual(sorted(kept), ["b", "c"])
        self.assertEqual([s["date"] for s in sg.recent(kept, TODAY)], ["2026-12-07"])


class SignalMailTest(unittest.TestCase):
    NOW = datetime(2026, 12, 9, 6, 30)

    def test_section_and_subject_when_new(self):
        msg = mail.build([], {}, self.NOW, "https://example.github.io/x/", signals=[S()])
        self.assertIn("재입찰 예고 1건", msg["Subject"])
        text = msg.get_body(("plain",)).get_content()
        self.assertIn("■ 재입찰 예고(원가조사 계약) 1건", text)
        self.assertIn("동대구역 역사 출입구", text)
        self.assertIn("대구교통공사 · 계약 12/7(월) · 330만 · 영남대학교산학협력단", text)
        self.assertIn("재입찰 예고(원가조사 계약) 1건", msg.get_body(("html",)).get_content())

    def test_no_section_when_none(self):
        msg = mail.build([], {}, self.NOW, "https://example.github.io/x/")
        self.assertNotIn("재입찰 예고", msg["Subject"])
        self.assertNotIn("재입찰 예고", msg.get_body(("plain",)).get_content())


class SignalRenderTest(unittest.TestCase):
    def test_page_section(self):
        now = datetime(2026, 12, 9, 6, 30)
        html = render([], {}, [], now, signals=[S(), S(title="<b>x</b> 광고료 산정", first_seen="2026-11-23", d="2026-11-23")])
        self.assertIn("재입찰 예고 — 원가조사 계약", html)
        self.assertIn('<span class="dd">12.7</span>', html)
        sec = html[html.index('<ul class="sig">'):html.index('</ul>', html.index('<ul class="sig">'))]
        self.assertEqual(sec.count('class="b new"'), 1)  # 오늘 처음 잡힌 건만 NEW
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", html)
        self.assertNotIn("재입찰 예고 — 원가조사 계약", render([], {}, [], now))


class SignalRunDailyTest(unittest.TestCase):
    NOW = datetime(2026, 12, 9, 6, 30)

    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        shutil.copytree(ROOT / "config", self.t / "config")
        self.old = os.environ.pop("DATA_GO_KR_KEY", None)
        self.old_reg = run_daily._registry_key
        run_daily._registry_key = lambda: None

    def tearDown(self):
        shutil.rmtree(self.t)
        run_daily._registry_key = self.old_reg
        if self.old is not None:
            os.environ["DATA_GO_KR_KEY"] = self.old

    def test_saves_signals_and_status(self):
        rc = run_daily.main(["--root", str(self.t)], now=self.NOW, sources={"A": lambda ctx: []},
                            signal_source=lambda ctx: sg.parse(FX))
        self.assertEqual(rc, 0)
        st = json.loads((self.t / "out" / "status.json").read_text(encoding="utf-8"))
        self.assertEqual(st["status"]["재입찰 예고"], "정상")
        self.assertEqual(st["counts"]["signals_new"], 1)
        saved = json.loads((self.t / "data" / "signals.json").read_text(encoding="utf-8"))
        self.assertEqual(len(saved), 1)
        self.assertIn("재입찰 예고 — 원가조사 계약", (self.t / "out" / "index.html").read_text(encoding="utf-8"))

    def test_signal_failure_does_not_count_as_all_failed(self):
        def boom(ctx): raise RuntimeError("HTTP 429")
        rc = run_daily.main(["--root", str(self.t)], now=self.NOW, sources={"A": lambda ctx: []}, signal_source=boom)
        self.assertEqual(rc, 0)
        st = json.loads((self.t / "out" / "status.json").read_text(encoding="utf-8"))
        self.assertTrue(st["status"]["재입찰 예고"].startswith("실패"))

    def test_no_key_marks_signal_failed(self):
        run_daily.main(["--root", str(self.t)], now=self.NOW, sources=None, transit={})
        st = json.loads((self.t / "out" / "status.json").read_text(encoding="utf-8"))
        self.assertEqual(st["status"]["재입찰 예고"], "실패: 인증키 없음")


if __name__ == "__main__":
    unittest.main()
