# ITEC_Controller/gui.py
import math  # to detect "nan" values
import time
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import filedialog
from tkinter import ttk

import files
from files import get_log_file_path, open_log_file, close_log_file

from control import ControlManager
from cycler import Cycler
from data_classes import CLIENT_PORT1, CLIENT_PORT2
from data_classes import StateVars, CycleProgram, ColorConfig

POLL_MS = 1000  # mSecs
INTERMSG_DELAY = 0.2 # secs

#-------------------------------------------------------------------
# see version.py
from version import Version
#-------------------------------------------------------------------

class ItecApp(tk.Tk):
    def __init__(self, control: ControlManager):
        super().__init__()
#        self.geometry("450x550")
        self.control = control
        self.control.gui = self   # allow control to disable external control
        self.state_vars = StateVars()
        self.cycle_program = CycleProgram()
        self.step = {}
        self.cycler = Cycler(self.cycle_program, self.control)
        self.color_index= ColorConfig().colors
        self.protocol("WM_DELETE_WINDOW", self.on_exit)

        self.title("Single ITEC Controller: "+Version.revision)
        self.resizable(False, False)

        self.active_itec = list(self.control.itec_map.keys())[1]   # default selection
        self.control.set_active_itec(self.active_itec)   # keep control on the same ITEC
        self._poll_id = None   # pending poll timer, only one may exist

        # Global default font stays unchanged
        self.font_size = tk.IntVar(value=16)

        # Dedicated realtime data font (only V/I/P use this)
        self.data_font = tkfont.Font(family="TkDefaultFont", size=14, weight="bold")

        self.cycle_is_running = False
        self.pause = False
        self.output_off_warned = False   # "OUTPUT IS OFF" is showing
        # -------------------------------
        # External Control State
        # -------------------------------
        self.external_enabled = tk.BooleanVar(value=True)
        self.external_watcher = None
        self.sock = None

        self._build_vars()
        self._build_widgets()
        self.start_time = time.time()
        self._update_clock()
        # file logging
        self.logging_enabled = False
        self.log_file = None
        self.log_path = None
        self.log_index = 1  # for auto-increment filenames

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
        self.vset_var = tk.StringVar(value="0.0")  # entry field, user editable
        self.vset_live_var = tk.StringVar(value="0.000000")  # read back from the ITEC

        self.iset_pos_var = tk.StringVar()
        self.iset_neg_var = tk.StringVar()

        # Connection status  and time
        self.time_var = tk.StringVar(value="--:--:--")
        self.conn_state_var = tk.StringVar(value="Disconnected")

        self.time_remaining_var = tk.StringVar(value="--:--:--")
        self.state_name_var =  tk.StringVar(value="Not Running")
        self.cyclenum_var =  tk.StringVar(value="Cycle:0")
        self.cycle_is_running = False
        self.subcycle = -1
        self.cycle_num = 0
        self.cycle_file_var = tk.StringVar(value="NOT LOADED")
        # Create lists to hold the StringVars for each cycle step
        self.step_name_vars = []
        self.step_name_labels = []
        self.step_voltage_vars = []
        self.step_ramp_vars = []
        self.step_duration_vars = []
        #self.step_color_vars = []
        self.port_var = tk.IntVar(value=CLIENT_PORT1)

    # --- Layout ---
    def show_device_config_popup(self):
        win = tk.Toplevel(self)
        win.title("Recommended Config")
        win.geometry("350x300")
        #win.grab_set()  # modal popup if you want to require return

        tk.Label(win, text="Recommended Config",
                 font=("Arial", 14, "bold")).pack(pady=10)

        frame = tk.Frame(win)
        frame.pack(fill="both", expand=True, padx=10)

        # Loop through all config parameters
        for key, value in self.cycle_program.config.values.items():
            row = tk.Frame(frame)
            row.pack(fill="x", pady=3)

            tk.Label(row, text=f"{key}:", width=18, anchor="w").pack(side="left")
            tk.Label(row, text=str(value), anchor="w", fg="blue").pack(side="left")

        tk.Button(win, text="Close", command=win.destroy).pack(pady=10)
    def seconds_to_hms(self, seconds: float) -> str:
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = seconds % 60  # keeps fractional part
        return f"{hours:02d}:{minutes:02d}:{secs:03.1f}"

    def hms_to_seconds(self, hms: str) -> float:
        h, m, s = hms.split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)


    def _build_widgets(self):
        padxy = dict(padx=5, pady=3)
        section_row = 0

        # -------NEW SECTION TOP -------------------------------------------------------------------
        section = tk.Frame(self, bg="#f0f0f0", padx=10, pady=10, borderwidth=2, relief="groove")
        section.grid(row=section_row, column=0, sticky="nsew") # within the window
        row = 0 ; col = 0 # within this section
        # -------------------------------------------------------------------------------------------

        self.itec_dropdown = ttk.Combobox(
            section,
            textvariable=self.itec_var,
            values=["Select ITEC…"] + list(self.control.itec_map.keys()),
            width=12,
            state="readonly",
        )
        self.itec_dropdown.grid(row=row, column=col, columnspan=1, sticky="w", **padxy)
        self.itec_dropdown.bind("<<ComboboxSelected>>", self.on_itec_changed)

        col+=1
        # Port A (5001)
        ttk.Radiobutton(
            section,
            text="Port A",
            variable=self.port_var,
            value=CLIENT_PORT1
        ).grid(row=row, column=col, padx=5)

        col+=1
        # Port B (5002)
        ttk.Radiobutton(
            section,
            text="Port B",
            variable=self.port_var,
            value=CLIENT_PORT2
        ).grid(row=row, column=col, padx=5)
        # -----------------------------------------------------
        # External JSON Control Toggle
        # -----------------------------------------------------
        col +=1
        ttk.Checkbutton(
            section,
            text="Enable External Control",
            variable=self.external_enabled,
            command=self.on_toggle_external_control,
        ).grid(row=row, column=col, columnspan=3, sticky="w", padx=5, pady=5)


        # Connection status and control
        row +=1 ; col = 0
        tk.Button(section, text="Connect", command=self.on_connect).grid(row=row, column=col, sticky="we", **padxy)

        col +=1
        tk.Button(section, text="Disconnect", command=self.on_disconnect).grid(row=row, column=col, sticky="we", **padxy)

        col +=1
        self.connect_label = tk.Label(
            section,
            textvariable=self.conn_state_var,
            #background="White",
            foreground="blue",
            width=13,
            relief="groove"
        )
        self.connect_label.grid(row=row, column=col, **padxy)
        col +=1
        tk.Button(section, text="Recommended Config",
                  command=self.show_device_config_popup).grid(row=row, column=col, sticky="we", **padxy)

        row +=1; col = 0
        self.log_button = tk.Button(
            section,
            text="Enable Logging",
            width=14,
            command=self.on_toggle_logging
        )
        self.log_button.grid(row=row, column=col, padx=4, pady=4)

        col +=1
        self.sim_button = tk.Button(
            section,
            text="Simulator OFF",
            width=14,
            command=self.on_toggle_simulator
        )
        self.sim_button.grid(row=row, column=col, padx=4, pady=4)

        # Elapsed time
        row += 1 ; col = 0
        ttk.Label(section, textvariable=self.time_var, font=("Arial", 14)).grid(row=row, column=col)

        # Error message wide field
        col += 1
        self.message_label = tk.Label(section,
                            textvariable=self.message_var,
                            foreground= "blue",
                            font=("Arial", 12, "bold")
        )
        self.message_label.grid( row=row, column=col,columnspan=3, sticky="w", **padxy)

        # -------NEW SECTION LIVE READINGS --------------------------------------------------------
        section_row +=1
        section = tk.Frame(self, bg="#f0f0f0", padx=10, pady=10, borderwidth=2, relief="groove")
        section.grid(row=section_row, column=0, sticky="nsew") # within the window
        row = 0 ; col = 0 # within this section
        # -------------------------------------------------------------------------------------------

        # Live readings (use realtime font)
        ttk.Label(section, text="Voltage (V):", font=self.data_font).grid(row=row, column=col, sticky="e", **padxy)
        col += 1
        ttk.Label(section, textvariable=self.volt_var, font=self.data_font).grid(
            row=row, column=col, sticky="w", **padxy
        )
        row +=1 ; col = 0
        ttk.Label(section, text="Vset (V):", font=self.data_font).grid(row=row, column=col, sticky="e", **padxy)
        col += 1
        ttk.Label(section, textvariable=self.vset_live_var, font=self.data_font).grid(
            row=row, column=col, sticky="w", **padxy
        )
        row +=1 ; col = 0
        ttk.Label(section, text="Current (A):", font=self.data_font).grid(row=row, column=col, sticky="e", **padxy)
        col += 1
        ttk.Label(section, textvariable=self.curr_var, font=self.data_font).grid(
            row=row, column=col, sticky="w", **padxy
        )
        row +=1 ; col = 0
        ttk.Label(section, text="Power (W):", font=self.data_font).grid(row=row, column=col, sticky="e", **padxy)
        col += 1
        ttk.Label(section, textvariable=self.pow_var, font=self.data_font).grid(
            row=row, column=col, sticky="w", **padxy
        )

        # -------NEW SECTION FONT SLIDER-------------------------------------------------------------
        section_row += 1
        section = tk.Frame(self, bg="#f0f0f0", padx=50, pady=2, borderwidth=1, relief="solid")
        section.grid(row=section_row, column=0, sticky="nsew")  # within the window
        row = 0
        col = 0  # within this section
        # -------------------------------------------------------------------------------------------

        # Font size slider (affects ONLY realtime data)
        ttk.Label(section, text="Font size").grid(row=row, column=col, sticky="e", **padxy)
        self.font_slider = ttk.Scale(
            section,
            from_=10,
            to=32,
            orient="horizontal",
            variable=self.font_size,
            command=self.on_font_change,
        )
        col += 1
        self.font_slider.grid(row=row, column=col, columnspan=2, sticky="we", **padxy)


        # -------NEW SECTION CONFIG-----------------------------------------------------------------
        section_row +=1
        section = tk.Frame(self, bg="#f0f0f0", padx=10, pady=10, borderwidth=2, relief="groove")
        section.grid(row=section_row, column=0, sticky="nsew") # within the window
        row = 0 ; col = 0 # within this section
        # -------------------------------------------------------------------------------------------

    # Output state + toggle
        ttk.Label(section, text="Output:").grid(row=row, column=col, sticky="e", **padxy)
        col += 1
        ttk.Label(section, textvariable=self.outp_var).grid(row=row, column=col, sticky="w", **padxy)
        col += 1
        ttk.Button(section, text="Toggle Output", command=self.on_toggle_output).grid(
            row=row, column=col, columnspan=2, sticky="we", **padxy
        )
        # Set I+
        row +=1 ; col = 0
        ttk.Label(section, text="Set I+ (A):").grid(row=row, column=col, sticky="e", **padxy)
        col += 1
        ttk.Entry(section, textvariable=self.iset_pos_var, width=10).grid(
            row=row, column=col, sticky="w", **padxy
        )
        col += 1
        ttk.Button(section, text="Apply", command=self.on_apply_current_pos).grid(
            row=row, column=col, sticky="we", **padxy
        )

        # Set I-
        row +=1 ; col = 0
        ttk.Label(section, text="Set I- (A):").grid(row=row, column=col, sticky="e", **padxy)
        col += 1
        ttk.Entry(section, textvariable=self.iset_neg_var, width=10).grid(
            row=row, column=col, sticky="w", **padxy
        )
        col += 1
        ttk.Button(section, text="Apply", command=self.on_apply_current_neg).grid(
            row=row, column=col, sticky="we", **padxy
        )

        # Set Voltage
        row +=1 ; col = 0
        ttk.Label(section, text="Set Voltage (V):").grid(row=row, column=col, sticky="e", **padxy)
        col += 1
        ttk.Entry(section, textvariable=self.vset_var, width=10).grid(
            row=row, column=col, sticky="w", **padxy
        )
        col +=1
        ttk.Button(section, text="Apply", command=self.on_apply_voltage).grid(
            row=row, column=col, sticky="we", **padxy
        )

        # Ramp rate entry (V/s)
        row +=1 ; col = 0
        ttk.Label(section, text="Ramp Rate (V/s):").grid(row=row, column=col, sticky="e", **padxy)
        self.ramp_rate_var = tk.StringVar(value="0.25")
        col += 1
        self.ramp_rate_entry = ttk.Entry(section, textvariable=self.ramp_rate_var, width=10)
        self.ramp_rate_entry.grid(row=row, column=col, sticky="w", **padxy)

        # Ramp enable checkbox
        col += 1
        self.ramp_enabled = tk.BooleanVar(value=False)
        self.ramp_check = ttk.Checkbutton(
            section,
            text="Ramp Enable",
            variable=self.ramp_enabled
        )
        self.ramp_check.grid(row=row, column=col, sticky="w", **padxy)

        # -------NEW SECTION CYCLE STATUS-------------------------------------------------------
        section_row +=1
        section = tk.Frame(self, bg="#f0f0f0", padx=10, pady=10, borderwidth=2, relief="groove")
        section.grid(row=section_row, column=0, sticky="nsew") # within the window
        row = 0 ; col = 0 # within this section
        # --------------------------------------------------------------------------------------
        #SAVE LOAD
        ttk.Button(section, text="SAVE...",
            command=self.on_save_cycle
        ).grid(row=row, column=col, sticky="we", **padxy)

        col +=1
        ttk.Button(section, text="LOAD...",
            command=self.on_load_cycle
        ).grid(row=row, column=col, sticky="we", **padxy)

        # FILE NAME
        col +=1
        style = ("TkDefaultFont", 12, "bold")
        ttk.Label(section,
                  textvariable=self.cycle_file_var,
                  font= style,
                  ).grid(pady=5, row=row, column=col, columnspan=3)

        # ACTIVE State Name
        row += 1
        col = 0
        self.state_name_label = ttk.Label(
            section, textvariable=self.state_name_var,
            width=14, font=style,
            foreground="white", background="black"
        )
        self.state_name_label.grid(pady=10, row=row, column=col, columnspan=2)
        #        self.state_name_label.config(fg="white", bg="blue")

        # Cycle Number
        col += 2
        ttk.Label(section,
                  textvariable=self.cyclenum_var,
                  font=style
                  ).grid(pady=5, row=row, column=col)

        # Elapsed time
        col += 1
        et_label = ttk.Label(section, textvariable=self.time_remaining_var, font=("Arial", 14,"bold"))
        et_label.grid(pady=5,padx=25, row=row, column=col, columnspan=2)


        # -------NEW SECTION CYCLE STATUS-------------------------------------------------------
        section_row +=1
        section = tk.Frame(self, bg="#f0f0f0", padx=10, pady=10, borderwidth=2, relief="groove")
        section.grid(row=section_row, column=0, sticky="nsew") # within the window
        row = 0 ; col = 0 # within this section
        # --------------------------------------------------------------------------------------


        # Column headers
        headers = ["Step", "Target(V)", "Ramp(V/s)", "Duration(s)"]
        for col, text in enumerate(headers):
            ttk.Label(section, text=text, font=style).grid(
                row=row, column=col, padx=5, pady=5
            )

        col = 0
        row = 3
        for idx, step in enumerate(self.cycle_program.steps):
            name_var = tk.StringVar(value=step.name)
            volt_var = tk.StringVar(value=str(step.target_voltage))
            ramp_var = tk.StringVar(value=str(step.ramp_rate))
            #dur_str = self.seconds_to_hms(step.duration_s)
            dur_str = str(step.duration_s)
            dur_var = tk.StringVar(value=dur_str)
            #color = step.color
            self.step_name_vars.append(name_var)
            self.step_voltage_vars.append(volt_var)
            self.step_ramp_vars.append(ramp_var)
            self.step_duration_vars.append(dur_var)

            color = self.color_index[min(idx,7)]
            name_label =tk.Entry(section, width=14, font=style,
                    textvariable=name_var,background=color,foreground="black")

            name_label.grid(row = row , column=col, **padxy)
            # store so we can change colors later
            self.step_name_labels.append(name_label)

            tk.Entry(section, width=10, font=style,
                     textvariable=volt_var).grid(row = row , column=col+1)
            tk.Entry(section, width=10, font=style,
                     textvariable=ramp_var).grid(row = row , column=col+2)
            tk.Entry(section, width=10, font=style,
                     textvariable=dur_var).grid(row = row , column=col+3)
            row +=1

        # Cycler controls
        style = ttk.Style()
        style.configure("RunButton.TButton", font=("Arial", 10, "bold"),foreground="green")
        #RUN
        row +=1 ; col = 0
        ttk.Button(section, text="RUN",
            command=self.on_run_cycle,
            style="RunButton.TButton"
        ).grid(row=row, column=col, sticky="we", **padxy)
        #STOP
        style.configure("StopButton.TButton", font=("Arial", 10, "bold"),foreground="red")
        col +=1
        ttk.Button(section, text="STOP",
            command=self.on_stop_cycle,
            style="StopButton.TButton"
        ).grid(row=row, column=col, sticky="we", **padxy)
        #PAUSE
        style.configure("PauseButton.TButton", font=("Arial", 10, "bold"),foreground="blue")
        col +=1
        ttk.Button(section, text="PAUSE",
            command=self.on_pause_cycle,
            style="PauseButton.TButton"
        ).grid(row=row, column=col, sticky="we", **padxy)

    # --- Polling loop ---
