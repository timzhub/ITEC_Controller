import socket
import tkinter as tk
from data_classes import COMMAND_NAMES, SERVER_IP, CLIENT_PORT1,CLIENT_PORT2


class CommandClient(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ITECH Command Client")

        # -----------------------------
        # PORT SELECTION (Radio Buttons)
        # -----------------------------
        port_frame = tk.LabelFrame(self, text="Select Port")
        port_frame.pack(fill="x", padx=10, pady=10)

        self.port_var = tk.IntVar(value=CLIENT_PORT1)  # default Port A

        tk.Radiobutton(port_frame, text=f"Port A {CLIENT_PORT1}",
                       variable=self.port_var,
                       value=CLIENT_PORT1).pack(side="left", padx=10)

        tk.Radiobutton(port_frame, text=f"Port B {CLIENT_PORT2}",
                       variable=self.port_var,
                       value=CLIENT_PORT2).pack(side="left", padx=10)

        # -----------------------------
        # COMMAND BUTTONS + RESPONSE FIELDS
        # -----------------------------
        self.rows = {}  # cmd → entry widget

        for cmd in COMMAND_NAMES:
            self._add_command_row(cmd)

    def _add_command_row(self, cmd):
        """Create a row with a button and a response field."""
        frame = tk.Frame(self)
        frame.pack(fill="x", padx=10, pady=5)

        btn = tk.Button(frame, text=cmd, width=10,
                        command=lambda c=cmd: self.send_cmd(c))
        btn.pack(side="left")

        entry = tk.Entry(frame, width=40)
        entry.pack(side="left", padx=10)

        self.rows[cmd] = entry

    def send_cmd(self, cmd):
        """Send a command to the selected port and display the response."""
        port = self.port_var.get()  # 5001 or 5002

        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(2)
            s.connect((SERVER_IP, port))

            s.sendall((cmd + "\n").encode())
            data = s.recv(1024).decode().strip()
            s.close()

            self.rows[cmd].delete(0, tk.END)
            self.rows[cmd].insert(0, data)

            print(f"{cmd} @ {port} → {data}")

        except Exception as e:
            self.rows[cmd].delete(0, tk.END)
            self.rows[cmd].insert(0, "ERR")
            print("Client error:", e)


if __name__ == "__main__":
    app = CommandClient()
    app.mainloop()