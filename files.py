# ITEC_Controller/files.py
import os
import json
from data_classes import ConfigData, ConfigLimits

CONFIG_DIR = "configs"


def _sanitize_label(label: str) -> str:
    """
    Convert an ITEC label into a safe filename.
    Example:
        "ITEC #1 (201)" -> "ITEC_1_201"
    """
    safe = label.replace(" ", "_")
    safe = safe.replace("#", "")
    safe = safe.replace("(", "")
    safe = safe.replace(")", "")
    safe = safe.replace("/", "_")
    return safe


def _config_path(label: str) -> str:
    """
    Return the full path to the JSON file for this ITEC.
    """
    if not os.path.exists(CONFIG_DIR):
        os.makedirs(CONFIG_DIR)

    safe = _sanitize_label(label) #cleans up file name
    return os.path.join(CONFIG_DIR, f"{safe}.json")


def load_config(label: str) -> ConfigData:
    """
    Load the JSON config for the given ITEC label.
    If the file does not exist, return a default config.
    """

    path = _config_path(label)

    # If file does not exist → return default dataclass
    if not os.path.exists(path):
        return ConfigData()

    try:
        with open(path, "r") as f:
            data = json.load(f)

        cfg = ConfigData()

        # Load limits
        limits = data.get("limits", {})
        cfg.limits = ConfigLimits(
            v_min=limits.get("v_min"),
            v_max=limits.get("v_max"),
            i_min=limits.get("i_min"),
            i_max=limits.get("i_max"),
        )
        return cfg

    except Exception:
        # Corrupt file → return defaults
        return ConfigData()


def save_config(label: str, cfg: ConfigData) -> None:
    path = _config_path(label)

    data = {
        "limits": {
            "v_min": cfg.limits.v_min,
            "v_max": cfg.limits.v_max,
            "i_min": cfg.limits.i_min,
            "i_max": cfg.limits.i_max,
        }
    }

    with open(path, "w") as f:
        json.dump(data, f, indent=4)