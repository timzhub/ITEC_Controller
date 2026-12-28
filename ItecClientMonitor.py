import socket
import threading
import tkinter as tk
import tkinter.font as tkfont

from data_classes import COMMANDS
# ============================================================
#  Simple line‑based socket client
# ============================================================
class MonitorClient:
    def __init__(self, host, port, timeout=1.0):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.sock = None
        self.lock = threading.Lock()

    def connect(self) -> bool:
        self.close()
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(self.timeout)
            s.connect((self.host, self.port))
            self.sock = s
            return True
        except Exception as e:
            print(f"[CLIENT {self.port}] Connect error:", e)
            self.sock = None
            return False

    def close(self):
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
        self.sock = None

    def is_connected(self) -> bool:
        return self.sock is not None

    def send(self, msg: str):
        if not self.sock:
            return
        try:
            with self.lock:
                self.sock.sendall(msg.encode())
        except Exception as e:
            print(f"[CLIENT {self.port}] Send error:", e)
            self.close()

    def recvline(self) -> str:
        if not self.sock:
            return ""
        try:
            data = b""
            while True:
                ch = self.sock.recv(1)
                if not ch:
                    # server closed
                    self.close()
                    return ""
                if ch == b"\n":
                    break
                data += ch
            return data.decode().strip()
        except Exception:
            self.close()
            return ""


