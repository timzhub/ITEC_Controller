import socket
import tkinter as tk

SERVER_IP = "127.0.0.1"     # or the IP of the machine running your server
SERVER_PORT = 5002          # whichever port you started

class SimpleStatusClient(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("STATUS Test Client")

        btn = tk.Button(self, text="Get STATUS", font=("Arial", 16),
                        command=self.get_status)
        btn.pack(padx=20, pady=20)

    def get_status(self):
        try:
            # Create socket
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(2)

            # Connect to server
            s.connect((SERVER_IP, SERVER_PORT))

            # Send STATUS command
            s.sendall(b"READALL\n")

            # Receive response
            data = s.recv(1024).decode().strip()

            print("STATUS RESPONSE:", data)

            s.close()

        except Exception as e:
            print("Client error:", e)


if __name__ == "__main__":
    app = SimpleStatusClient()
    app.mainloop()