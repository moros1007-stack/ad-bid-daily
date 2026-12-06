import io, unittest, urllib.error, urllib.request
from tests import ROOT  # noqa: F401  (scripts 경로 등록)
from bidscrap import httpx
from bidscrap.httpx import SourceError

BODY = ('{ "OpenAPI_ServiceResponse": { "cmmMsgHeader": { "errMsg": "SERVICE_KEY_IS_NOT_REGISTERED_ERROR",'
        ' "returnAuthMsg": "등록되지 않은 서비스키", "returnReasonCode": "30" } } }')


class HttpErrorReasonTest(unittest.TestCase):
    """2026-12-06 실제 응답: 활용신청 전 서비스는 403 + 본문에 사유가 옴 → 상태에 사유를 보여야 함."""
    def setUp(self):
        self.orig = urllib.request.urlopen
    def tearDown(self):
        urllib.request.urlopen = self.orig

    def test_403_reason_in_message_and_key_masked(self):
        def fake(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, io.BytesIO(BODY.encode("utf-8")))
        urllib.request.urlopen = fake
        with self.assertRaises(SourceError) as cm:
            httpx.get_text("https://apis.data.go.kr/x/op", {"serviceKey": "SECRETKEY123", "a": 1}, retries=0)
        msg = str(cm.exception)
        self.assertIn("HTTP 403", msg)
        self.assertIn("등록되지 않은 서비스키", msg)
        self.assertNotIn("SECRETKEY123", msg)


if __name__ == "__main__":
    unittest.main()
