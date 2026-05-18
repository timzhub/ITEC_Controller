import socket
import threading
import time
import random
from dataclasses import dataclass

TCP_TIMEOUT = 0.3     # seconds – adjust as needed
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

    # ---------------------------------------------------------
    # SCPI COMMAND LIST for reference and possible usage
    # ---------------------------------------------------------
    Spci_Command_dict = [
        ("*IDN?", "*IDN?"),
        ("Read Voltage", "MEAS:VOLT?"),
        ("Read Current", "MEAS:CURR?"),
        ("Read Power", "MEAS:POW?"),
        ("Read V-Set", "VOLT?"),
        ("Read I-Set", "CURR?"),
        ("Read Output State", "OUTP?"),
        ("Read Error", "SYST:ERR?"),
        ("Set Voltage", "VOLT "),
        ("Set Current", "CURR "),
        ("Output ON", "OUTP ON"),
        ("Output OFF", "OUTP OFF"),
        ("Remote Mode", "SYST:REM"),
        ("Local Mode", "SYST:LOC"),
        ("MULTI QUERY", "MEAS:VOLT?;MEAS:CURR?;MEAS:POW?")
    ]

    # ---------- Low-level socket management ----------

    def _open_socket(self) -> socket.socket:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(TCP_TIMEOUT)
        s.connect((self.host, self.port))
        return s

    def connect(self):
        """Open a persistent socket if not already connected."""
        with self.lock:
            # Already connected
            if self.connected and self.sock is not None:
                return True
            try:
                self.sock = self._open_socket()
                self.connected = True
                print(f"[ITEC {self.name}] Connected")
                return True
            except Exception as e:
                self.sock = None
                self.connected = False
                print(f"[ITEC {self.name}] Connect failed:", e)
                return False

    def disconnect(self):
        try:
            if self.sock:
                self.sock.close()
        finally:
            self.sock = None
            self.connected = False

        print(f"[ITEC {self.name}] Disconnected")

    def _ensure_connected(self):
        """Ensure we have a live socket; try to reconnect if needed."""
        if self.connected and self.sock:
            return True
        try:
            print("DEBUG: at ensure connected..retry connecting sock")
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(0.3)  # short timeout for GUI safety
            sock.connect((self.host, self.port))
            self.sock = sock
            self.connected = True
            return True

        except Exception as e:
            print(f"[ITEC {self.name}] Connect failed:", e)
            self.sock = None
            self.connected = False
            return False  # 🔥 DO NOT RAISE

    def old_ensure_connected(self):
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
        with self.lock:

            # Try to connect (non-blocking)
            if not self._ensure_connected():
                return "nan"
            try:
                self.sock.sendall((cmd + "\n").encode())
                return self._recv_line()
            except Exception as e:
                print(f"[ITEC {self.name}] Query failed:", e)

                # Drop socket
                try:
                    print("DEBUG: closing sock")
                    self.sock.close()
                except:
                    print("DEBUG: closing sock exception")
                    pass
                self.sock = None
                self.connected = False

                # Retry once
                time.sleep(TCP_RETRY_DELAY)
                if not self._ensure_connected():
                    return "nan"
                try:
                    self.sock.sendall((cmd + "\n").encode())
                    return self._recv_line()
                except Exception as e2:
                    print(f"[ITEC {self.name}] Query retry failed:", e2)
                    try:
                        self.sock.close()
                    except:
                        pass
                    self.sock = None
                    self.connected = False
                    return "nan"
    def _oldquery(self, cmd: str) -> str:
        """
        Send a SCPI command and return a single-line response.
        Thread-safe and auto-reconnecting.
        """
        with self.lock:
            self._ensure_connected()
            try:
                data = (cmd + "\n").encode()
                self.sock.sendall(data)
 #               self.sock.sendall(b"*OPC?\n") # wait for compete
                resp = self._recv_line()
                return resp
            except Exception as e:
                print(f"[ITEC {self.name}] Query failed:", e)

                # Drop socket
                try:
                    self.sock.close()
                except Exception:
                    pass
                self.sock = None
                self.connected = False

                # Retry once
                time.sleep(TCP_RETRY_DELAY)
                try:
                    self._ensure_connected()
                    data = (cmd + "\n").encode()
                    self.sock.sendall(data)
