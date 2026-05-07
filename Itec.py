import socket
import threading
import time

TCP_TIMEOUT = 2.0      # seconds – adjust as needed
TCP_RETRY_DELAY = 0.5  # seconds – delay before reconnect


class ItecDriver:
    def __init__(self, host: str, port: int = 5025, name: str | None = None):
        self.host = host
        self.port = port
        self.name = name or f"{host}:{port}"

        self.sock: socket.socket | None = None
        self.lock = threading.Lock()
        self.connected = False
        self.output_enable = False
    # ---------- Low-level socket management ----------

    def _open_socket(self) -> socket.socket:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(TCP_TIMEOUT)
        s.connect((self.host, self.port))
        return s

    def connect(self):
        """Open a persistent socket if not already connected."""
        with self.lock:
            if self.connected and self.sock is not None:
                return

            try:
                self.sock = self._open_socket()
                self.connected = True
                print(f"[ITEC {self.name}] Connected")
            except Exception as e:
                self.sock = None
                self.connected = False
                print(f"[ITEC {self.name}] Connect failed:", e)

    def disconnect(self):
        """Close the persistent socket."""
        with self.lock:
            if self.sock is not None:
                try:
                    self.sock.close()
                except Exception:
                    pass
            self.sock = None
            self.connected = False
            print(f"[ITEC {self.name}] Disconnected")

    def _ensure_connected(self):
        """Ensure we have a live socket; try to reconnect if needed."""
        if not self.connected or self.sock is None:
            self.connect()
        if not self.connected or self.sock is None:
            raise RuntimeError(f"[ITEC {self.name}] Not connected")

    # ---------- SCPI send/query helpers ----------

    def _send(self, cmd: str):
        """Send a SCPI command without expecting a reply."""
        with self.lock:
            self._ensure_connected()
            try:
                data = (cmd + "\n").encode()
                self.sock.sendall(data)
            except Exception as e:
                print(f"[ITEC {self.name}] Send failed:", e)
                # Drop socket and mark disconnected
                try:
                    self.sock.close()
                except Exception:
                    pass
                self.sock = None
                self.connected = False
                raise

    def _recv_line(self) -> str:
        """Receive a single line (terminated by \\n)."""
        chunks = []
        while True:
            chunk = self.sock.recv(4096)
            if not chunk:
                # Connection closed by peer
                raise ConnectionError("Socket closed by peer")
            chunks.append(chunk)
            if b"\n" in chunk:
                break
        data = b"".join(chunks)
        # Take up to first newline
        line = data.split(b"\n", 1)[0]
        return line.decode().strip()

    def _query(self, cmd: str) -> str:
        """
        Send a SCPI command and return a single-line response.
        Thread-safe and auto-reconnecting.
        """
        with self.lock:
            self._ensure_connected()
            try:
                data = (cmd + "\n").encode()
                self.sock.sendall(data)
                resp = self._recv_line()
                return resp
            except Exception as e:
                print(f"[ITEC {self.name}] Query failed:", e)
                # Drop socket and mark disconnected
                try:
                    self.sock.close()
                except Exception:
                    pass
                self.sock = None
                self.connected = False

                # Optional: one retry after short delay
                time.sleep(TCP_RETRY_DELAY)
                self._ensure_connected()
                try:
                    data = (cmd + "\n").encode()
                    self.sock.sendall(data)
                    resp = self._recv_line()
                    return resp
                except Exception as e2:
                    print(f"[ITEC {self.name}] Query retry failed:", e2)
                    try:
                        self.sock.close()
                    except Exception:
                        pass
                    self.sock = None
                    self.connected = False
                    raise

    # ---------- Convenience methods ----------

    def read_voltage(self) -> float:
        if self.connected:
            return float(self._query("MEAS:VOLT?"))
        else:
            return float('nan')

    def read_current(self) -> float:
        if self.connected:
            return float(self._query("MEAS:CURR?"))
        else:
            return float('nan')

    def read_power(self) -> float:
        if self.connected:
            return float(self._query("MEAS:POW?"))
        else:
            return float('nan')

    def set_voltage(self, value: float):
        if self.connected:
            self._send(f"VOLT {value}")
            print(f"VOLT {value}")

    def set_current(self, value: float):
        if self.connected:
            self._send(f"CURR {value}")
            print(f"CURR {value}")

    def go_remote(self):
        if self.connected:
            self._send("SYST:REM")

    def go_local(self):
        if self.connected:
            self._send("SYST:LOC")

    def toggle_output(self):
        if not self.connected:
            print("NOT CONNECTED")
            return
        if self.output_enable:
            self._send("OUTP OFF")
            self.output_enable = False
            print("OFF")
        else:
            self._send("OUTP ON")
            self.output_enable = True
            print("ON")
