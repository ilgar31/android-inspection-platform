import pytest
from desktop_bench.adb.process import AdbError, ProcessRunner


@pytest.mark.parametrize(
    "reply,code",
    [
        (b"OKAY00040029", None),
        (b"0029", None),
        (b"OKAY00040028", "ADB_SERVER_VERSION_CONFLICT"),
        (b"FAIL0004fail", "ADB_SERVER_UNAVAILABLE"),
        (b"OKAY9999", "ADB_SERVER_UNAVAILABLE"),
        (b"O", "ADB_SERVER_UNAVAILABLE"),
    ],
)
def test_server_probe_never_sends_kill_or_replaces_other_service(monkeypatch, reply, code):
    class Connection:
        def __enter__(self):
            self.remaining = reply
            self.sent = []
            return self

        def __exit__(self, *args):
            pass

        def settimeout(self, value):
            assert 0 < value <= 1

        def sendall(self, value):
            self.sent.append(value)

        def recv(self, count):
            chunk, self.remaining = self.remaining[:1], self.remaining[1:]
            return chunk

    connection = Connection()

    def connect(address, timeout):
        assert address == ("127.0.0.1", 5037)
        return connection

    monkeypatch.setattr("desktop_bench.adb.process.socket.create_connection", connect)
    if code:
        with pytest.raises(AdbError, match="^" + code + "$"):
            ProcessRunner().check_server(5037, 41, 1)
    else:
        ProcessRunner().check_server(5037, 41, 1)
    assert connection.sent == [b"000chost:version"]


@pytest.mark.parametrize(
    "error,code", [(ConnectionRefusedError(), None), (TimeoutError(), "ADB_SERVER_UNAVAILABLE")]
)
def test_absent_or_unavailable_server(monkeypatch, error, code):
    def connect(*args, **kwargs):
        raise error

    monkeypatch.setattr("desktop_bench.adb.process.socket.create_connection", connect)
    if code:
        with pytest.raises(AdbError, match=code):
            ProcessRunner().check_server(5037, 41, 1)
    else:
        ProcessRunner().check_server(5037, 41, 1)
