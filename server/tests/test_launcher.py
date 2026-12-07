"""The launcher's start / stop / restart (launcher.py): two restarts at once must not start two brains. No real
brain: the process is faked."""

import threading
import time
import unittest
from unittest import mock

import launcher


class FakeProc:
    started = []

    def __init__(self, *args, **kwargs):
        self.code = None
        self.ended = threading.Event()
        self.stdin = mock.Mock()
        self.stdout = iter(())
        FakeProc.started.append(self)
        time.sleep(0.05)   # starting takes a moment: the window two restarts used to slip through together

    def poll(self):
        return self.code

    def wait(self, timeout=None):
        if timeout is None:            # the launcher's reader thread: until it's stopped
            self.ended.wait()
        elif self.code is None:        # stop() after "quit": it quits
            self.end(0)
        return self.code

    def end(self, code):
        self.code = code
        self.ended.set()

    def terminate(self):
        self.end(-15)

    kill = terminate


class RestartTests(unittest.TestCase):
    def setUp(self):
        FakeProc.started = []
        for target, name, value in ((launcher.subprocess, "Popen", FakeProc),
                                    (launcher.Brain, "external", lambda self: False)):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_two_restarts_at_once_leave_one_brain_running(self):
        b = launcher.Brain()
        b.start()
        threads = [threading.Thread(target=b.restart) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        running = [p for p in FakeProc.started if p.poll() is None]
        self.assertEqual(len(running), 1)
        self.assertIs(running[0], b.proc)   # the one it can stop is the one running
        self.assertEqual(len(FakeProc.started), 3)   # the first, then one per restart, one after the other

    def test_two_starts_at_once_start_one(self):
        b = launcher.Brain()
        results = []
        threads = [threading.Thread(target=lambda: results.append(b.start())) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(results), ["already running", "started"])
        self.assertEqual(len(FakeProc.started), 1)


class PageTests(unittest.TestCase):
    """The dashboard page is UTF-8. Read with the computer's own encoding (cp1252 on Windows) it failed to decode
    and every request for the page died with a traceback."""

    def test_the_page_is_served_whatever_the_computers_encoding(self):
        import http.client
        import io

        real_open = io.open

        def cp1252_by_default(file, mode="r", buffering=-1, encoding=None, *args, **kwargs):
            if "b" not in mode and encoding is None:
                encoding = "cp1252"       # what Windows gives a text file opened without one
            return real_open(file, mode, buffering, encoding, *args, **kwargs)

        srv = launcher.ThreadingHTTPServer(("127.0.0.1", 0), launcher.Handler)
        self.addCleanup(srv.server_close)
        threading.Thread(target=srv.handle_request, daemon=True).start()
        with mock.patch("io.open", cp1252_by_default), mock.patch.object(launcher, "active_name", lambda: "Rocky"), \
                mock.patch("sys.stderr", io.StringIO()):
            c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
            try:
                c.request("GET", "/")
                r = c.getresponse()
                body = r.read()
            except (OSError, http.client.HTTPException) as e:
                self.fail(f"the page request died: {e!r}")
            finally:
                c.close()
        self.assertEqual(r.status, 200)
        self.assertEqual(body.decode("utf-8"),
                         launcher.PAGE.read_text(encoding="utf-8").replace("{name}", "Rocky"))


class DroppedConnectionTests(unittest.TestCase):
    """A page that goes away mid-reply (closed tab, reload) is normal: no traceback for it. Windows reports it as
    ConnectionAbortedError, which used to get through."""

    def _stderr_of(self, exc):
        import io
        srv = launcher.Server(("127.0.0.1", 0), launcher.Handler)
        self.addCleanup(srv.server_close)
        with mock.patch("sys.stderr", io.StringIO()) as err:
            try:
                raise exc
            except Exception:
                srv.handle_error(None, ("127.0.0.1", 1))
        return err.getvalue()

    def test_a_dropped_connection_prints_nothing(self):
        for exc in (ConnectionAbortedError(10053, "aborted"), ConnectionResetError(), BrokenPipeError()):
            self.assertEqual(self._stderr_of(exc), "")

    def test_a_real_error_is_still_shown(self):
        self.assertIn("ValueError", self._stderr_of(ValueError("broken")))


if __name__ == "__main__":
    unittest.main()
