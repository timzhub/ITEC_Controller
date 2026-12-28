# ITEC_Controller/files.py
import os
import re
import json
from typing import Any

from data_classes import CycleStep, CycleProgram, ColorConfig
from data_classes import DeviceConfig


# ---------------------------------------------------------
# LOAD/SAVE CYCLE PROGRAM FROM JSON
# ---------------------------------------------------------
def load_cycle_program(path: str) -> tuple[CycleProgram, Any] | None:
    if not os.path.exists(path):
        print(f"[CYCLE LOAD] File not found: {path}")
        return None

    try:
        with open(path, "r") as f:
            data = json.load(f)

        # ----- Load Steps -----
        steps_json = data.get("steps", [])
        steps = []

        for entry in steps_json:
            steps.append(
                CycleStep(
                    name=entry.get("name", ""),
                    target_voltage=float(entry.get("target_voltage", 0.0)),
                    ramp_rate=float(entry.get("ramp_rate", 0.0)),
                    duration_s=float(entry.get("duration_s", 0.0)),
                )
            )

        # Pad to 4 steps if needed
        # ----- Load Config (NEW) -----
        config_list = data.get("config", [{}])
        config_dict = config_list[0] if config_list else {}
        device_config = DeviceConfig(values=config_dict)
        color_list = data["colorlist"]
        print ("GOT",color_list)
        return CycleProgram(steps=steps, config=device_config) , color_list


    except Exception as e:
        print("[CYCLE LOAD ERROR]", e)
        return None

def save_cycle_program(path: str, program: CycleProgram):
    color_list = ColorConfig()
    try:
        data = {
            "steps": [
                {
                    "name": step.name,
                    "target_voltage": step.target_voltage,
                    "ramp_rate": step.ramp_rate,
                    "duration_s": step.duration_s,
                }
                for step in program.steps
            ],
            # NEW: Save config dictionary
            "config": [
                program.config.values
            ],
            #COLOR LIST save here
            "colorlist": color_list.colors
        }

        with open(path, "w") as f:
            json.dump(data, f, indent=4)

        print(f"[CYCLE SAVE] Saved to {path}")

    except Exception as e:
        print("[CYCLE SAVE ERROR]", e)

# log file controls y
def get_log_file_path(previous_path, filedialog):
    """
    Returns a new log file path using auto-incremented filename logic.
    Uses previous_path to determine next index.
    """
    # --- INLINE auto-increment logic ---
    if not previous_path:
        directory = os.getcwd()
        base = "log"
        ext = ".txt"
        index = 1
    else:
        directory, filename = os.path.split(previous_path)
        base, ext = os.path.splitext(filename)

        m = re.search(r"(.*?)(\d+)$", base)
        if m:
            base = m.group(1)
            index = int(m.group(2)) + 1
        else:
            index = 1

    default_filename = f"{base}{index:03d}{ext}"
    default_path = os.path.join(directory, default_filename)

    # --- File dialog ---
    file_path = filedialog.asksaveasfilename(
        title="Select Log File",
        initialfile=os.path.basename(default_path),
        initialdir=os.path.dirname(default_path),
        defaultextension=".txt",
        filetypes=[("Tab-delimited", "*.txt"), ("All Files", "*.*")]
    )

    return file_path


def open_log_file(path):
    """
    Opens the log file and writes the header row.
    Returns the file handle.
            row = [
            timestamp,
            str(cycle_num),
            state_name,
            f"{v:.4f}",
            f"{i:.4f}",
            f"{p:.4f}",
            f"{vs:.4f}",
        ]


    """
    f = open(path, "w", newline="")
    header = [
        "Timestamp",
        "TimeStamp",
        "Cycle",
        "State",
        "Voltage",
        "Current",
        "Power",
        "Vset"
    ]
    f.write("\t".join(header) + "\n")
    return f


def close_log_file(f):
    """
    Safely closes the log file.
    """
    if f:
        f.close()