#    def enable_external_control(self):
#        self.external_enabled.set(True)
#        self.control.driver.go_remote()

    def _restart_polling(self):
        msg = "Polling in progress" # never get here
        self.message_var.set(msg)
        self.message_label.config(foreground="blue")
        print(msg)
        self._schedule_poll(0)

    def _schedule_poll(self, delay_ms):
        """Schedule the next poll, replacing any pending one, so that
        reconnecting never leaves two loops running (ramps would speed up)."""
        if self._poll_id is not None:
            self.after_cancel(self._poll_id)
        self._poll_id = self.after(delay_ms, self._poll)

    def update_settings(self):
        label = self.active_itec
        if not label:
            msg = "No ITEC selected"
            self.message_var.set(msg)
            self.message_label.config(foreground="red")
            print(msg)
            return
        driver = self.control.drivers[label]

        settings = self.control.read_settings()
        Vs = settings["Vs"]
        Is = settings["Is"]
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
        #update status
        msg = "Settings Updated"
        self.message_var.set(msg)
        self.message_label.config(foreground="blue")

    def _update_gui_from_poll(self, v, i, p, vs):
        """
        Runs on the Tkinter thread.
        Updates GUI variables and clock.
        """
        self.volt_var.set(f"{v:.4f}")
        self.vset_live_var.set(f"{vs:.4f}")
        self.curr_var.set(f"{i:.4f}")
        self.pow_var.set(f"{p:.4f}")
        if self.cycle_is_running:
            self.vset_var.set(f"{vs:.4f}")
            if any(math.isnan(x) for x in (v, i, p)):
                self.message_var.set("DEBUG: Nans active, on_connect invoked")
                self.message_label.config(foreground="red")
                print("DEBUG: Nans active.. issuing reconnection")
                self.on_connect()

    def read_values(self):
        driver = self.control.drivers[self.active_itec]
        # Safe defaults
        v = i = p = vs = float('nan')
        try:
            v = driver.read_voltage()
            i = driver.read_current()
            p = v * i
            vs = self.control.read_Vset()
        finally:
            return v, i, p, vs

    def write_log_row(self,state_name,v,i,p,vs):
        if not self.log_file:
            return
        # Collect real-time value
        timestamp = self.time_var.get() # todo better if calculated
