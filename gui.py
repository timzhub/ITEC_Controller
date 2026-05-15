# ITEC_Controller/gui.py
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk
from tkinter import messagebox
from tkinter import filedialog
import math # to detect "nan" values
import time
import threading
import files
from control import ControlManager
from data_classes import StateVars, CycleProgram, CycleStep
from cycler import Cycler

POLL_MS = 1000  # mSecs
INTERMSG_DELAY = 0.2 # secs
THREADED_ENABLED = False

REVISION = "REV(1.2.5)"
#1.1.1 improved poll worker to handle errors
#1.2.0 added JSON load of cycles
#1.2.4 not threaded

class ItecApp(tk.Tk):
    def __init__(self, control: ControlManager):
        super().__init__()
        self.cycle_program = CycleProgram()
        self.step = {}
#        self.geometry("450x550")
        self.control = control
        self.state_vars = StateVars()
        self.cycler = Cycler(self.cycle_program, self.control, self.state_vars)

        self.control.gui = self   # allow control to disable external control
        self.protocol("WM_DELETE_WINDOW", self.on_exit)

        self.active_itec = list(self.control.itec_map.keys())[1]   # default selection

        self.title("Single ITEC Controller: "+REVISION)
        self.resizable(False, False)

        # Global default font stays unchanged
        self.font_size = tk.IntVar(value=14)

        # Dedicated realtime data font (only V/I/P use this)
        self.data_font = tkfont.Font(family="TkDefaultFont", size=14, weight="bold")

        # -------------------------------
        # External Control State
        # -------------------------------
        self.external_enabled = tk.BooleanVar(value=False)
        self.external_watcher = None


        self._build_vars()
        self._build_widgets()
        self.start_time = time.time()
        self._update_clock()

    def on_exit(self):
        try:
            self.control.driver.disconnect()
        except Exception:
            pass

        # Stop external command watcher if you have one
        try:
            self.external_watcher.stop()
        except Exception:
            pass

        # Close the GUI window
        self.destroy()

    # =========================================================
    # External Control Disable Logic (GUI-Owned)
    # =========================================================
    def disable_external_control(self):
        """
        Called when:
          - User interacts with GUI
          - Safety fault occurs
          - External control must be stopped
        """
        if self.external_enabled.get():
            self.external_enabled.set(False)
            if self.external_watcher:
                self.external_watcher.stop()
                self.external_watcher = None    # --- Tk variables ---

    def _build_vars(self):
        # Default selection is placeholder
        self.message_var = tk.StringVar(value = "no error")
        self.itec_var = tk.StringVar(value="Select ITEC…")

        self.volt_var = tk.StringVar(value="0.000000")
        self.curr_var = tk.StringVar(value="0.000000")
        self.pow_var = tk.StringVar(value="0.000000")

        self.outp_var = tk.StringVar(value="OFF")
        self.vset_var = tk.StringVar(value="0.0")

        self.iset_pos_var = tk.StringVar()
        self.iset_neg_var = tk.StringVar()

        # Connection status  and time
        self.status_var = tk.StringVar(value="Status: Idle")
        self.time_var = tk.StringVar(value="--:--:--")
        self.conn_state_var = tk.StringVar(value="Disconnected")
        self.poll_gen = 0
        self.active_workers = 0

        self.time_remaining_var = tk.StringVar(value="--:--:--")
        self.state_name_var =  tk.StringVar(value="Not Running")
        self.cyclenum_var =  tk.StringVar(value="Cycle:0")
        self.cycle_is_running = False
        self.subcycle = -1

        # Create lists to hold the StringVars for each cycle step
        self.step_name_vars = []
        self.step_voltage_vars = []
        self.step_ramp_vars = []
        self.step_duration_vars = []
    # --- Layout ---

    def _build_widgets(self):
        pad = dict(padx=5, pady=3)
        section_row = 0

        # -------NEW SECTION-------------------------------------------------------------------------
        section = tk.Frame(self, bg="#f0f0f0", padx=10, pady=10, borderwidth=2, relief="groove")
        section.grid(row=section_row, column=0, sticky="nsew") # within the window
        row = 0 ; col = 0 # within this section
        # -------------------------------------------------------------------------------------------

        ttk.Label(section, text="ITEC:").grid(row=row, column=col, sticky="e", **pad)
        self.itec_dropdown = ttk.Combobox(
            section,
            textvariable=self.itec_var,
            values=["Select ITEC…"] + list(self.control.itec_map.keys()),
            width=18,
            state="readonly",
        )
        col = col + 1
        self.itec_dropdown.grid(row=row, column=col, columnspan=1, sticky="w", **pad)
        self.itec_dropdown.bind("<<ComboboxSelected>>", self.on_itec_changed)

        # Status indicator
        col = col + 1
        self.status_label = tk.Label(
            section,
            textvariable=self.status_var,
            bg="lightgray",
            fg="black",
            font=("TkDefaultFont", 10, "bold"),
        )
        self.status_label.grid(row=row, column=col, sticky="ew", padx=5, pady=5)

        # Elapsed time
        col += 1
        ttk.Label(section, textvariable=self.time_var, font=("Arial", 14)).grid(row=row, column=col)

        # Connection status and control
        row +=1 ; col = 0
        ttk.Button(section, text="Connect", command=self.on_connect).grid(row=row, column=col, sticky="we", **pad)

        col +=1
        ttk.Button(section, text="Disconnect", command=self.on_disconnect).grid(row=row, column=col, sticky="we", **pad)

        col +=1
        self.connect_label = ttk.Label(
            section,
            textvariable=self.conn_state_var,
            background="White",
            foreground="black",
            width=10,
            relief="groove"
        )
        self.connect_label.grid(row=row, column=col, padx=5, pady=5)

        # Error message wide field
        row += 1 ; col = 0
        ttk.Label(section, text="Message:").grid(row=row, column=col, sticky="e", **pad)
        col += 1
        self.message_label = ttk.Label(section, textvariable=self.message_var, foreground= "green")
        self.message_label.grid( row=row, column=col,columnspan=2, sticky="w", **pad)

        # -------NEW SECTION-------------------------------------------------------------------------
        section_row +=1
        section = tk.Frame(self, bg="#f0f0f0", padx=10, pady=10, borderwidth=2, relief="groove")
        section.grid(row=section_row, column=0, sticky="nsew") # within the window
        row = 0 ; col = 0 # within this section
        # -------------------------------------------------------------------------------------------

        # Live readings (use realtime font)
        ttk.Label(section, text="Voltage (V):", font=self.data_font).grid(row=row, column=col, sticky="e", **pad)
        col += 1
        ttk.Label(section, textvariable=self.volt_var, font=self.data_font).grid(
            row=row, column=col, sticky="w", **pad
        )
        row +=1 ; col = 0
        ttk.Label(section, text="Current (A):", font=self.data_font).grid(row=row, column=col, sticky="e", **pad)
        col += 1
        ttk.Label(section, textvariable=self.curr_var, font=self.data_font).grid(
            row=row, column=col, sticky="w", **pad
        )
        row +=1 ; col = 0
        ttk.Label(section, text="Power (W):", font=self.data_font).grid(row=row, column=col, sticky="e", **pad)
        col += 1
        ttk.Label(section, textvariable=self.pow_var, font=self.data_font).grid(
            row=row, column=col, sticky="w", **pad
        )

        # -------NEW SECTION-------------------------------------------------------------------------
        section_row += 1
        section = tk.Frame(self, bg="#f0f0f0", padx=10, pady=10, borderwidth=2, relief="groove")
        section.grid(row=section_row, column=0, sticky="nsew")  # within the window
        row = 0
        col = 0  # within this section
        # -------------------------------------------------------------------------------------------

        # Font size slider (affects ONLY realtime data)
        ttk.Label(section, text="Font size").grid(row=row, column=col, sticky="e", **pad)
        self.font_slider = ttk.Scale(
            section,
            from_=10,
            to=32,
            orient="horizontal",
            variable=self.font_size,
            command=self.on_font_change,
        )
        col += 1
        self.font_slider.grid(row=row, column=col, columnspan=2, sticky="we", **pad)


        # -------NEW SECTION-------------------------------------------------------------------------
        section_row +=1
        section = tk.Frame(self, bg="#f0f0f0", padx=10, pady=10, borderwidth=2, relief="groove")
        section.grid(row=section_row, column=0, sticky="nsew") # within the window
        row = 0 ; col = 0 # within this section
        # -------------------------------------------------------------------------------------------

    # Output state + toggle
        ttk.Label(section, text="Output:").grid(row=row, column=col, sticky="e", **pad)
        col += 1
        ttk.Label(section, textvariable=self.outp_var).grid(row=row, column=col, sticky="w", **pad)
        col += 1
        ttk.Button(section, text="Toggle Output", command=self.on_toggle_output).grid(
            row=row, column=col, columnspan=2, sticky="we", **pad
        )
        # Set I+
        row +=1 ; col = 0
        ttk.Label(section, text="Set I+ (A):").grid(row=row, column=col, sticky="e", **pad)
        col += 1
        ttk.Entry(section, textvariable=self.iset_pos_var, width=10).grid(
            row=row, column=col, sticky="w", **pad
        )
        col += 1
        ttk.Button(section, text="Apply", command=self.on_apply_current_pos).grid(
            row=row, column=col, sticky="we", **pad
        )

        # Set I-
        row +=1 ; col = 0
        ttk.Label(section, text="Set I- (A):").grid(row=row, column=col, sticky="e", **pad)
        col += 1
        ttk.Entry(section, textvariable=self.iset_neg_var, width=10).grid(
            row=row, column=col, sticky="w", **pad
        )
        col += 1
        ttk.Button(section, text="Apply", command=self.on_apply_current_neg).grid(
            row=row, column=col, sticky="we", **pad
        )

        # Set Voltage
        row +=1 ; col = 0
        ttk.Label(section, text="Set Voltage (V):").grid(row=row, column=col, sticky="e", **pad)
        col += 1
        ttk.Entry(section, textvariable=self.vset_var, width=10).grid(
            row=row, column=col, sticky="w", **pad
        )
        col +=1
        ttk.Button(section, text="Apply", command=self.on_apply_voltage).grid(
            row=row, column=col, sticky="we", **pad
        )

        # Ramp rate entry (V/s)
        row +=1 ; col = 0
        ttk.Label(section, text="Ramp Rate (V/s):").grid(row=row, column=col, sticky="e", **pad)
        self.ramp_rate_var = tk.StringVar(value="0.25")
        col += 1
        self.ramp_rate_entry = ttk.Entry(section, textvariable=self.ramp_rate_var, width=10)
        self.ramp_rate_entry.grid(row=row, column=col, sticky="w", **pad)

        # Ramp enable checkbox
        col += 1
        self.ramp_enabled = tk.BooleanVar(value=False)
        self.ramp_check = ttk.Checkbutton(
            section,
            text="Ramp Enable",
            variable=self.ramp_enabled
        )
        self.ramp_check.grid(row=row, column=col, sticky="w", **pad)

        # -------NEW SECTION--------------------------------------------------------------------
        section_row +=1
        section = tk.Frame(self, bg="#f0f0f0", padx=10, pady=10, borderwidth=2, relief="groove")
        section.grid(row=section_row, column=0, sticky="nsew") # within the window
        row = 0 ; col = 0 # within this section
        # --------------------------------------------------------------------------------------

        # ACTIVE State Name
        row = 0
        col = 0
        self.state_name_label = ttk.Label(
            section, textvariable=self.state_name_var,
            width=10, font=("Arial", 10),
            foreground="white", background="black"
        )
        self.state_name_label.grid(pady=10, row=row, column=col)
        #        self.state_name_label.config(fg="white", bg="blue")

        # Cycle Number
        col += 1
        ttk.Label(section,
                  textvariable=self.cyclenum_var,
                  font=("Arial", 10)
                  ).grid(pady=5, row=row, column=col)

        # Elapsed time
        col += 1
        et_label = ttk.Label(section, textvariable=self.time_remaining_var, font=("Arial", 10))
        et_label.grid(pady=5, row=row, column=col, columnspan=2)

        #--------------- CYCLE CONTROLS ------------------------------------

        # Column headers
        row +=1
        headers = ["Step", "Target_V (V)", "Ramp Rate (V/s)", "Duration (s)"]
        for col, text in enumerate(headers):
            ttk.Label(section, text=text, font=("TkDefaultFont", 10, "bold")).grid(
                row=row, column=col, padx=5, pady=5
            )

        col = 0
        row = 2
        for idx, step in enumerate(self.cycle_program.steps):
            name_var = tk.StringVar(value=step.name)
            volt_var = tk.StringVar(value=str(step.target_voltage))
            ramp_var = tk.StringVar(value=str(step.ramp_rate))
            dur_var = tk.StringVar(value=str(step.duration_s))
            self.step_name_vars.append(name_var)
            self.step_voltage_vars.append(volt_var)
            self.step_ramp_vars.append(ramp_var)
            self.step_duration_vars.append(dur_var)
            color = self.cycle_program.colors[idx]
            tk.Entry(section, width=10, font=("TkDefaultFont", 10, "bold"),
                     textvariable=name_var,background=color,foreground="white").grid(row = row , column=col)
            tk.Entry(section, width=10, font=("TkDefaultFont", 10, "bold"),
                     textvariable=volt_var).grid(row = row , column=col+1)
            tk.Entry(section, width=10, font=("TkDefaultFont", 10, "bold"),
                     textvariable=ramp_var).grid(row = row , column=col+2)
            tk.Entry(section, width=10, font=("TkDefaultFont", 10, "bold"),
                     textvariable=dur_var).grid(row = row , column=col+3)
            row +=1

        # Cycler controls
        style = ttk.Style()
        style.configure("RunButton.TButton", font=("Arial", 10, "bold"),foreground="green")
        row +=1 ; col = 0
        ttk.Button(section, text="RUN",
            command=self.on_run_cycle,
            style="RunButton.TButton"
        ).grid(row=row, column=col, sticky="we", **pad)

        style.configure("StopButton.TButton", font=("Arial", 10, "bold"),foreground="red")
        col +=1
        ttk.Button(section, text="STOP",
            command=self.on_stop_cycle,
            style="StopButton.TButton"
        ).grid(row=row, column=col, sticky="we", **pad)

        col +=1
        ttk.Button(section, text="SAVE...",
            command=self.on_save_cycle
        ).grid(row=row, column=col, sticky="we", **pad)

        col +=1
        ttk.Button(section, text="LOAD...",
            command=self.on_load_cycle
        ).grid(row=row, column=col, sticky="we", **pad)


        row +=1 ; col = 0
        ttk.Checkbutton(
            section,
            text="Enable External Control",
            variable=self.external_enabled,
            command=self.on_toggle_external_control,
        ).grid(row=row, column=col, columnspan=3, sticky="w", padx=5, pady=5)
        col +=2
        ttk.Checkbutton(
            section,
            text="Enable Cycles in work",
            variable=self.external_enabled,
            command=self.on_toggle_external_control,
        ).grid(row=row, column=col, columnspan=3, sticky="w", padx=5, pady=5)


    # --- Polling loop ---
