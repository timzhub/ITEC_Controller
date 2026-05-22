import socket
import tkinter as tk

SERVER_IP = "127.0.0.1"     # or the IP of the machine running your server
SERVER_PORT2 = 5002          # whichever port you started
SERVER_PORT1 = 5001          # whichever port you started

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
            s1 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s2 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

            s1.settimeout(2)
            s2.settimeout(2)

            s1.connect((SERVER_IP, SERVER_PORT1))
            s2.connect((SERVER_IP, SERVER_PORT2))

            # Send STATUS command
            s1.sendall(b"READALL\n")
            # Receive response
            data = s1.recv(1024).decode().strip()
            print("STATUS RESPONSE1:", data)

            s2.sendall(b"READALL\n")
            data = s2.recv(1024).decode().strip()
            print("STATUS RESPONSE2:", data)

            s1.close()
            s2.close()

        except Exception as e:
            print("Client error:", e)


if __name__ == "__main__":
    app = SimpleStatusClient()
    app.mainloop()