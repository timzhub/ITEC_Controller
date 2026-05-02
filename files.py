# ITEC_Controller/files.py
import os
import json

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

    safe = _sanitize_label(label)
    return os.path.join(CONFIG_DIR, f"{safe}.json")


def load_config(label: str) -> dict:
    """
    Load the JSON config for the given ITEC label.
    If the file does not exist, return a default config.
    """
    path = _config_path(label)

    if not os.path.exists(path):
        # Default config for a new ITEC
        return {
            "limits": {
                "v_min": None,
                "v_max": None,
                "i_min": None,
                "i_max": None,
            },
            "safety_enabled": False
        }

    try:
        with open(path, "r") as f:
            return json.load(f)
    except Exception:
        # Corrupt file fallback
        return {
            "limits": {
                "v_min": None,
                "v_max": None,
                "i_min": None,
                "i_max": None,
            },
            "safety_enabled": False
        }


def save_config(label: str, config: dict) -> None:
    """
    Save the JSON config for the given ITEC label.
    """
    path = _config_path(label)

    with open(path, "w") as f:
        json.dump(config, f, indent=4)