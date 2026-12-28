import contextlib, io, os, tempfile, unittest
import portal


class PortalTest(unittest.TestCase):
    def run_main(self, connect, last="false"):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "out.txt")
            log = io.StringIO()
            with contextlib.redirect_stdout(log):
                rc = portal.main({"LAST": last, "GITHUB_OUTPUT": out}, connect=connect, sleep=lambda s: None)
            with open(out, encoding="utf-8") as f:
                return rc, f.read().split(), log.getvalue()

    def test_reachable(self):
        calls = []
        rc, out, _ = self.run_main(lambda: calls.append(1))
        self.assertEqual((rc, out, len(calls)), (0, ["go=true", "next=false"], 1))

    def test_unreachable_moves_to_next_server(self):
        calls = []

        def down():
            calls.append(1)
            raise TimeoutError("timed out")
        rc, out, log = self.run_main(down)
        self.assertEqual((rc, out, len(calls)), (0, ["go=false", "next=true"], portal.TRIES))
        self.assertIn("::warning", log)

    def test_unreachable_on_last_try_still_publishes(self):
        def down():
            raise OSError("x")
        _, out, _ = self.run_main(down, last="true")
        self.assertEqual(out, ["go=true", "next=false"])

    def test_recovers_within_tries(self):
        seq = [TimeoutError(), None]

        def flaky():
            e = seq.pop(0)
            if e:
                raise e
        _, out, _ = self.run_main(flaky)
        self.assertEqual(out, ["go=true", "next=false"])


if __name__ == "__main__":
    unittest.main()
