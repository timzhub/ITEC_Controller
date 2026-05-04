# ITEC_Controller/Itec.py
import socket
from dataclasses import dataclass


TCP_TIMEOUT = 2.0  # seconds
TCP_PORT_DEFAULT = 5025


@dataclass
class ItecState:
    voltage: float
    current: float
    power: float
    v_set: float
    i_set: float
    output_on: bool
    remote: bool = False   # <-- ADD THIS LINE

class ItecDriver:
    """
    TCP SCPI driver for IT-M3906C over port 5025.

    Address format: "IP" or "IP:PORT"
    Example: "192.168.1.101" or "192.168.1.101:5025"
    """

    def __init__(self, address: str):
        if ":" in address:
            host, port_str = address.split(":", 1)
            port = int(port_str)
        else:
            host = address
            port = TCP_PORT_DEFAULT

        self.host = host
        self.port = port

    # --- low-level helpers (one-shot connection per command) ---

    def _open_socket(self) -> socket.socket:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(TCP_TIMEOUT)
        s.connect((self.host, self.port))
        return s

    def _write(self, cmd: str):
        with self._open_socket() as s:
            s.sendall((cmd + "\n").encode("ascii"))

    def _query(self, cmd: str) -> str:
        with self._open_socket() as s:
            s.sendall((cmd + "\n").encode("ascii"))
            data = s.recv(4096)
        return data.decode("ascii").strip()

    # --- high-level SCPI API ---

    def set_voltage(self, value: float):
        self._write(f"VOLT {value}")

    def set_current(self, value: float):
        self._write(f"CURR {value}")

    def toggle_output(self):
        state = self._query("OUTP?")
        if state == "1":
            self._write("OUTP OFF")
        else:
            self._write("OUTP ON")

    def set_output(self, on: bool):
        self._write("OUTP ON" if on else "OUTP OFF")

    def go_local(self):
        self._write("SYST:LOC")

    def go_remote(self):
        self._write("SYST:REM")

    def read_state(self) -> ItecState:
        v = float(self._query("MEAS:VOLT?") or 0)
        c = float(self._query("MEAS:CURR?") or 0)
        p = v * c

        vset = float(self._query("SOUR:VOLT?") or 0)
        iset = float(self._query("SOUR:CURR?") or 0)

        # NEW: read remote/local state
        try:
            rem = self._query("SYST:REM?")
            is_remote = bool(int(rem.strip()))
        except Exception:
            is_remote = False

        return ItecState(
            voltage=v,
            current=c,
            power=p,
            v_set=vset,
            i_set=iset,
            output_on=self._query("OUTP?").strip() == "1",
            remote=is_remote,  # NEW FIELD
        )