#        timestamp = time.strftime("%H:%M:%S")
        cycle_num = self.cycle_num
        # Build row
        row = [
            timestamp,
            str(cycle_num),
            state_name,
            f"{v:.4f}",
            f"{i:.4f}",
            f"{p:.4f}",
            f"{vs:.4f}",
        ]

        # Write tab-delimited row
        self.log_file.write("\t".join(row) + "\n")
        self.log_file.flush()

    def _poll(self)->None:
        self._poll_id = None
#        driver = self.control.drivers[self.active_itec]
        # Safe defaults
        v = i = p = vs = float('nan')
        try:
           v, i, p, vs = self.read_values()
        except Exception as e:
            print("Poll error:", e)
        self._update_gui_from_poll(v, i, p, vs)
        # ---------------------------------------------------------
        # MAIN THREAD TASKS (GUI-SAFE)
        # ---------------------------------------------------------
        self._update_clock()
        self.control.ramp_tick()
        if self.cycle_is_running:
            if self.logging_enabled:
                state_name = self.state_name_var.get()
                self.write_log_row(state_name,v,i,p,vs)
            self._update_cycle_status()
            self.cycler.cycle_handler()

        # ---------------------------------------------------------
        # SCHEDULE NEXT POLL
        # ---------------------------------------------------------
        self._schedule_poll(POLL_MS)

    def _update_clock(self):
