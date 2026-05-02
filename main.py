# ITEC_Controller/main.py
from gui import ItecApp
from control import ControlManager


def main():
    # Map ITEC IDs to addresses (adjust to your real setup)
    itec_map = {
        "ITEC #1 (201)": "172.16.202.201",
        "ITEC #2 (202)": "172.16.202.202",
        "ITEC #3 (203)": "172.16.202.203",
        "ITEC #4 (204)": "172.16.202.204",
    }
    control = ControlManager(itec_map)
    app = ItecApp(control)
    app.mainloop()


if __name__ == "__main__":
    main()