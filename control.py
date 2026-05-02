# ITEC_Controller/control.py
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

from Itec import ItecDriver
from files import load_config, save_config

import threading
import time

@dataclass
class Readings:
    voltage: float
    current: float
    power: float
    output_on: bool
    v_set: float
    i_set: float
    remote: bool = False   # <-- ADD THIS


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

        # Limits
        self.v_min: Optional[float] = None
        self.v_max: Optional[float] = None
        self.i_min: Optional[float] = None
        self.i_max: Optional[float] = None

        # Safety
        self.safety_enabled: bool = False
        self.fault_active: bool = False
        self.fault: Optional[str] = None
        # Ramp
        self.ramp_active = False
        self.ramp_target = None
        self.ramp_rate = 1.0  # V/s

        self.load_for_active()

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

        limits = self.config.get("limits", {})
        self.v_min = limits.get("v_min")
        self.v_max = limits.get("v_max")
        self.i_min = limits.get("i_min")
        self.i_max = limits.get("i_max")

        self.safety_enabled = self.config.get("safety_enabled", False)
        self.fault_active = False
        self.fault = None

    # ------------------------------------------------------------
    # ITEC SELECTION
    # ------------------------------------------------------------

    def set_active_itec(self, label: str) -> None:
        self.active_itec = label
        self.load_for_active()

    @property
    def driver(self) -> ItecDriver:
        return self.drivers[self.active_itec]

    # ------------------------------------------------------------
    # LIMITS + SAFETY
    # ------------------------------------------------------------

    def get_limits(self) -> dict:
        return {
            "v_min": self.v_min,
            "v_max": self.v_max,
            "i_min": self.i_min,
            "i_max": self.i_max,
        }

    def save_limits(self, limits: dict) -> None:
        self.v_min = limits.get("v_min")
        self.v_max = limits.get("v_max")
        self.i_min = limits.get("i_min")
        self.i_max = limits.get("i_max")

        self.config["limits"] = {
            "v_min": self.v_min,
            "v_max": self.v_max,
            "i_min": self.i_min,
            "i_max": self.i_max,
        }

        self.save_config()

    def set_safety_enabled(self, enabled: bool) -> None:
        self.safety_enabled = enabled
        self.config["safety_enabled"] = enabled
        self.save_config()

    def clear_fault(self) -> None:
        self.fault_active = False
        self.fault = None

    def _check_limits(self, v: Optional[float], i: Optional[float]) -> None:
        if not self.safety_enabled:
            return

        violation = False
        reason = []

        if v is not None:
            if self.v_min is not None and v < self.v_min:
                violation = True
                reason.append("V < Vmin")
            if self.v_max is not None and v > self.v_max:
                violation = True
                reason.append("V > Vmax")

        if i is not None:
            if self.i_min is not None and i < self.i_min:
                violation = True
                reason.append("I < Imin")
            if self.i_max is not None and i > self.i_max:
                violation = True
                reason.append("I > Imax")

        if violation:
            self.fault_active = True
            self.fault = ", ".join(reason)

            # ---------------------------------------------------------
            # External Control Safety: disable external control on fault
            # ---------------------------------------------------------
            if hasattr(self, "gui"):
                self.gui.disable_external_control()

    def ramp_tick(self):
        if not self.ramp_active or self.ramp_target is None:
            return

        try:
            state = self.driver.read_state()
            current_v = float(state.v_set)
        except Exception:
            self.ramp_active = False
            return

        target = self.ramp_target
        step = abs(self.ramp_rate)
        if target < current_v:
            step = -step

        next_v = current_v + step

        # Clamp overshoot
        if (step > 0 and next_v > target) or (step < 0 and next_v < target):
            next_v = target

        # Safety check
        self._check_limits(next_v, None)
        if self.fault_active:
            self.ramp_active = False
            if hasattr(self, "gui"):
                self.gui.disable_external_control()
            return

        # Write voltage
        try:
            self.driver.go_remote()
            self.driver.set_voltage(next_v)
    #        self.driver.go_local()
        except Exception:
            self.ramp_active = False
            return

        # Stop when done
        if next_v == target:
            self.ramp_active = False

    # ------------------------------------------------------------
    # READING (matches your driver exactly)
    # ------------------------------------------------------------

    def read(self) -> Readings:
        """
        Your ItecDriver exposes:
            read_state() -> ItecState
        with fields:
            voltage, current, power, output_on, v_set, i_set
        """

        state = self.driver.read_state()

        r = Readings(
            voltage=float(state.voltage),
            current=float(state.current),
            power=float(state.power),
            output_on=bool(state.output_on),
            v_set=float(state.v_set),
            i_set=float(state.i_set),
            remote=bool(state.remote)
        )

        self._check_limits(r.voltage, r.current)
        return r

    # ------------------------------------------------------------
    # COMMANDS
    # ------------------------------------------------------------

    def toggle_output(self) -> None:
        if self.fault_active:
            if hasattr(self, "gui"):
                self.gui.disable_external_control()
            return
        self.driver.toggle_output()
#        self.driver.go_local()

    def set_voltage(self, v: float) -> None:
        self._check_limits(v, None)
        if not self.fault_active:
            self.driver.set_voltage(v)
#            self.driver.go_local()
        else:
            if hasattr(self, "gui"):
                self.gui.disable_external_control()

    def set_current(self, i: float) -> None:
        self._check_limits(None, i)
        if not self.fault_active:
            self.driver.set_current(i)
#            self.driver.go_local()
        else:
            if hasattr(self, "gui"):
                self.gui.disable_external_control()

    def go_local(self) -> None:
        self.driver.go_local()

    def start_ramp(self, target):
        # Force REMOTE mode for exclusive control
        try:
            self.driver.go_remote()
        except Exception:
            pass
        self.ramp_target = target
        self.ramp_active = True