#    def enable_external_control(self):
#        self.external_enabled.set(True)
#        self.control.driver.go_remote()

    def _restart_polling(self):
        msg = "Polling in progress" # never get here
        self.message_var.set(msg)
        print(msg)
        if THREADED_ENABLED:
            self.poll_gen += 1 # kills previous threads
            self.active_workers = 0
        self._poll()

    def update_settings(self):
        """
        #  reference
        settings = {
            "Vset": Vs,
            "Iset": Is,
            "Power_en": Pon,
        }
        """
        label = self.active_itec
        if not label:
            msg = "No ITEC selected"
            self.message_var.set(msg)
            print(msg)
            return
        driver = self.control.drivers[label]

        settings = self.control.read_settings()
        Vs = settings["Vset"]
        Is = settings["Iset"]
        Outp = settings["Power_en"]
        # --- Update the Vset setting variable
        self.vset_var.set(Vs)

        # --- get the polarity of Iset and update
        PosIs = Is
        NegIs = Is
        if Is < 0:
            PosIs = -Is
        else:
            NegIs = - Is
        self.iset_pos_var.set(PosIs)
        self.iset_neg_var.set(NegIs)

        # --- SYNC UP THE OUTPUT ENABLE
        if Outp == 1:
            driver.output_enable = True
        else:
            driver.output_enable = False
        if driver.output_enable:
            self.outp_var.set("ON")
        else:
            self.outp_var.set("OFF")

    # --- not used? ----
    def update_remote_indicator(self, is_remote):
        if is_remote:
            self.remote_label.config(text="REMOTE", background="red")
        else:
            self.remote_label.config(text="LOCAL", background="green")

    def _update_gui_from_poll(self, v, i, p, vs):
        """
        Runs on the Tkinter thread.
        Updates GUI variables and clock.
        """

        self.volt_var.set(f"{v:.4f}")
        self.curr_var.set(f"{i:.4f}")
        self.pow_var.set(f"{p:.4f}")
        if self.cycle_is_running:
            self.vset_var.set(f"{vs:.4f}")
            if any(math.isnan(x) for x in (v, i, p)):
                self.message_var.set("DEBUG: Nans active, on_connect invoked")
                self.message_label.config(foreground="red")
                print("DEBUG: Nans active,Calling MY ON_CONNECT")
                self.on_connect()


    def _poll_worker(self, gen):
        """
        Runs in a background thread.
        Bulletproof version:
          - never returns early
          - always decrements active_workers
          - stale workers never update GUI
          - read errors become NaNs + ERROR status
        """
        self.active_workers += 1

        try:
            driver = self.control.drivers[self.active_itec]

            # Default to NaNs so any failure is safe
            v = i = p = vs = float('nan')

            # ---------- STALE CHECK BEFORE WORK ----------
            if THREADED_ENABLED:
                if gen != self.poll_gen:
                    raise Exception("stale")

            try:
                # ---- VOLTAGE ----
                v = driver.read_voltage()
                if THREADED_ENABLED:
                    if gen != self.poll_gen:
                        raise Exception("stale")

                time.sleep(INTERMSG_DELAY)

                # ---- CURRENT ----
                i = driver.read_current()
                if THREADED_ENABLED:
                    if gen != self.poll_gen:
                        raise Exception("stale")

                time.sleep(INTERMSG_DELAY)

                # ---- POWER (local calc) ----
                p = v * i

                # ---- VSET (cached, no LAN) ----
                vs = self.control.get_last_Vset()

            except Exception as e:
                # If this is a stale worker, re-raise so finally runs and we don't touch GUI
                if "stale" in str(e):
                    raise

                # Soft fail for read/comms errors: keep worker + poll loop alive
                self.after(0, lambda: (
                    self.message_label.config(foreground="red"),
                    self.message_var.set("Polling ERROR"),
                    self.status_var.set("ERROR")
                ))
                # v, i, p, vs remain NaN
            if THREADED_ENABLED:
                # ---------- FINAL STALE CHECK BEFORE GUI UPDATE ----------
                if gen != self.poll_gen:
                    raise Exception("stale")
                # ---------- GUI UPDATE ON MAIN THREAD ----------
            self.after(0, lambda: self._update_gui_from_poll(v, i, p, vs))
