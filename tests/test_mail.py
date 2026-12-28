import contextlib, io, unittest
from datetime import datetime
from bidscrap.model import Notice
from bidscrap import mail
import send_mail

NOW = datetime(2026, 12, 7, 6, 30)  # 월요일
PAGE = "https://example.github.io/ad-bid-daily/"


def N(uid, **kw):
    base = dict(uid=uid, source="나라장터", no=uid, title=f"광고 대행 {uid}", org="서울특별시", url=f"https://www.g2b.go.kr/{uid}",
                close="2026-12-12 10:00", price=88000000, region="서울", media=["옥외"], kind="대행 용역", first_seen="2026-12-07")
    base.update(kw)
    return Notice(**base)


ROWS = [
    N("new1", close="2026-12-12 10:00"),
    N("new2", close=None, source="누리장터", kind="민간", region="그 외"),
    N("newsus", suspect=True),
    N("newcxl", status="취소"),
    N("soon", first_seen="2026-12-01", close="2026-12-09 16:00", price=150000000),
    N("later", first_seen="2026-12-01", close="2026-12-20 16:00"),
    N("closed", first_seen="2026-12-01", close="2026-12-06 16:00"),
]


class PickTest(unittest.TestCase):
    def test_new_and_soon(self):
        new, soon = mail.pick(ROWS, NOW)
        self.assertEqual([n.uid for n in new], ["new1", "new2"])  # 마감 빠른 순, 마감 미정은 뒤
        self.assertEqual([n.uid for n in soon], ["soon"])         # 오늘 신규는 임박 목록에서 뺌

    def test_no_close_but_already_opened_is_not_active(self):
        # 나라장터가 마감일 없이 개찰일만 준 공고(12/6 실데이터): 개찰이 지났으면 끝난 공고다
        rows = [N("gone", close=None, open_="2026-12-03 12:00"), N("open", close=None, open_="2026-12-10 12:00")]
        new, soon = mail.pick(rows, NOW)
        self.assertEqual([n.uid for n in new], ["open"])

    def test_new_closing_soon_not_repeated(self):
        new, soon = mail.pick([N("x", close="2026-12-08 10:00")], NOW)
        self.assertEqual(([n.uid for n in new], soon), (["x"], []))


