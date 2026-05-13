# ITEC_Controller/gui.py
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk
from tkinter import messagebox
import math # to detect "nan" values
import time
import threading
import traceback
import winsound

import cycler
from data_classes import StateVars
from control import ControlManager
from data_classes import StateVars, CycleProgram
from cycler import Cycler

POLL_MS = 1000  # mSecs
INTERMSG_DELAY = 0.2 # secs

REVISION = "REV(1.0.0)"

class ItecApp(tk.Tk):
    def __init__(self, control: ControlManager):
        super().__init__()
        self.cycle_program = CycleProgram()
        self.step = {}
#        self.geometry("450x550")
        self.control = control
        self.state_vars = StateVars()

        self.cycler = Cycler(self.cycle_program, self.control)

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
        # Polling starts only after user selects a real ITEC
        self.polling_started = False
        self.poll_gen = 0
        self.active_workers = 0

        self.time_remaining_var = tk.StringVar(value="--:--:--")
        self.state_name_var =  tk.StringVar(value="Not Running")
        self.cyclenum_var =  tk.StringVar(value="Cycle:0")
        self.cycle_is_running = False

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
        self.connect_label = tk.Label(
            section,
            textvariable=self.conn_state_var,
            bg="White",
            fg="black",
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
        row = 0;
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


        # -----------------------------------------------------
        # External JSON Control Toggle
        # -----------------------------------------------------

        #--------------- CYCLE CONTROLS ------------------------------------
        self.v_var = []
        self.r_var = []
        self.d_var = []
        # Column headers
        headers = ["Step", "Target_V (V)", "Ramp Rate (V/s)", "Duration (s)"]
        for col, text in enumerate(headers):
            ttk.Label(section, text=text, font=("TkDefaultFont", 10, "bold")).grid(
                row=0, column=col, padx=5, pady=5
            )

        for num in range(4):
            # Name
            col = 0
            row = num + 1 # skip titles above
            step = self.cycle_program.steps[num]
            print("DEBUG:", step.target_voltage)
            color = self.cycle_program.cycle_colors[num]
            ttk.Label(section, text=step.name, foreground="white", background=color).grid(row=row, column=col, padx=5, pady=3)

            # Target Voltage
            col +=1
            self.v_var.append(tk.StringVar(value=str(step.target_voltage)))
            self.v_entry = ttk.Entry(section, textvariable=self.v_var[num], width=10)
            self.v_entry.grid(row=row, column=col, padx=5, pady=3)

            col +=1
            # Ramp Rate
            self.r_var.append(tk.StringVar(value=str(step.ramp_rate)))
            self.r_entry = ttk.Entry(section, textvariable=self.r_var[num], width=10)
            self.r_entry.grid(row=row, column=col, padx=5, pady=3)

            col +=1
            # Duration
            self.d_var.append(tk.StringVar(value=str(step.duration_s)))
            self.d_entry = ttk.Entry(section, textvariable=self.d_var[num], width=10)
            self.d_entry.grid(row=row, column=col, padx=5, pady=3)

        # State Name
        row = 5; col = 0
        self.state_name_label = tk.Label(
            section, textvariable=self.state_name_var,
            font=("Arial", 12),
            foreground="white", background="black"
            )
        self.state_name_label.grid(row=row, column=col)
#        self.state_name_label.config(fg="white", bg="blue")

        # Cycle Number
        col += 1
        ttk.Label(section,
                  textvariable=self.cyclenum_var,
                  font=("Arial", 12)
                  ).grid(row=row, column=col)

        # Elapsed time
        col += 1
        et_label =ttk.Label(section, textvariable=self.time_remaining_var, font=("Arial", 14))
        et_label.grid(row=row, column=col, columnspan=2)

        # Connection status and control
        row +=1 ; col = 0
        ttk.Button(section, text="RUN", command=self.on_run_cycle).grid(row=row, column=col, sticky="we", **pad)

        col +=1
        ttk.Button(section, text="STOP", command=self.on_stop_cycle).grid(row=row, column=col, sticky="we", **pad)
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
        self.active_workers += 1
        try:
            if gen != self.poll_gen:
                raise Exception("stale")

            driver = self.control.drivers[self.active_itec]

            # DO NOT RETURN EARLY HERE
            # Let read_* handle reconnection
            v = i = p = vs = float('nan')

            try:
                v = driver.read_voltage()
                if gen != self.poll_gen:
                    raise Exception("stale")

                time.sleep(INTERMSG_DELAY)

                i = driver.read_current()
                if gen != self.poll_gen:
                    raise Exception("stale")

                time.sleep(INTERMSG_DELAY)

                p = v * i
                vs = self.control.get_last_Vset()

            except Exception as e:
                # Soft fail
                self.after(0, lambda: (
                    self.message_label.config(foreground="red"),
                    self.message_var.set("Polling ERROR"),
                    self.status_var.set("ERROR")
                ))

            # If stale after reads
            if gen != self.poll_gen:
                raise Exception("stale")

            # GUI update
            self.after(0, lambda: self._update_gui_from_poll(v, i, p, vs))

        finally:
            # ALWAYS RUNS
            self.active_workers -= 1
            if self.active_workers > 1:
                msg = f"[WORKER BACKLOG] end gen={gen}, active={self.active_workers}"
                self.after(0, lambda: (
                    self.message_label.config(foreground="yellow"),
                    self.message_var.set(msg),
                    print(msg)
                ))
    """
    def _poll_worker(self, gen):
        self.active_workers += 1  # backlog counter

        try:
            # If generation changed, drop this worker
            if gen != self.poll_gen:
                return

            driver = self.control.drivers[self.active_itec]

            # IMPORTANT: do NOT bail out just because connected is False.
            # Let read_*() / _query() handle reconnect attempts.
            v = i = p = vs = float('nan')

            try:
                v = driver.read_voltage()

                if gen != self.poll_gen:
                    print("poll worker stale v")
                    return
                time.sleep(INTERMSG_DELAY)

                i = driver.read_current()
                if gen != self.poll_gen:
                    print("poll worker stale i")
                    return
                time.sleep(INTERMSG_DELAY)

                # Compute power locally to save a query
                p = v * i

                # Use last Vset from control (no LAN query)
                vs = self.control.get_last_Vset()

            except Exception as e:
                # Soft-fail: log, show message, but keep pipeline alive
                v = i = p = vs = float('nan')
                if gen == self.poll_gen:
                    msg = "Polling ERROR"
                    print(msg, e)
                    # Schedule GUI updates on main thread
                    self.after(0, lambda: (
                        self.message_label.config(foreground="red"),
                        self.message_var.set(msg),
                        self.status_var.set("ERROR")
                    ))

            # If generation changed after reads, drop results
            if gen != self.poll_gen:
                return

            # Push values to GUI on main thread
            self.after(0, lambda: self._update_gui_from_poll(v, i, p, vs))

        finally:
            self.active_workers -= 1  # backlog counter
            if self.active_workers > 1:
                msg = f"[WORKER BACKLOG] end gen={gen}, active={self.active_workers}"
                # Schedule GUI update on main thread
                self.after(0, lambda: (
                    self.message_label.config(foreground="blue"),
                    self.message_var.set(msg),
                    print(msg)
                ))
    """
    def _poll(self):
        gen = self.poll_gen

        # ---------------------------------------------------------
        # BACKLOG DETECTION + CLEARING
        # ---------------------------------------------------------
        if self.active_workers > 1:
            # Show backlog warning
            msg = f"Backlog pause: gen={gen}, active={self.active_workers}"
            self.message_label.config(foreground="red")
            self.message_var.set(msg)
            print(msg)
        else:
            # Clear backlog warning when backlog is gone
            self.message_label.config(foreground="black")
            self.message_var.set("Polling Ok")
            # Safe to spawn a new worker
            threading.Thread(
                target=self._poll_worker, # POLL WORKER CALLED HERE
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
            cycle_num = self.cycler.get_cycles()
            self.cyclenum_var.set(f"Cycles:{cycle_num}")
            cycle_name = self.cycler.get_subcycle_name()
            this_subcycle = self.cycler.get_subcycle_number()

            self.state_name_var.set(cycle_name)
            color = self.cycle_program.cycle_colors[this_subcycle]
            self.state_name_label.config(bg=color)
        else: # cycle isnt running
            self.message_var.set("Cycle Stopped")

    def stop_ramp(self):
        self.control.ramp_active = False

    def fetch_cycle_data(self):
        for num in range(4):
            self.step = self.cycle_program.steps[num]
            self.step.target_voltage = float(self.v_var[num].get())
            self.step.ramp_rate = float(self.r_var[num].get())
            self.step.duration_s = float(self.d_var[num].get())
        #for num in range(4):
        #    self.step = self.cycle_program.steps[num]
        #    print("DEBUG: CYCLE:",num , self.step.target_voltage, self.step.ramp_rate, self.step.duration_s )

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
        # didnt help self.poll_gen =0; self.active_workers = 0

        label = self.active_itec
        if not label:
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
        self.fetch_cycle_data()
        self.cycler.cycle_start()
        self.state_name_label.config(fg="white", bg="blue")

    def on_stop_cycle(self):
        print("on_stop_cycle")
        self.cycle_is_running = False
        self.state_name_var.set("Stopped")
        self.state_name_label.config(fg="red",bg="white")
        self.cycler.cycle_halt()
