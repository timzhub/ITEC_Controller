# ITEC_Controller/control.py
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

from Itec import ItecDriver, ItecSim
from files import load_config, save_config

import time


class ControlManager:
    def __init__(self, itec_map: Dict[str, str]):
        # Map of label -> IP address
        self.itec_map = itec_map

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