#        self.time_var.set(time.strftime("%H:%M:%S"))
        self.elapsed_secs = time.time() - self.start_time
        self.time_var.set(time.strftime("%H:%M:%S", time.gmtime(self.elapsed_secs)))

    def _update_cycle_status(self):
        if not self.cycle_is_running:
            print("DEBUG: _update_cycle_status but cycle isn't running")
            return
        trem = self.cycler.get_time_remaining()
        self.time_remaining_var.set(time.strftime("%H:%M:%S", time.gmtime(trem)))
        this_subcycle = self.cycler.get_subcycle_number()
        subcycle_changed = self.subcycle != this_subcycle
        if subcycle_changed: #update only on change
            self.subcycle = this_subcycle
            self.cycle_num = self.cycler.get_cycles()
            cycle_num = self.cycle_num
            cycle_name = self.cycler.get_subcycle_name()
            self.state_name_var.set(cycle_name)
            color = str(self.color_index[this_subcycle])

            cycle_subcycle_str = str(f"Cycles:{cycle_num}.{this_subcycle}") #used later
            self.cyclenum_var.set(cycle_subcycle_str)
            #color = self.cycler.get_subcycle_color() # gets previous!
            self.state_name_label.config(background =color,foreground="black")
            print(f"{cycle_name} color:{color}")

        # update message field at top of gui
        # RUN never switches the output on, so say so until the user does
        driver = self.control.driver
        if driver.connected and not driver.output_enable:
            self.message_label.config(foreground="red")
            self.message_var.set("OUTPUT IS OFF - press Toggle Output")
            self.output_off_warned = True
        elif subcycle_changed or self.output_off_warned:
            self.output_off_warned = False
            step = self.cycle_program.steps[this_subcycle]
            self.message_label.config(foreground="green")
            self.message_var.set(f"ACTIVE: Cycles:{self.cycle_num}.{this_subcycle},{step.name}, Target: {step.target_voltage} V")

    #def stop_ramp(self):
    #    self.control.ramp_active = False
    def _update_status_message(self,msg,color_str):
        self.message_var.set(msg)
        self.message_label.config(foreground=color_str)
        print(msg)

    # -------- Event handlers -------
    def on_connect(self):
        if self.external_enabled:
            port = self.port_var.get()
            self.control.on_connect_port(port)
        label = self.active_itec
        if not label:
            msg = "No ITEC selected"
            self._update_status_message(msg,"green")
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
        #ensure cycler has stopped
        self.on_stop_cycle()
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
        self._update_status_message(msg, "green")

        self.conn_state_var.set("Disconnected")
        self.connect_label.configure(foreground="red")

    def on_toggle_simulator(self):
        """
        Start/stop the local simulator. While it is ON, Connect goes to the
        simulator instead of the selected ITEC's real address.
        """
        if self.control.simulator.running:
            self.on_disconnect()   # also stops the cycler
            self.control.stop_simulator()
            self.sim_button.config(text="Simulator OFF", bg="SystemButtonFace")
            self._update_status_message("Simulator OFF", "blue")
            return

        # Never drop a live supply or a cycle from this button
        if self.control.any_connected() or self.cycle_is_running:
            self._update_status_message("Disconnect before using simulator", "red")
            return

        try:
            self.control.simulator.start()
        except OSError as e:
            print("Simulator start failed:", e)
            self._update_status_message("SIMULATOR START ERROR", "red")
            return

        self.sim_button.config(text="Simulator ON", bg="lightgreen")
        self._update_status_message("Simulator ON, press Connect", "blue")

    def on_itec_changed(self, event=None):
        new_label = self.itec_var.get()  # <-- get from dropdown, not self.active_itec
        # Ignore placeholder
        if new_label == "Select ITEC…":
            self.active_itec = None
            return
        if new_label == "ITEC #1" or new_label =="ITEC #3":
            self.port_var.set(CLIENT_PORT1)
        else:
            self.port_var.set(CLIENT_PORT2)
        # Disconnect previous ITEC only if it was real
        if getattr(self, "active_itec", None) is not None:
            old_label = self.active_itec
            old_driver = self.control.drivers.get(old_label)
            if old_driver and old_driver.connected:
                try:
                    old_driver.disconnect()
                    self.conn_state_var.set("Disconnected")
                    self.connect_label.configure(foreground="blue")
                except Exception as e:
                    msg = "DISCONNECT ERROR"
                    self._update_status_message(msg, "red")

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
        self.ramp_enabled.set(True)
        self.subcycle = -1
        self.fetch_cycle_data()
        #print("DEBUG: BEFORE RUN:", [(s.name, s.target_voltage) for s in self.cycle_program.steps])
        self.cycler.cycle_start()
        self.state_name_label.config(foreground="white", background="blue")

    def on_stop_cycle(self):
        print("on_stop_cycle")
        self.cycle_is_running = False
        self.ramp_enabled.set(False)
        self.control.stop_ramp() # kill the ramp if running so cycle terminates immediately
        self.subcycle = -1
        self.state_name_var.set("Stopped")
        self.state_name_label.config(foreground="red", background="white")
        self.message_var.set("Cycler Stopped")
        self.message_label.config(foreground="blue")
        self.cycler.cycle_halt()
        if self.logging_enabled:
            self.logging_enabled = False
            close_log_file(self.log_file)
            self.log_file = None
            self.log_button.config(text="Enable Logging", bg="SystemButtonFace")

    def on_pause_cycle(self):
        print("on_pause_cycle")
        if not self.cycle_is_running: #assume already paused
            self.cycler.cycle_pause_tog()
            self.cycle_is_running = True
            this_name = self.cycle_program.steps[self.subcycle].name
            self.state_name_var.set(this_name)
        else:
            self.cycle_is_running = False
            self.state_name_var.set("Paused")
            self.cycler.cycle_pause_tog()

    def on_toggle_logging(self):
        if not self.logging_enabled:
            # Turn ON
            file_path = get_log_file_path(self.log_path, filedialog)
            if not file_path:
                return

            self.log_path = file_path
            self.log_file = open_log_file(file_path)
            self.logging_enabled = True
            self.log_button.config(text="Disable Logging", bg="lightgreen")

        else:
            # Turn OFF
            self.logging_enabled = False
            close_log_file(self.log_file)
            self.log_file = None
            self.log_button.config(text="Enable Logging", bg="SystemButtonFace")

    # ------------- load and save cycle program functions ------------------------------


    def fetch_cycle_data(self):
        for idx, step in enumerate(self.cycle_program.steps):
            step.name = self.step_name_vars[idx].get()
            step.color = self.color_index[min(idx, 7)]
            step.target_voltage = float(self.step_voltage_vars[idx].get())
            step.ramp_rate = float(self.step_ramp_vars[idx].get())
            step.duration_s = float(self.step_duration_vars[idx].get())
            print("loading ",step.name,step.color,step.target_voltage)

    def update_cycle_gui_fields(self):
        for idx, step in enumerate(self.cycle_program.steps):
            self.step_name_vars[idx].set(step.name)
            self.step_name_labels[idx].config(background=self.color_index[min(idx, 7)])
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
        fname = Path(path).name
        self.cycle_file_var.set(fname)
        program,colors = files.load_cycle_program(path)
        if program is None:
            msg = f"{fname}Failed to load"
            self._update_status_message(msg,"red")
            return
        # Replace the existing program
        self.cycle_program = program
        self.cycler.cycle = self.cycle_program  # ← THIS LINE IS REQUIRED
        self.cycler.cycle_program = program
        self.cycler.state = StateVars()
        self.color_index = colors

        # Push values into GUI fields
        self.update_cycle_gui_fields()
        self.update_idletasks() # force updatE
        msg=f"{self.cycle_file_var.get()} loaded"
        self._update_status_message(msg, "green")

    def on_save_cycle(self):
        path = filedialog.asksaveasfilename(
            title="Save Cycle Program",
            defaultextension=".json",
            filetypes=[("JSON Files", "*.json")]
        )
        if not path:
            return
        fname = Path(path).name
        self.cycle_file_var.set(fname)
        # Pull GUI values into the program object
        self.fetch_cycle_data()
        self.cycler.cycle = self.cycle_program  # ← keep Cycler in sync
        files.save_cycle_program(path, self.cycle_program)
        self._update_status_message(f"{fname} Saved", "blue")