#                    self.sock.sendall(b"*OPC?\n")  # wait for compete
                    resp = self._recv_line()
                    return resp
                except Exception as e2:
                    print(f"[ITEC {self.name}] Query retry failed:", e2)

                    # Drop socket again
                    try:
                        self.sock.close()
                    except Exception:
                        pass
                    self.sock = None
                    self.connected = False

                    # *** KEY CHANGE: DO NOT RAISE ***
                    # Return a sentinel so read_*() can convert to float('nan')
                    return "nan"    # ---------- Convenience methods ----------

    def wait_opc(self):
        """Send *OPC? and wait for the instrument to report completion."""
        self._send("*OPC?")
        resp = self._recv_line()
        return resp.strip() == "1"

    def clear_status(self):
        self._send("*CLS")
        self.wait_opc()  # optional but recommended

    def read_Vset(self) -> float:
        if self.connected:
            return float(self._query("VOLT?"))
        else:
            return float('nan')

    def read_Iset(self) -> float:
        if self.connected:
            return float(self._query("CURR?"))
        else:
            return float('nan')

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

    def read_power_en(self) -> int:
        if self.connected:
            return int(self._query("OUTP?"))
        else:
            # keep API consistent; caller should treat this as "unknown"
            return 0

    def set_voltage(self, value: float):
        if self.connected:
            self._send(f"VOLT {value}")
            self.wait_opc()
            print(f"VOLT {value}")

    def set_current(self, value: float):
        if self.connected:
            self._send(f"CURR {value}")
            self.wait_opc()
            print(f"CURR {value}")

    def go_remote(self):
        if self.connected:
            self._send("SYST:REM")
            self.wait_opc()

    def go_local(self):
        if self.connected:
            self._send("SYST:LOC")
            self.wait_opc()

    def toggle_output(self):
        if not self.connected:
            print("NOT CONNECTED")
            return
        if self.output_enable:
            self._send("OUTP OFF")
            self.wait_opc()
            self.output_enable = False
            print("OFF")
        else:
            self._send("OUTP ON")
            self.wait_opc()
            self.output_enable = True
            print("ON")


#===============================================================================
#============ ITEC SIMULATOR DRIVER ============================================
#===============================================================================

class ItecSim(ItecDriver):
    """
    Simulation driver that mimics the ItecDriver API so the GUI/poll loop
    can call the same methods (read_Iset, read_voltage, etc.) without caring
    whether it's real hardware or simulated.
    """
    def __init__(self):
        super().__init__(host="SIM", port=0, name="SIM")
        self._vset = 0.0
        self._iset = 0.0
        self._vout = 0.0
        self._iout = 0.0
        self.output_enable = False
        self.connected = False

    # --- Connection management overrides ---

    def connect(self):
        print("SIM: connect()")
        self.connected = True
        return True

    def disconnect(self):
        print("SIM: disconnect()")
        self.connected = False

    # --- Simulated measurements and settings ---

    def read_Vset(self) -> float:
        return self._vset

    def read_Iset(self) -> float:
        return self._iset

    def read_voltage(self) -> float:
        # simple: output tracks setpoint when enabled, 0 otherwise
        if self.output_enable:
            # small noise to look alive
            return self._vset + random.uniform(-0.02, 0.02)
        else:
            return 0.0

    def read_current(self) -> float:
        if self.output_enable:
            return self._iset + random.uniform(-0.01, 0.01)
        else:
            return 0.0

    def read_power(self) -> float:
        v = self.read_voltage()
        i = self.read_current()
        return v * i

    def read_power_en(self) -> int:
        return 1 if self.output_enable else 0

    def set_voltage(self, value: float):
        self._vset = float(value)
        # for simplicity, track output to setpoint when enabled
        if self.output_enable:
            self._vout = self._vset
        print(f"SIM VOLT {self._vset}")

    def set_current(self, value: float):
        self._iset = float(value)
        if self.output_enable:
            self._iout = self._iset
        print(f"SIM CURR {self._iset}")

    def toggle_output(self):
        if self.output_enable:
            self.output_enable = False
            print("SIM OUTP OFF")
        else:
            self.output_enable = True
            # snap outputs to setpoints when turning on
            self._vout = self._vset
            self._iout = self._iset
            print("SIM OUTP ON")

    # Optional: override go_remote/go_local as no-ops
    def go_remote(self):
        print("SIM: go_remote() (no-op)")

    def go_local(self):
        print("SIM: go_local() (no-op)")