#            else:
#               self._update_gui_from_poll(v, i, p, vs)

        except Exception as e:
            # Last-resort logging so a crash never silently kills the worker
            print(f"_poll_worker crashed: gen={gen}", e)

        finally:
            # ALWAYS runs: guarantees backlog recovery
            if THREADED_ENABLED:
                self.active_workers -= 1
                if self.active_workers > 1:
                    msg = f"[WORKER BACKLOG] end gen={gen}, active={self.active_workers}"
                    self.after(0, lambda: (
                        self.message_label.config(foreground="yellow"),
                        self.message_var.set(msg),
                        print(msg)
                    ))

    def _poll(self):
        if not THREADED_ENABLED:
            driver = self.control.drivers[self.active_itec]

            # Safe defaults
            v = i = p = vs = float('nan')

            try:
                v = driver.read_voltage()
                i = driver.read_current()
                p = v * i
                vs = self.control.get_last_Vset()
            except Exception as e:
                print("Poll error:", e)

            self._update_gui_from_poll(v, i, p, vs)
        else: # IS THREADED_ENABLE
            gen = self.poll_gen
            # ---------------------------------------------------------
            # BACKLOG DETECTION + CLEARING
            # ---------------------------------------------------------
            if self.active_workers > 1:
                # Show backlog warning
                msg = f"Backlog pause: gen={gen}, active={self.active_workers}"
                self.message_label.config(foreground="blue")
                self.message_var.set(msg)
                print(msg)
            else:
                # Backlog cleared — reset GUI state
                self.message_label.config(foreground="black")
                self.message_var.set("")

                # Always spawn a new worker when backlog is clear
                threading.Thread(
                    target=self._poll_worker,
                    args=(gen,),
                    daemon=True
                ).start()
        # ---------------------------------------------------------
        # MAIN THREAD TASKS (GUI-SAFE)
        # ---------------------------------------------------------
        self._update_clock()
        self._update_cycle_status()
        self.control.ramp_tick()
        self.cycler.cycle_handler()
        # ---------------------------------------------------------
        # SCHEDULE NEXT POLL
        # ---------------------------------------------------------
        self.after(POLL_MS, self._poll)


    def _update_clock(self):
