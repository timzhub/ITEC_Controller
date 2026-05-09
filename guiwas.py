# ITEC_Controller/gui.py
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk
from tkinter import messagebox
import time
import traceback
import winsound

from control import ControlManager

POLL_MS = 3000  # 3 second

class ItecApp(tk.Tk):
    def __init__(self, control: ControlManager):
        super().__init__()
        self.control = control
        self.control.gui = self   # allow control to disable external control
        self.protocol("WM_DELETE_WINDOW", self.on_exit)

        self.title("Single ITEC Controller")
        self.resizable(False, False)

        # Global default font stays unchanged
        self.font_size = tk.IntVar(value=14)

        # Dedicated realtime data font (only V/I/P use this)
        self.data_font = tkfont.Font(family="TkDefaultFont", size=14, weight="bold")

        # Polling starts only after user selects a real ITEC
        self.polling_started = False

        # -------------------------------
        # External Control State
        # -------------------------------
        self.external_enabled = tk.BooleanVar(value=False)
        self.external_watcher = None

        self._build_vars()
        self._build_widgets()
        self._load_initial_limits()
        self.start_time = time.time()
        self._update_clock()

    def on_exit(self):
        try:
            # Return supply to LOCAL mode
            self.control.driver.go_local()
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
        self.itec_var = tk.StringVar(value="Select ITEC…")

        self.volt_var = tk.StringVar(value="0.000000")
        self.curr_var = tk.StringVar(value="0.000000")
        self.pow_var = tk.StringVar(value="0.000000")

        self.outp_var = tk.StringVar(value="OFF")
        self.vset_var = tk.StringVar(value="0.0")
        self.iset_var = tk.StringVar(value="0.0")

        self.vset_entry_var = tk.StringVar()
        self.iset_pos_entry_var = tk.StringVar()
        self.iset_neg_entry_var = tk.StringVar()

        self.safety_enabled_var = tk.BooleanVar(value=self.control.safety_enabled)

        self.vmin_var = tk.StringVar()
        self.vmax_var = tk.StringVar()
        self.imin_var = tk.StringVar()
        self.imax_var = tk.StringVar()

        self.safety_banner_var = tk.StringVar(value="Safety OFF")

        # Connection status  and time
        self.status_var = tk.StringVar(value="Status: Idle")
        self.time_var = tk.StringVar(value="--:--:--")

    # --- Layout ---

    def _build_widgets(self):
        pad = dict(padx=5, pady=3)

        # -------NEW SECTION-------------------------------------------------------------------------
        section = tk.Frame(self, bg="#f0f0f0", padx=10, pady=10, borderwidth=2, relief="groove")
        section.grid(row=0, column=0, sticky="nsew") # within the window
        row = 0 ; col = 0 # within this section
        # -------------------------------------------------------------------------------------------

        # Safety banner
        self.safety_banner = tk.Label(
            section,
            textvariable=self.safety_banner_var,
            bg="yellow",
            fg="black",
            font=("TkDefaultFont", 12, "bold"),
        )
        self.safety_banner.grid(row=row, column=col, columnspan=4, sticky="ew", padx=5, pady=5)
        # Clear fault button
        row +=1 ; col = 0
        ttk.Button(section, text="Clear Fault", command=self.on_clear_fault).grid(
            row=row, column=col, columnspan=3, sticky="we", padx=5, pady=5
        )

        # ITEC selector
        row += 1; col = 0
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

        # Local / Remote
        row +=1 ; col = 0
        ttk.Button(section, text="GO LOCAL", command=self.control.go_local).grid(row=row, column=col, sticky="we", **pad)
        self.remote_label = tk.Label(
            section,
            text="LOCAL",
            bg="green",
            fg="black",
            width=10,
            relief="groove"
        )
        col += 1
        self.remote_label.grid(row=row, column=col, padx=5, pady=5)
        # Elapsed time
        col += 1
        ttk.Label(section, textvariable=self.time_var, font=("Arial", 14)).grid(row=row, column=col)
        # -------NEW SECTION-------------------------------------------------------------------------
        section = tk.Frame(self, bg="#f0f0f0", padx=10, pady=10, borderwidth=2, relief="groove")
        section.grid(row=1, column=0, sticky="nsew") # within the window
        row = 0 ; col = 0 # within this section
        # -------------------------------------------------------------------------------------------

        # Live readings (use realtime font)
        row +=1 ; col = 0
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
        section = tk.Frame(self, bg="#f0f0f0", padx=10, pady=10, borderwidth=2, relief="groove")
        section.grid(row=2, column=0, sticky="nsew") # within the window
        row = 0 ; col = 0 # within this section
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


    # Output state + toggle
        row +=1 ; col = 0
        ttk.Label(section, text="Output:").grid(row=row, column=col, sticky="e", **pad)
        col += 1
        ttk.Label(section, textvariable=self.outp_var).grid(row=row, column=col, sticky="w", **pad)
        col += 1
        ttk.Button(section, text="Toggle Output", command=self.on_toggle_output).grid(
            row=row, column=col, columnspan=2, sticky="we", **pad
        )

        # Setpoint readbacks
        row +=1 ; col = 0
        ttk.Label(section, text="V-Set (V):").grid(row=row, column=col, sticky="e", **pad)
        col += 1
        ttk.Label(section, textvariable=self.vset_var).grid(row=row, column=col, sticky="w", **pad)
        row +=1 ; col = 0
        ttk.Label(section, text="I-Set (A):").grid(row=row, column=col, sticky="e", **pad)
        col += 1
        ttk.Label(section, textvariable=self.iset_var).grid(row=row, column=col, sticky="w", **pad)

        # Set Voltage
        row +=1 ; col = 0
        ttk.Label(section, text="Set Voltage (V):").grid(row=row, column=col, sticky="e", **pad)
        col += 1
        ttk.Entry(section, textvariable=self.vset_entry_var, width=10).grid(
            row=row, column=col, sticky="w", **pad
        )
        col +=1
        ttk.Button(section, text="Apply", command=self.on_apply_voltage).grid(
            row=row, column=col, sticky="we", **pad
        )

        # Ramp rate entry (V/s)
        row +=1 ; col = 0
        ttk.Label(section, text="Ramp Rate (V/s):").grid(row=row, column=col, sticky="e", **pad)
        self.ramp_rate_var = tk.StringVar(value="1.0")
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

        # Set I+
        row +=1 ; col = 0
        ttk.Label(section, text="Set I+ (A):").grid(row=row, column=col, sticky="e", **pad)
        col += 1
        ttk.Entry(section, textvariable=self.iset_pos_entry_var, width=10).grid(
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
        ttk.Entry(section, textvariable=self.iset_neg_entry_var, width=10).grid(
            row=row, column=col, sticky="w", **pad
        )
        col += 1
        ttk.Button(section, text="Apply", command=self.on_apply_current_neg).grid(
            row=row, column=col, sticky="we", **pad
        )

        # -------NEW SECTION-------------------------------------------------------------------------
        section = tk.Frame(self, bg="#f0f0f0", padx=10, pady=10, borderwidth=2, relief="groove")
        section.grid(row=3, column=0, sticky="nsew") # within the window
        row = 0 ; col = 0 # within this section
        # -------------------------------------------------------------------------------------------

        # Safety limits block
        row +=1 ; col = 0
        ttk.Label(section, text="Safety Limits").grid(row=row, column=col, columnspan=2, sticky="w", padx=5)
        col += 2
        ttk.Checkbutton(
            section,
            text="Enable Safety Shutdown",
            variable=self.safety_enabled_var,
            command=self.on_toggle_safety,
        ).grid(row=row, column=col, columnspan=3, sticky="w", padx=5, pady=5)

        row +=1 ; col = 0
        ttk.Label(section, text="Vmin").grid(row=row, column=col, sticky="e", **pad)
        col += 1
        ttk.Entry(section, textvariable=self.vmin_var, width=10).grid(row=row, column=col, sticky="w", **pad)
        row +=1 ; col = 0
        ttk.Label(section, text="Vmax").grid(row=row, column=col, sticky="e", **pad)
        col += 1
        ttk.Entry(section, textvariable=self.vmax_var, width=10).grid(row=row, column=col, sticky="w", **pad)
        row +=1 ; col = 0
        ttk.Label(section, text="Imin").grid(row=row, column=col, sticky="e", **pad)
        col += 1
        ttk.Entry(section, textvariable=self.imin_var, width=10).grid(row=row, column=col, sticky="w", **pad)
        row +=1 ; col = 0
        ttk.Label(section, text="Imax").grid(row=row, column=col, sticky="e", **pad)
        col += 1
        ttk.Entry(section, textvariable=self.imax_var, width=10).grid(row=row, column=col, sticky="w", **pad)

        row = row - 3; col = 2
        ttk.Button(section, text="Apply Limits", command=self.on_apply_limits).grid(
            row=row, column=col, rowspan=2, sticky="nswe", **pad
        )
        row = row + 2
        ttk.Button(section, text="Auto-Set (±10%)", command=self.on_auto_set_limits).grid(
            row=row, column=col, rowspan=2, sticky="nswe", **pad
        )

        # -------NEW SECTION-------------------------------------------------------------------------
        section = tk.Frame(self, bg="#f0f0f0", padx=10, pady=10, borderwidth=2, relief="groove")
        section.grid(row=4, column=0, sticky="nsew")
        row = 0
        col = 0
        # -------------------------------------------------------------------------------------------
        # -----------------------------------------------------
        # External JSON Control Toggle
        # -----------------------------------------------------

        ttk.Checkbutton(
            section,
            text="Enable External Control",
            variable=self.external_enabled,
            command=self.on_toggle_external_control,
        ).grid(row=row, column=col, columnspan=3, sticky="w", padx=5, pady=5)

    # --- Initial limits ---
    def _load_initial_limits(self):
        limits = self.control.get_limits()
        self.vmin_var.set("" if limits.get("v_min") is None else str(limits.get("v_min")))
        self.vmax_var.set("" if limits.get("v_max") is None else str(limits.get("v_max")))
        self.imin_var.set("" if limits.get("i_min") is None else str(limits.get("i_min")))
        self.imax_var.set("" if limits.get("i_max") is None else str(limits.get("i_max")))
        self._update_safety_banner()

    # --- Polling loop ---
    def enable_external_control(self):
        self.external_enabled.set(True)
        self.control.driver.go_remote()

    def _start_polling(self):
        self._poll()
        self.vset_entry_var.set(f"{self.readings.v_set:.4f}") # put vset into vset entry point
        if self.readings.i_set > 0:
            self.iset_pos_entry_var.set(f"{self.readings.i_set:.4f}") # put vset into vset entry point
            self.iset_neg_entry_var.set(f"{-self.readings.i_set:.4f}") # put vset into vset entry point
        else :
            self.iset_pos_entry_var.set(f"{-self.readings.i_set:.4f}") # put vset into vset entry point
            self.iset_neg_entry_var.set(f"{self.readings.i_set:.4f}") # put vset into vset entry point

    def update_remote_indicator(self, is_remote):
        if is_remote:
            self.remote_label.config(text="REMOTE", background="red")
        else:
            self.remote_label.config(text="LOCAL", background="green")

    def _poll(self):
        try:
            self.readings = self.control.read()
            # update the clock here
            self._update_clock()

            # Connection OK
            self.status_var.set("Status: OK")
            self.status_label.configure(bg="lightgreen", fg="black")
            # Read remote/local state
            is_remote = self.control.get_remote_state()

            if is_remote:
                self.remote_label.config(text="REMOTE", bg="red", fg="white")
            else:
                self.remote_label.config(text="LOCAL", bg="green", fg="black")

            self.volt_var.set(f"{self.readings.voltage:.6f}")
            self.curr_var.set(f"{self.readings.current:.6f}")
            self.pow_var.set(f"{self.readings.power:.6f}")

            self.outp_var.set("ON" if self.readings.output_on else "OFF")
            self.vset_var.set(f"{self.readings.v_set:.4f}")
            self.iset_var.set(f"{self.readings.i_set:.4f}")

            self._update_safety_banner()
            self._handle_fault_alarm()
            self.control.ramp_tick()
            self.update_remote_indicator(self.readings.remote)

        except TimeoutError:
            self.status_var.set("Status: TIMEOUT")
            self.status_label.configure(bg="red", fg="white")

        except Exception as e:
            traceback.print_exc()  # still prints if console exists
            # Popup window with the error
            #from tkinter import messagebox
            messagebox.showerror("Polling Error", repr(e))
            self.status_var.set("Status: ERROR")
            self.status_label.configure(bg="orange", fg="black")

        self.after(POLL_MS, self._poll)
        #print("poll tick")
    # --- Safety banner / alarm ---
    def _update_clock(self):
#        self.time_var.set(time.strftime("%H:%M:%S"))
        self.elapsed_secs = time.time() - self.start_time
        self.time_var.set(time.strftime("%H:%M:%S", time.gmtime(self.elapsed_secs)))

    def _update_safety_banner(self):
        if not self.safety_enabled_var.get():
            self.safety_banner_var.set("Safety OFF")
            self.safety_banner.configure(bg="yellow", fg="black")
        elif self.control.fault_active:
            self.safety_banner_var.set("SAFETY FAULT")
            self.safety_banner.configure(bg="red", fg="white")
        else:
            self.safety_banner_var.set("Safety ON")
            self.safety_banner.configure(bg="green", fg="black")

    def _handle_fault_alarm(self):
        if self.control.fault_active and self.control.fault:
            winsound.Beep(1000, 150)

    def stop_ramp(self):
        self.control.ramp_active = False

    # --- Event handlers ---

    def on_itec_changed(self, event=None):
        label = self.itec_var.get()

        # Ignore placeholder
        if label == "Select ITEC…":
            return

        # Switch active ITEC
        self.control.set_active_itec(label)
        self.safety_enabled_var.set(self.control.safety_enabled)
        self._load_initial_limits()

        # Start polling only once
        if not self.polling_started:
            self.polling_started = True
            self._start_polling()

    def on_toggle_output(self):
        # Any manual GUI action must disable external control immediately
        self.disable_external_control()
        self.control.toggle_output()

    def on_apply_voltage(self):
        self.disable_external_control()  # safety

        try:
            v = float(self.vset_entry_var.get())
        except ValueError:
            return

        # Update ramp rate
        try:
            self.control.ramp_rate = float(self.ramp_rate_var.get())
        except ValueError:
            self.control.ramp_rate = 1.0

        # Start ramp if enabled
        if self.ramp_enabled.get():
            self.control.start_ramp(v)
        else:
            self.control.set_voltage(v)

    def on_apply_current_pos(self):
        # Any manual GUI action must disable external control immediately
        self.disable_external_control()

        try:
            i = float(self.iset_pos_entry_var.get())
        except ValueError:
            return
        self.control.set_current(i)

    def on_apply_current_neg(self):
        # Any manual GUI action must disable external control immediately
        self.disable_external_control()

        try:
            i = float(self.iset_neg_entry_var.get())
        except ValueError:
            return

        # Negative current limit is set by sending a negative value
        self.control.set_current(i)

#    def on_local(self):
 #       self.control.go_local()

#    def on_remote(self):
 #       self.control.go_remote()

    def on_apply_limits(self):
        try:
            vmin = float(self.vmin_var.get()) if self.vmin_var.get() else None
            vmax = float(self.vmax_var.get()) if self.vmax_var.get() else None
            imin = float(self.imin_var.get()) if self.imin_var.get() else None
            imax = float(self.imax_var.get()) if self.imax_var.get() else None
        except ValueError:
            return

        limits = {
            "v_min": vmin,
            "v_max": vmax,
            "i_min": imin,
            "i_max": imax,
        }
        self.control.save_limits(limits)
        self._update_safety_banner()

    def on_auto_set_limits(self):
        try:
            vset = float(self.vset_var.get())
            iset = float(self.iset_var.get())
        except ValueError:
            return

        vmin = vset * 0.9
        vmax = vset * 1.1
        imin = iset * 0.9
        imax = iset * 1.1

        self.vmin_var.set(f"{vmin:.4f}")
        self.vmax_var.set(f"{vmax:.4f}")
        self.imin_var.set(f"{imin:.4f}")
        self.imax_var.set(f"{imax:.4f}")

        self.on_apply_limits()

    def on_toggle_safety(self):
        enabled = self.safety_enabled_var.get()
        self.control.set_safety_enabled(enabled)
        self._update_safety_banner()

    def on_clear_fault(self):
        self.control.clear_fault()
        self._update_safety_banner()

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

