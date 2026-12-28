# ITEC_Controller/itec_simulator.py
"""
Local TCP simulator of an ITEC supply.

Answers only the SCPI commands this application sends (see Itec.py and
ControlManager.get_remote_state), so the real ItecDriver can be exercised
without hardware. If a new command is added to the driver, add it here too.
"""
import random
import socket
import socketserver
import threading

SIM_HOST = "127.0.0.1"   # local only, never visible on the network
SIM_PORT = 5025          # same port as the real instrument

# Settings the simulated supply powers up with
SIM_START_V = 12.0
SIM_START_I = 1.0


class _ClientHandler(socketserver.StreamRequestHandler):
    """One connected client: read a line, execute it, reply if it is a query."""

    def handle(self):
        sim = self.server.simulator
        sim.add_client(self.connection)
        try:
            for raw in self.rfile:
                reply = sim.execute(raw.decode(errors="replace").strip())
                if reply is not None:
                    self.wfile.write((reply + "\n").encode())
        except OSError:
            pass  # client dropped, or the simulator was turned off
        finally:
            sim.remove_client(self.connection)


class _Server(socketserver.ThreadingTCPServer):
    daemon_threads = True


class ItecSimulator:
    def __init__(self, host: str = SIM_HOST, port: int = SIM_PORT):
        self.host = host
        self.port = port
        self._server: _Server | None = None
        self._clients: set[socket.socket] = set()
        self._lock = threading.Lock()
        self._power_up()

    def _power_up(self):
        self.vset = SIM_START_V
        self.iset = SIM_START_I
        self.output_on = False
        self.remote = False

    # ---------- Start / stop ----------

    @property
    def running(self) -> bool:
        return self._server is not None

    def start(self):
        """Start listening. Raises OSError if the port is already in use."""
        if self.running:
            return
        self._power_up()
        server = _Server((self.host, self.port), _ClientHandler)
        server.simulator = self
        self.port = server.server_address[1]
        self._server = server
        threading.Thread(
            target=server.serve_forever, args=(0.1,), daemon=True
        ).start()
        print(f"[SIMULATOR] Listening on {self.host}:{self.port}")

    def stop(self):
        """Stop listening and drop any connected client."""
        if not self.running:
            return
        self._server.shutdown()
        self._server.server_close()
        self._server = None
        with self._lock:
            clients = list(self._clients)
        for conn in clients:
            try:
                conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        print("[SIMULATOR] Stopped")

    def add_client(self, conn):
        with self._lock:
            self._clients.add(conn)

    def remove_client(self, conn):
        with self._lock:
            self._clients.discard(conn)

    # ---------- Simulated output ----------
    # Output tracks the setpoints when enabled, with a little noise

    def _measure_voltage(self) -> float:
        return self.vset + random.uniform(-0.02, 0.02) if self.output_on else 0.0

    def _measure_current(self) -> float:
        return self.iset + random.uniform(-0.01, 0.01) if self.output_on else 0.0

    # ---------- SCPI commands ----------

    def execute(self, line: str) -> str | None:
        """Run one command. Returns the reply, or None if it has no reply."""
        cmd, _, arg = line.upper().partition(" ")
        arg = arg.strip()

        with self._lock:
            # Queries
            if cmd == "MEAS:VOLT?":
                return f"{self._measure_voltage():.4f}"
            if cmd == "MEAS:CURR?":
                return f"{self._measure_current():.4f}"
            if cmd == "MEAS:POW?":
                return f"{self._measure_voltage() * self._measure_current():.4f}"
            if cmd == "VOLT?":
                return f"{self.vset:.4f}"
            if cmd == "CURR?":
                return f"{self.iset:.4f}"
            if cmd == "OUTP?":
                return "1" if self.output_on else "0"
            if cmd == "SYST:REM?":
                return "1" if self.remote else "0"
            if cmd == "*OPC?":
                return "1"

            # Settings (no reply)
            if cmd in ("VOLT", "CURR"):
                try:
                    value = float(arg)
                except ValueError:
                    print(f"[SIMULATOR] Bad value: {line!r}")
                    return None
                if cmd == "VOLT":
                    self.vset = value
                else:
                    self.iset = value
            elif cmd == "OUTP" and arg in ("ON", "OFF"):
                self.output_on = arg == "ON"
            elif cmd == "SYST:REM":
                self.remote = True
            elif cmd == "SYST:LOC":
                self.remote = False
            elif cmd == "*CLS":
                pass
            else:
                print(f"[SIMULATOR] Unknown command: {line!r}")
            return None