# ============================================================
#  Tkinter Monitor GUI
# ============================================================
class DualMonitor(tk.Tk):
    def __init__(self):
        super().__init__()

        self.title("Dual ITEC Monitor")
        self.geometry("650x520")
        self.resizable(False, False)

        # desired connection state (for auto‑reconnect)
        self.want_connected = False

        # adjustable poll rate
        self.poll_rate_ms = tk.IntVar(value=1500)

        # socket clients
        self.clientA = MonitorClient("127.0.0.1", 5001)
        self.clientB = MonitorClient("127.0.0.1", 5002)

        # side data vars
        self.sideA = self._make_side_vars()
        self.sideB = self._make_side_vars()
        self.efficiency = tk.StringVar(value="—")

        # connection LED vars
        self.ledA_color = tk.StringVar(value="red")
        self.ledB_color = tk.StringVar(value="red")

        # build GUI
        self._build_gui()

        # start poll loop
        self.after(200, self.poll_loop)

    # ---------------------------------------------------------
    # side vars container
    # ---------------------------------------------------------
    def _make_side_vars(self):
        class Vars:
            voltage = tk.DoubleVar(value=0.0)
            current = tk.DoubleVar(value=0.0)
            power = tk.DoubleVar(value=0.0)
            vset = tk.DoubleVar(value=0.0)
            cycle = tk.StringVar(value="0.0")
        return Vars()

    # ---------------------------------------------------------
    # GUI layout
    # ---------------------------------------------------------
    def _build_gui(self):
        # top bar
        top = tk.Frame(self)
        top.pack(pady=10)
        self.data_font = tkfont.Font(family="TkDefaultFont", size=14, weight="bold")

        # connect/disconnect both
        self.connect_btn = tk.Button(
            top,
            text="Connect Both",
            bg="gray",
            fg="white",
            width=14,
            command=self.toggle_connect_both
        )
        self.connect_btn.pack(side="left", padx=5)

        tk.Button(top, text="START", bg="green", fg="white",
                  width=10, command=self.cmd_start).pack(side="left", padx=5)

        tk.Button(top, text="STOP", bg="blue", fg="white",
                  width=10, command=self.cmd_stop).pack(side="left", padx=5)

        tk.Button(top, text="POWER TOGGLE", bg="red", fg="white",
                  width=12, command=self.cmd_toggle).pack(side="left", padx=5)

        # poll rate
        rate = tk.Frame(self)
        rate.pack(pady=5)

        tk.Label(rate, text="Poll Rate (ms):").pack(side="left")
        tk.Spinbox(rate, from_=1000, to=30000, increment=500,
                   textvariable=self.poll_rate_ms, width=6).pack(side="left")

        # middle panels
        mid = tk.Frame(self)
        mid.pack(pady=10)

        self._build_side_panel(mid, "SIDE A", self.sideA, self.ledA_color).pack(
            side="left", padx=10
        )
        self._build_side_panel(mid, "SIDE B", self.sideB, self.ledB_color).pack(
            side="left", padx=10
        )

        # efficiency
        eff = tk.Frame(self)
        eff.pack(pady=10)

        tk.Label(eff, text="Efficiency: ", font=("Arial", 20)).pack(side="left")
        tk.Label(eff, textvariable=self.efficiency,
                 font=("Arial", 20, "bold")).pack(side="left")

    # ---------------------------------------------------------
    # side panel with LED
    # ---------------------------------------------------------
    def _build_side_panel(self, parent, title, vars, led_color_var):
        frame = tk.LabelFrame(parent, text=title, padx=10, pady=10)

        # connection LED
        led_frame = tk.Frame(frame)
        led_frame.pack(anchor="w", pady=(0, 5))
        tk.Label(led_frame, text="Status:", font=self.data_font, width=12, anchor="w").pack(side="left")
        led_label = tk.Label(led_frame, text="●", font=("Arial", 22))
        led_label.pack(side="left")

        def update_led(*_):
            led_label.config(fg=led_color_var.get())

        led_color_var.trace_add("write", lambda *_: update_led())
        update_led()

        def row(label, var):
            r = tk.Frame(frame)
            r.pack(anchor="w")
            tk.Label(r, text=label, font=self.data_font, width=12, anchor="w").pack(side="left")
            tk.Label(r, textvariable=var, font=self.data_font, width=12, anchor="w").pack(side="left")

        row("Cycle:", vars.cycle)
        row("Voltage:", vars.voltage)
        row("Current:", vars.current)
        row("Power:", vars.power)
        row("Vset:", vars.vset)

        return frame


    def get_name_by_description(self, desc: str) -> str | None:
        for cmd in COMMANDS:
            if cmd.description == desc:
                return cmd.name
        return None


    # ---------------------------------------------------------
    # connect / disconnect both (and set desired state)
    # ---------------------------------------------------------
    def toggle_connect_both(self):
        if not self.want_connected:
            # user wants connected
            self.want_connected = True
            self.connect_btn.config(text="Disconnect Both", bg="green")

            # try immediate connect; auto‑reconnect will handle failures later
            if not self.clientA.is_connected():
                self.clientA.connect()
            if not self.clientB.is_connected():
                self.clientB.connect()
        else:
            # user wants disconnected
            self.want_connected = False
            self.connect_btn.config(text="Connect Both", bg="gray")
            self.clientA.close()
            self.clientB.close()

    # ---------------------------------------------------------
    # poll loop with auto‑reconnect and LEDs
    # ---------------------------------------------------------
    def poll_loop(self):
        # auto‑reconnect if user wants connected
        if self.want_connected and not self.clientA.is_connected():
            self.clientA.connect()
        if self.want_connected and not self.clientB.is_connected():
            self.clientB.connect()

        # update LEDs
        self.ledA_color.set("green" if self.clientA.is_connected() else "red")
        self.ledB_color.set("green" if self.clientB.is_connected() else "red")

        # poll sides
        if self.clientA.is_connected():
            self.poll_side(self.clientA, self.sideA)
        if self.clientB.is_connected():
            self.poll_side(self.clientB, self.sideB)

        self.update_efficiency()
        self.after(self.poll_rate_ms.get(), self.poll_loop)

    # ---------------------------------------------------------
    # poll one side using ?ALL
    # ---------------------------------------------------------
    def poll_side(self, client, vars):
        try:
            cmd = str(self.get_name_by_description("Read All"))
            client.send(cmd)
            line = client.recvline()
            if not line:
                return
            parts = line.split(",")
            if len(parts) != 5:
                return
            v, i, p, vs, cycle = parts

            vars.voltage.set(float(v))
            vars.current.set(float(i))
            vars.power.set(float(p))
            vars.vset.set(float(vs))
            vars.cycle.set(cycle)
        except Exception as e:
            print("Poll error:", e)

    # ---------------------------------------------------------
    # efficiency
    # ---------------------------------------------------------
    def update_efficiency(self):
        try:
            pa = abs(self.sideA.power.get())
            pb = abs(self.sideB.power.get())
            #assume current flow direction
            if pa < 10.0 or pb < 10.0:
                print("debug eff ",pa,pb)
                raise
            if pa > pb:
                eff = (pb / pa) * 100
            else:
                eff = (pa / pb) * 100
            self.efficiency.set(eff)
        except Exception:
            self.efficiency.set("---")
    # ---------------------------------------------------------
    # control commands (only if connected)
    # ---------------------------------------------------------
    def cmd_start(self):
        cmd = str(self.get_name_by_description("Begin cycle"))
        # check for None here
        if self.clientA.is_connected():
            self.clientA.send(cmd)
        if self.clientB.is_connected():
            self.clientB.send(cmd)

    def cmd_stop(self):
        cmd = str(self.get_name_by_description("Stop cycle"))
        if self.clientA.is_connected():
            self.clientA.send(cmd)
        if self.clientB.is_connected():
            self.clientB.send(cmd)

    def cmd_toggle(self):
        cmd = str(self.get_name_by_description("Toggle output"))
        if self.clientA.is_connected():
            self.clientA.send(cmd)
        if self.clientB.is_connected():
            self.clientB.send(cmd)


# ============================================================
#  run
# ============================================================
if __name__ == "__main__":
    DualMonitor().mainloop()