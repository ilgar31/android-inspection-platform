"""Bounded subprocess execution; never expose raw command errors to the operator."""

import os
import socket
import subprocess
import threading
import time
from dataclasses import dataclass


class AdbError(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class Output:
    stdout: str
    stderr: str
    returncode: int


class ProcessRunner:
    def check_server(self, port: int, protocol: int, timeout: float):
        """Probe host:version without allowing adb to replace an incompatible daemon."""
        deadline = time.monotonic() + timeout
        try:
            connection = socket.create_connection(("127.0.0.1", port), timeout=timeout)
        except ConnectionRefusedError:
            return  # adb may start its daemon only when the chosen port is unused.
        except OSError:
            raise AdbError("ADB_SERVER_UNAVAILABLE") from None
        with connection:

            def receive(count):
                result = b""
                while len(result) < count:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError
                    connection.settimeout(remaining)
                    chunk = connection.recv(count - len(result))
                    if not chunk:
                        raise ValueError("closed server")
                    result += chunk
                return result

            try:
                connection.settimeout(max(0.001, deadline - time.monotonic()))
                connection.sendall(b"000chost:version")
                header = receive(4)
                if header == b"OKAY":
                    length = int(receive(4), 16)
                    if length != 4:
                        raise ValueError("invalid version length")
                    header = receive(4)
                actual = int(header, 16)
            except (OSError, ValueError):
                raise AdbError("ADB_SERVER_UNAVAILABLE") from None
            if actual != protocol:
                raise AdbError("ADB_SERVER_VERSION_CONFLICT")

    def run(
        self,
        argv: list[str],
        *,
        timeout: float = 5,
        max_output: int = 65536,
        input_data: bytes | None = None,
        cancel_event: threading.Event | None = None,
    ) -> Output:
        if timeout <= 0 or max_output < 1:
            raise ValueError("positive process limits required")
        if input_data is not None and (not isinstance(input_data, bytes) or len(input_data) > 4096):
            raise ValueError("bounded bootstrap input required")
        environment = os.environ.copy()
        for key in (
            "ADB_SERVER_SOCKET",
            "ANDROID_ADB_SERVER_PORT",
            "ADB_SERVER_PORT",
            "ANDROID_SERIAL",
        ):
            environment.pop(key, None)
        try:
            process = subprocess.Popen(
                argv,
                shell=False,
                stdin=subprocess.PIPE if input_data is not None else subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=environment,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        except OSError:
            raise AdbError("ADB_EXEC_FAILED") from None
        buffers = [bytearray(), bytearray()]
        lock = threading.Lock()
        exceeded = threading.Event()
        total = 0

        def drain(stream, index):
            nonlocal total
            while chunk := stream.read(4096):
                with lock:
                    remaining = max(0, max_output - total)
                    buffers[index].extend(chunk[:remaining])
                    total += len(chunk)
                    if total > max_output:
                        exceeded.set()
                        try:
                            process.kill()
                        except OSError:
                            pass

        threads = [
            threading.Thread(target=drain, args=(stream, index), daemon=True)
            for index, stream in enumerate((process.stdout, process.stderr))
        ]
        for thread in threads:
            thread.start()
        writer = None
        if input_data is not None:

            def write_input():
                try:
                    process.stdin.write(input_data)
                    process.stdin.flush()
                except (OSError, ValueError):
                    pass
                finally:
                    process.stdin.close()

            writer = threading.Thread(target=write_input, daemon=True)
            writer.start()
        timed_out = False
        cancelled = False
        external_cancelled = False
        try:
            if cancel_event is None:
                process.wait(timeout=timeout)
            else:
                deadline = time.monotonic() + timeout
                while process.poll() is None:
                    if cancel_event.is_set():
                        external_cancelled = True
                        process.kill()
                        process.wait()
                        break
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise subprocess.TimeoutExpired(argv, timeout)
                    try:
                        process.wait(timeout=min(0.1, remaining))
                    except subprocess.TimeoutExpired:
                        continue
        except subprocess.TimeoutExpired:
            timed_out = True
            process.kill()
            process.wait()
        except KeyboardInterrupt:
            cancelled = True
            process.kill()
            process.wait()
        for thread in threads:
            thread.join(timeout=1)
        if writer is not None:
            writer.join(timeout=1)
        if any(thread.is_alive() for thread in threads):
            raise AdbError("ADB_EXEC_FAILED")
        try:
            if external_cancelled:
                raise AdbError("OPERATION_CANCELLED")
            if cancelled:
                raise KeyboardInterrupt
            if timed_out:
                raise AdbError("ADB_TIMEOUT")
            if exceeded.is_set():
                raise AdbError("ADB_OUTPUT_LIMIT")
            texts = [buffer.decode("utf-8", errors="strict") for buffer in buffers]
        except UnicodeError:
            raise AdbError("ADB_INVALID_OUTPUT") from None
        finally:
            process.stdout.close()
            process.stderr.close()
        return Output(texts[0], texts[1], process.returncode)