#        self.time_var.set(time.strftime("%H:%M:%S"))
        self.elapsed_secs = time.time() - self.start_time
        self.time_var.set(time.strftime("%H:%M:%S", time.gmtime(self.elapsed_secs)))

    def _update_cycle_status(self):
        if self.cycle_is_running:
            trem = self.cycler.get_time_remaining()
            self.time_remaining_var.set(time.strftime("TRem: %H:%M:%S", time.gmtime(trem)))
            this_subcycle = self.cycler.get_subcycle_number()
            if self.subcycle != this_subcycle:
                self.subcycle = this_subcycle
                cycle_num = self.cycler.get_cycles()
                self.cyclenum_var.set(f"Cycles:{cycle_num}.{this_subcycle}")
                cycle_name = self.cycler.get_subcycle_name()
                self.state_name_var.set(cycle_name)
                color = self.cycle_program.colors[this_subcycle]
                self.state_name_label.config(background =color)
                Vtarg = self.cycle_program.steps[this_subcycle].target_voltage
                self.message_var.set(f"ACTIVE: {self.cyclenum_var.get()}, Target: {Vtarg} V")
        else: # cycle isnt running
            self.message_var.set("Cycle Stopped")

    def stop_ramp(self):
        self.control.ramp_active = False

    # -------- Event handlers -------
    def on_connect(self):
        label = self.active_itec
        if not label:
            msg = "No ITEC selected"
            self.message_var.set(msg)
            self.message_label.config(foreground="green")
            print(msg)
            return

        try:
            ok = self.control.connect_to_itec(label)
            if not ok:
                raise RuntimeError("Connect failed")

            self.conn_state_var.set("Connected")
            self.connect_label.configure(foreground="green")

            self.update_settings()
            self._restart_polling()

        except Exception as e:
            msg = "CONNECT ERROR"
            self.message_var.set(msg)
            print(msg, e)
            self.conn_state_var.set("Error")
            self.connect_label.configure(foreground="red")

    def on_disconnect(self):
        # Cancel all pending poll workers
        self.poll_gen += 1
        self.active_workers = 0

        label = self.active_itec
        if not label:
            print("NOTHING TO DISCONNECT ERROR")
            return
        driver = self.control.drivers[label]
        try:
            driver.go_local()
        except:
            pass
        try:
            driver.disconnect()
        except:
            pass
        msg = "Polling stopped"
        self.message_var.set(msg)
        self.message_label.config(foreground="green")
        print(msg)

        self.conn_state_var.set("Disconnected")
        self.connect_label.configure(foreground="red")

    def on_itec_changed(self, event=None):
        new_label = self.itec_var.get()  # <-- get from dropdown, not self.active_itec
        self.poll_gen += 1

        # Ignore placeholder
        if new_label == "Select ITEC…":
            self.active_itec = None
            return

        # Disconnect previous ITEC only if it was real
        if getattr(self, "active_itec", None) is not None:
            old_label = self.active_itec
            old_driver = self.control.drivers.get(old_label)
            if old_driver and old_driver.connected:
                try:
                    old_driver.disconnect()
                    self.conn_state_var.set("Disconnected")
                    self.connect_label.configure(foreground="red")
                except Exception as e:
                    msg = "DISCONNECT ERROR"
                    self.message_var.set(msg)
                    self.message_label.config(foreground="red")
                    print(msg, e)

        # Update active ITEC
        self.active_itec = new_label

        # Update control manager
        self.control.set_active_itec(new_label)

        # Do NOT auto-connect (your choice)
        # Do NOT restart polling yet

    def on_toggle_output(self):
        # Any manual GUI action must disable external control immediately
