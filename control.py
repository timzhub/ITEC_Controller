# ITEC_Controller/control.py
from __future__ import annotations

from typing import Dict, Optional
import time
import socket
import threading
# local imports
from Itec import ItecDriver, ItecSim
from files import load_config, save_config

class ControlManager:
    def __init__(self, itec_map: Dict[str, str]):
        # Map of label -> IP address
        self.server_port = None
        self.itec_map = itec_map
        self.gui = None

        # One driver per ITEC, keyed by label
        self.drivers: Dict[str, ItecDriver] = {
            label: ItecDriver(addr) for label, addr in itec_map.items()
        }

        # Active ITEC label
        self.active_itec: str = next(iter(itec_map))

        # Per‑ITEC config
        self.config: dict = {}
        # Ramp
        self.ramp_active = False
        self.ramp_Vtarg = None
        self.ramp_rate = 1.0  # V/s

        self.load_for_active()
        self.vs = 12.0 # Vset local
        self.target_reached = False
        self.server_socket = None

    # ------------------------------------------------------------
    # JSON CONFIG HANDLING (per‑ITEC)
    # ------------------------------------------------------------
    def get_remote_state(self) -> bool:
        """
        Returns True if instrument is in REMOTE, False if LOCAL.
        """
        try:
            resp = self.driver._query("SYST:REM?")
            return resp.strip() == "1"
        except:
            return False

    def load_config(self) -> dict:
        return load_config(self.active_itec)

    def save_config(self) -> None:
        save_config(self.active_itec, self.config)

    def load_for_active(self) -> None:
        self.config = self.load_config()

    # ------------------------------------------------------------
    # ITEC SELECTION
    # ------------------------------------------------------------

    def set_active_itec(self, label: str) -> None:
        self.active_itec = label
        self.load_for_active()

    @property
    def driver(self) -> ItecDriver:
        return self.drivers[self.active_itec]

    def ramp_tick(self):
        if not self.ramp_active or self.ramp_Vtarg is None:
            return

        try:
            Vset_now = self.driver.read_Vset()
            self.vs = Vset_now
        except Exception:
            self.ramp_active = False
            return

        target = self.ramp_Vtarg
        step = abs(self.ramp_rate)
        if target < Vset_now:
            step = -step

        next_v = Vset_now + step
        self.target_reached = False

        # Clamp overshoot
        if (step > 0 and next_v > target) or (step < 0 and next_v < target):
            next_v = target

        # Write voltage
        try:
#            self.driver.go_remote()
            self.driver.set_voltage(next_v)

        except Exception:
            self.ramp_active = False
            return

        # Stop when done
        if next_v == target:
            self.target_reached = True
            self.ramp_active = False
            print("Target reached")

    def start_ramp(self, V_target, ramp_rate):
        # Force REMOTE mode for exclusive control
        try:
            self.driver.go_remote()
        except Exception:
            pass
        self.ramp_rate = ramp_rate
        self.ramp_Vtarg = V_target
        self.ramp_active = True
        print(f"Ramp target: {V_target}")

    def stop_ramp(self):
        self.ramp_active = False
        self.driver.go_local()
    # ------------------------------------------------------------
    # COMMANDS
    # ------------------------------------------------------------

    def toggle_output(self) -> None:
        self.driver.toggle_output()

    def set_voltage(self, v: float) -> None:
        self.driver.set_voltage(v)

    def set_current(self, i: float) -> None:
        self.driver.set_current(i)

    def connect(self) -> None:
        self.driver.connect()
        self.driver.clear_status()

    def disconnect(self) -> None:
        self.driver.disconnect()

    def read_settings(self):
        Is = self.driver.read_Iset()
        time.sleep(.2)
        Vs = self.driver.read_Vset()
        self.vs = Vs # save so it can be read back
        time.sleep(.2)
        Pon = self.driver.read_power_en()
        settings = {
            "Vset": Vs,
            "Iset": Is,
            "Power_en": Pon,
        }
        return settings

    def connect_to_itec(self, label):
        ip = self.itec_map[label]

        if ip == "SIM":
            print("Using simulated ITEC")
            driver = ItecSim()
        else:
            driver = ItecDriver(ip)

        self.drivers[label] = driver
        return driver.connect()

    def get_last_Vset(self) -> float:
        return self.vs

    def get_last_Vtarg(self):
        return self.ramp_Vtarg

    def get_ramp_active(self):
        return self.ramp_active

    #----------------------------------------------------------------------------
    #  Server FUNCTIONS
    #----------------------------------------------------------------------------
    def _cmd_start(self):
        self.gui.after(0, self.gui.on_run_cycle)

    def _cmd_stop(self):
        self.gui.after(0, self.gui.on_stop_cycle)

    def _cmd_toggle(self):
        self.gui.after(0, self.gui.on_toggle_output)

    def _cmd_volt(self):
        return f"{self.driver.read_voltage():.3f}"

    def _cmd_amp(self):
        return f"{self.driver.read_current():.3f}"

    def _cmd_vset(self):
        return f"{self.vs:.3f}"

    def _cmd_vis(self):
        v = self.driver.read_voltage()
        i = self.driver.read_current()
        p = v * i
        vs = self.vs
        return f"{v:.3f},{i:.3f},{p:.3f},{vs:.3f}"

    def _cmd_cycle(self):
        return f"{self.gui.cycle_num}.{self.gui.subcycle}"

    def _cmd_all(self):
        v = self.driver.read_voltage()
        i = self.driver.read_current()
        p = v * i
        vs = self.vs
        cycle = self.gui.cycle_num
        sub = self.gui.subcycle
        return f"{v:.3f},{i:.3f},{p:.3f},{vs:.3f},{cycle}.{sub}"

    def _client_handler(self, conn):
        """
        Handles a single client connection.
        Runs in its own thread.
        """
        try:
            with conn:
                while True:
                    data = conn.recv(1024)
                    if not data:
                        break

                    cmd = data.decode().strip().upper()
                    print(f"[SERVER] Received: {cmd}")

                    # -------------------------
                    # COMMAND DISPATCH  MAP
                    # SEE data_classes.py for list if changing or editing names
                    # -------------------------
                    command_table = {
                        "START": self._cmd_start,
                        "STOP": self._cmd_stop,
                        "TOGGLE": self._cmd_toggle,

                        "?VOLT": self._cmd_volt,
                        "?AMP": self._cmd_amp,
                        "?VSET": self._cmd_vset,

                        "?VIS": self._cmd_vis,
                        "?ALL": self._cmd_all,
                        "?CYCLE": self._cmd_cycle,
                    }

                    # -------------------------
                    # DISPATCH
                    # -------------------------
                    if cmd in command_table:
                        result = command_table[cmd]()

                        # GUI actions return None → send OK
                        if result is None:
                            conn.sendall(b"OK\n")
                        else:
                            conn.sendall((str(result) + "\n").encode())

                    else:
                        conn.sendall(b"ERR:UNKNOWN\n")

        except Exception as e:
            print("[SERVER] Client handler error:", e)

    def old_client_handler(self, conn):
        """
        Handles a single client connection.
        Runs in its own thread.
        """
        try:
            with conn:
                while True:
                    data = conn.recv(1024)
                    if not data:
                        break
                    cmd = data.decode().strip().upper()
                    print(f"[SERVER] Received: {cmd}")

                    if cmd == "START":
                        self.gui.after(0, self.gui.on_run_cycle)
                        conn.sendall(b"OK\n")

                    elif cmd == "STOP":
                        self.gui.after(0, self.gui.on_stop_cycle)
                        conn.sendall(b"OK\n")

                    elif cmd == "TOGGLE":
                        #self.toggle_output()
                        self.gui.after(0, self.gui.on_toggle_output)
                        conn.sendall(b"OK\n")

                    elif cmd == "?VOLT":
                        v = self.driver.read_voltage()
                        msg = f"{v:.3f}"
                        conn.sendall(msg.encode())

                    elif cmd == "?AMP":
                        i = self.driver.read_current()
                        msg = f"{i:.3f}"
                        conn.sendall(msg.encode())

                    elif cmd == "?VSET":
                        vs = self.vs
                        msg = f"{vs:.3f}"
                        conn.sendall(msg.encode())

                    elif cmd == "?VIS":
                        v = self.driver.read_voltage()
                        i = self.driver.read_current()
                        p = v * i
                        vs = self.vs # the last one saved so its not read again
                        msg = f"{v:.3f},{i:.3f},{p:.3f},{vs:.3f}\n"
                        conn.sendall(msg.encode())

                    elif cmd == "CYCLE":
                        cycle_num = self.gui.cycle_num
                        sub = self.gui.subcycle
                        conn.sendall(f"{cycle_num}.{sub}\n".encode())

                    elif cmd == "?ALL":
                        v = self.driver.read_voltage()
                        i = self.driver.read_current()
                        p = v * i
                        vs = self.vs # the last one saved so its not read again
                        cycle = self.gui.cycle_num
                        sub = self.gui.subcycle
                        msg = f"{v:.3f},{i:.3f},{p:.3f},{vs:.3f},{cycle}.{sub}\n"
                        conn.sendall(msg.encode())
                    else:
                        conn.sendall(b"ERR:UNKNOWN\n")
                    #"""

        except Exception as e:
            print("[SERVER] Client handler error:", e)

    def start_server(self, port):
        self.server_port = port
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_socket.bind(("0.0.0.0", port))
        self.server_socket.listen(5)

        threading.Thread(
            target=self._server_thread,
            args=(self.server_socket,),
            daemon=True
        ).start()
        print(f"[SERVER] Listening on port {port}")

    def _server_thread(self, server_socket):
        while True:
            conn, addr = server_socket.accept()
            print(f"[SERVER] Client connected: {addr}")

            threading.Thread(
                target=self._client_handler,
                args=(conn,),
                daemon=True
            ).start()

    def on_connect_port(self, port):
        """
        Start the server listener on the selected port (5001 or 5002).
        This does NOT connect to anything — it opens a listening socket.
        """
        try:
            self.server_port = port
            self.start_server(port)
            return True

        except Exception as e:
            print("Server start failed:", e)
            return False