class BuildTest(unittest.TestCase):
    def test_subject(self):
        msg = mail.build(ROWS, {"나라장터": "정상"}, NOW, PAGE)
        self.assertEqual(msg["Subject"], "[광고입찰] 12/7(월) 신규 2건 · 3일 내 마감 1건")

    def test_body_contents(self):
        msg = mail.build(ROWS, {"나라장터": "정상"}, NOW, PAGE)
        h = msg.get_body(("html",)).get_content()
        t = msg.get_body(("plain",)).get_content()
        for s in (h, t):
            self.assertIn(PAGE, s)
            self.assertIn("광고 대행 new1", s)
            self.assertIn("D-2", s)            # soon: 12/9
            self.assertIn("1.5억", s)
            self.assertIn("8,800만", s)
            self.assertIn("민간", s)
            self.assertNotIn("newsus", s)
            self.assertNotIn("later", s)
        self.assertIn('href="https://www.g2b.go.kr/new1"', h)

    def test_escape_and_unsafe_url(self):
        msg = mail.build([N("x", title="<b>광고</b>&", url="javascript:alert(1)")], {}, NOW, PAGE)
        h = msg.get_body(("html",)).get_content()
        self.assertIn("&lt;b&gt;광고&lt;/b&gt;&amp;", h)
        self.assertNotIn("javascript:", h)

    def test_source_problems_listed(self):
        msg = mail.build([], {"나라장터": "정상", "온비드": "실패: HTTP 500", "서울교통공사": "미수집: timed out"}, NOW, PAGE)
        t = msg.get_body(("plain",)).get_content()
        self.assertIn("온비드: 실패: HTTP 500", t)
        self.assertIn("서울교통공사: 미수집: timed out", t)
        self.assertNotIn("나라장터:", t)

    def test_portal_down_is_not_reported_as_zero_new(self):
        why = "실패: URLError: timed out (https://apis.data.go.kr/B010003/OnbidPbancListSrvc2/getPbancList2)"
        st = {"나라장터": why, "온비드": why, "누리장터": why, "서울교통공사": "정상"}
        msg = mail.build([ROWS[4]], st, NOW, PAGE)
        self.assertEqual(msg["Subject"], "[광고입찰] 12/7(월) 새 공고 확인 못 함(공공데이터포털 연결 실패) · 3일 내 마감 1건")
        for kind in ("plain", "html"):
            t = msg.get_body((kind,)).get_content()
            self.assertIn("새 공고를 확인하지 못했습니다", t)
            self.assertNotIn("새로 올라온 공고가 없습니다", t)
            self.assertNotIn("apis.data.go.kr", t)
            self.assertIn("온비드: 실패: 연결 시간 초과", t)

    def test_portal_down_with_new_from_transit(self):
        st = {"나라장터": "실패: x", "온비드": "실패: x", "누리장터": "실패: x"}
        self.assertIn("신규 2건", mail.build(ROWS, st, NOW, PAGE)["Subject"])

    def test_one_source_down_keeps_subject(self):
        st = {"나라장터": "정상", "온비드": "실패: x", "누리장터": "정상"}
        self.assertEqual(mail.build(ROWS, st, NOW, PAGE)["Subject"], "[광고입찰] 12/7(월) 신규 2건 · 3일 내 마감 1건")

    def test_quiet_day(self):
        msg = mail.build([], {}, NOW, PAGE)
        self.assertEqual(msg["Subject"], "[광고입찰] 12/7(월) 신규 0건 · 3일 내 마감 0건")
        self.assertIn("새로 올라온 공고가 없습니다", msg.get_body(("plain",)).get_content())


class FakeSMTP:
    sent = []

    def __init__(self, host, port):
        self.host, self.port = host, port

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, user, pw):
        self.login_args = (user, pw)

    def send_message(self, msg):
        FakeSMTP.sent.append((self.host, self.port, self.login_args, msg))


class SendMailTest(unittest.TestCase):
    def setUp(self):
        FakeSMTP.sent = []

    def test_skips_without_settings(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):  # GitHub 실행 화면에 안내 문구가 찍히지 않게
            rc = send_mail.main(environ={}, smtp_factory=FakeSMTP, now=NOW, notices=ROWS)
        self.assertEqual(rc, 0)
        self.assertEqual(FakeSMTP.sent, [])
        self.assertIn("보내지 않음", out.getvalue())

    def test_sends_with_settings(self):
        env = {"MAIL_USER": "sender@example.com", "MAIL_APP_PASSWORD": "pw", "MAIL_TO": " a@example.com, b@example.com ;c@example.com ",
               "PAGE_URL": PAGE, "STATUS_JSON": '{"나라장터": "정상"}'}
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = send_mail.main(environ=env, smtp_factory=FakeSMTP, now=NOW, notices=ROWS)
        self.assertEqual(rc, 0)
        self.assertIn("::notice title=메일::메일 발송 완료: 받는 사람 3명", out.getvalue())  # 실행 화면에서 확인 가능
        self.assertNotIn("a@example.com", out.getvalue())  # 주소는 기록에 남기지 않음
        host, port, login, msg = FakeSMTP.sent[0]
        self.assertEqual((host, port, login), ("smtp.gmail.com", 465, ("sender@example.com", "pw")))
        self.assertEqual(msg["From"], "광고 공공입찰 데일리 <sender@example.com>")
        self.assertEqual(msg["To"], "a@example.com, b@example.com, c@example.com")
        self.assertIn("신규 2건", msg["Subject"])


if __name__ == "__main__":
    unittest.main()