#        self.disable_external_control()
        label = self.active_itec
        if not label:
            msg = "No ITEC selected"
            self.message_var.set(msg)
            self.message_label.config(foreground="green")
            print(msg)
            return
        self.control.toggle_output()
        driver = self.control.drivers[label]
        if driver.output_enable:
            self.outp_var.set("ON")
        else:
            self.outp_var.set("OFF")

    def on_apply_voltage(self):
#        self.disable_external_control()  # safety
        try:
            v = float(self.vset_var.get())
        except ValueError:
            print("Voltage Error:")
            return
        # Update ramp rate
        try:
            self.control.ramp_rate = float(self.ramp_rate_var.get())
        except ValueError:
            self.control.ramp_rate = 1.0
        # Start ramp if enabled
        if self.ramp_enabled.get():
            self.control.start_ramp(v,self.control.ramp_rate)
        else:
            self.control.set_voltage(v)

    def on_apply_current_pos(self):
        # Any manual GUI action must disable external control immediately
 #       self.disable_external_control()
        try:
            i = float(self.iset_pos_var.get())
        except ValueError:
            return
        self.control.set_current(i)

    def on_apply_current_neg(self):
        # Any manual GUI action must disable external control immediately
  #      self.disable_external_control()
        try:
            i = float(self.iset_neg_var.get())
        except ValueError:
            return
        # Negative current limit is set by sending a negative value
        self.control.set_current(i)

    def on_toggle_external_control(self):
        """
        Called when the user toggles the 'Enable External Control' checkbox.
        Starts or stops the external command watcher.
        """
        if self.external_enabled.get():
            # Turn ON external control
            from external_commands import ExternalCommandWatcher
            self.external_watcher = ExternalCommandWatcher(self.control)
        else:
            # Turn OFF external control
            if self.external_watcher:
                self.external_watcher.stop()
                self.external_watcher = None
    def on_font_change(self, *_):
        size = int(self.font_size.get())
        self.data_font.configure(size=size)

    def on_run_cycle(self):
        print("on_run_cycle")
        self.cycle_is_running = True
        self.subcycle = -1
        self.fetch_cycle_data()
        print("BEFORE RUN:", [(s.name, s.target_voltage) for s in self.cycle_program.steps])
        self.cycler.cycle_start()
        self.state_name_label.config(foreground="white", background="blue")

    def on_stop_cycle(self):
        print("on_stop_cycle")
        self.subcycle = -1
        self.cycle_is_running = False
        self.state_name_var.set("Stopped")
        self.state_name_label.config(foreground="red", background="white")
        self.cycler.cycle_halt()

    # ------------- load and save cycle program functions ------------------------------

    def fetch_cycle_data(self):
        for idx, step in enumerate(self.cycle_program.steps):
            step = self.cycle_program.steps[idx]
            volt_var = self.step_voltage_vars[idx].get()
            step.target_voltage = float(volt_var)
            ramp_var = self.step_ramp_vars[idx].get()
            step.ramp_rate = float(ramp_var)
            duration_var = self.step_duration_vars[idx].get()
            step.duration_s = float(duration_var)
        #print("FETCHED",self.cycle_program.steps)

    def apply_cycle_gui_to_program(self):
        for idx, step in enumerate(self.cycle_program.steps):
            #print("loading ",step.name,step.target_voltage)
            step.name = self.step_name_vars[idx].get()
            step.target_voltage = float(self.step_voltage_vars[idx].get())
            step.ramp_rate = float(self.step_ramp_vars[idx].get())
            step.duration_s = float(self.step_duration_vars[idx].get())

    def update_cycle_gui_fields(self):
        for idx, step in enumerate(self.cycle_program.steps):
            self.step_name_vars[idx].set(step.name)
            self.step_voltage_vars[idx].set(step.target_voltage)
            self.step_ramp_vars[idx].set(step.ramp_rate)
            self.step_duration_vars[idx].set(step.duration_s)

    def on_load_cycle(self):
        path = filedialog.askopenfilename(
            title="Load Cycle Program",
            filetypes=[("JSON Files", "*.json")]
        )
        if not path:
            return
        program = files.load_cycle_program(path)
        if program is None:
            self.message_var.set("Failed to load cycle file")
            self.message_label.config(foreground="red")
            return
        # Replace the existing program
        self.cycle_program = program
        self.cycler.cycle = self.cycle_program  # ← THIS LINE IS REQUIRED
        self.cycler.cycle_program = program
        self.cycler.state = StateVars()

        # Push values into GUI fields
        self.update_cycle_gui_fields()
        self.update_idletasks() # force updatE
        self.message_var.set("Cycle loaded")
        self.message_label.config(foreground="green")
        #print("AFTER LOAD:", [(s.name, s.target_voltage) for s in self.cycle_program.steps])

    def on_save_cycle(self):
        path = filedialog.asksaveasfilename(
            title="Save Cycle Program",
            defaultextension=".json",
            filetypes=[("JSON Files", "*.json")]
        )
        if not path:
            return
        # Pull GUI values into the program object
        self.fetch_cycle_data()
        self.cycler.cycle = self.cycle_program  # ← keep Cycler in sync
        files.save_cycle_program(path, self.cycle_program)
        self.message_var.set("Cycle saved")
        self.message_label.config(foreground="green")

