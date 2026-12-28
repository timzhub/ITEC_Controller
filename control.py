# ITEC_Controller/control.py
from __future__ import annotations

from typing import Dict, Optional
import time
import socket
import threading
# local imports
from Itec import ItecDriver, ItecSim
from data_classes import COMMANDS
from itec_simulator import ItecSimulator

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

        self.Vs = 12.0 # Vset local
        self.Is = 80.0 # Vset local
        self.Pon = False
        self.settings = {
            "Vs": self.Vs,
            "Is": self.Is,
            "Power_en": self.Pon,
        }
        self.target_reached = False
        self.server_socket = None

        # Local TCP simulator. While it runs, every connection goes to it.
        self.simulator = ItecSimulator()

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

    # ------------------------------------------------------------
    # ITEC SELECTION
    # ------------------------------------------------------------

    def set_active_itec(self, label: str) -> None:
        self.active_itec = label

    @property
    def driver(self) -> ItecDriver:
        return self.drivers[self.active_itec]

    def ramp_tick(self):
        if not self.ramp_active or self.ramp_Vtarg is None:
            return

        try:
            Vset_now = self.driver.read_Vset()
            self.Vs = Vset_now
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
        self.Is = self.driver.read_Iset()
        time.sleep(.2)
        self.Vs = self.driver.read_Vset()
        time.sleep(.2)
        self.Pon = self.driver.read_power_en()
        self.settings = {
            "Vs": self.Vs,
            "Is": self.Is,
            "Power_en": self.Pon,
        }
        return self.settings

    def any_connected(self) -> bool:
        return any(d.connected for d in self.drivers.values())

    def stop_simulator(self):
        for driver in self.drivers.values():
            if driver.connected:
                driver.disconnect()
        self.simulator.stop()

    def connect_to_itec(self, label):
        ip = self.itec_map[label]

        if self.simulator.running:
            print("connecting to simulator in place of:", label)
            driver = ItecDriver(self.simulator.host, self.simulator.port, name="SIMULATOR")
        elif ip == "SIM":
            print("Using simulated ITEC")
            driver = ItecSim()
        else:
            print("connecting to:",ip)
            driver = ItecDriver(ip)

        self.drivers[label] = driver
        return driver.connect()

    def read_Vset(self) -> float:
        """Read the actual setpoint from the ITEC and remember it."""
        self.Vs = self.driver.read_Vset()
        return self.Vs

    def get_last_Vset(self) -> float:
        return self.Vs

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
        return f"{self.Vs:.3f}"
    def _cmd_settings(self):
        return self.settings

    def _cmd_vis(self):
        v = self.driver.read_voltage()
        i = self.driver.read_current()
        p = v * i
        vs = self.Vs
        return f"{v:.3f},{i:.3f},{p:.3f},{vs:.3f}"

    def _cmd_cycle(self):
        return f"{self.gui.cycle_num}.{self.gui.subcycle}"

    def _cmd_name(self):
        #todo needs work
        return "no name"

    def _cmd_all(self):
        v = self.driver.read_voltage()
        i = self.driver.read_current()
        p = v * i
        vs = self.Vs
        cycle = self.gui.cycle_num
        sub = self.gui.subcycle
        return f"{v:.3f},{i:.3f},{p:.3f},{vs:.3f},{cycle}.{sub}"

    def build_command_table(self):
        return {cmd.name: getattr(self, cmd.handler) for cmd in COMMANDS}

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
                    # DEBUG print(f"[SERVER] Received: {cmd}")

                    command_table = self.build_command_table()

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
            port = self.server_port
            conn, addr = server_socket.accept()
            print(f"[SERVER] Client connected: {addr} port{port}")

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
            print("connected to port:",port)
            return True

        except Exception as e:
            print("Server start failed:", e)
            return False

