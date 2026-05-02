import json
import os
import threading
import time


class ExternalCommandWatcher:
    """
    Watches an external JSON file for commands and notifies the control layer
    when values change. Safe, non-blocking, and designed for 10-second polling.
    """

    def __init__(self, control, filepath="external_commands.json", interval=10):
        self.control = control
        self.filepath = filepath
        self.interval = interval
        self.last_cmd = None
        self._stop_flag = False

        # Background thread
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    # ---------------------------------------------------------
    # Background loop
    # ---------------------------------------------------------
    def _loop(self):
        while not self._stop_flag:
            self._check_file()
            time.sleep(self.interval)

    # ---------------------------------------------------------
    # Read and process JSON file
    # ---------------------------------------------------------
    def _check_file(self):
        # If GUI disabled external control, stop immediately
        if not self.control.gui.external_enabled.get():
            self.stop()
            return

        if not os.path.exists(self.filepath):
            return

        try:
            with open(self.filepath, "r") as f:
                cmd = json.load(f)
        except Exception:
            return  # ignore bad JSON or partial writes

        # If unchanged, do nothing
        if cmd == self.last_cmd:
            return

        # Update cache
        previous = self.last_cmd
        self.last_cmd = cmd

        # Process only changed fields
        self._process(cmd, previous)

    # ---------------------------------------------------------
    # Process commands
    # ---------------------------------------------------------
    def _process(self, cmd, previous):
        """
        Only act on fields that changed since last read.
        GUI owns disable logic, so any GUI interaction will stop this watcher.
        """

        # -------------------------
        # Voltage command
        # -------------------------
        if "set_voltage" in cmd:
            new_v = cmd["set_voltage"]
            old_v = previous.get("set_voltage") if previous else None

            if new_v != old_v:
                self.control.set_voltage(new_v)

        # -------------------------
        # Output enable/disable
        # -------------------------
        if "enable_output" in cmd:
            new_state = cmd["enable_output"]
            old_state = previous.get("enable_output") if previous else None

            if new_state != old_state:
                # Read current output state
                try:
                    current = self.control.read().output_on
                except Exception:
                    return  # cannot safely toggle

                # Turn ON only if currently OFF
                if new_state and not current:
                    self.control.toggle_output()

                # Turn OFF only if currently ON
                if not new_state and current:
                    self.control.toggle_output()

    # ---------------------------------------------------------
    # Stop watcher
    # ---------------------------------------------------------
    def stop(self):
        self._stop_flag = True