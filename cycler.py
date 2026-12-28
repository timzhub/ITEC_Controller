
from data_classes import StateVars, CycleProgram
import time
from control import ControlManager
"""
------------------ CYCLE STATE MACHINE CONTROLLER-----------------------------
called from control?
get_state(self)
    Dwell Start --> Ramp up --> Dwell top --> Ramp down --> Dwell bottom->RampUp_Rate->Vtarg_Start
"""
STATE_START= 0
STATE_RAMP= 1
STATE_NEXT_CYCLE=  3
STATE_HALT = 4
STATE_PAUSE = 5

class Cycler:
    def __init__(self, cycle: "CycleProgram", control: "ControlManager"):
        self.cycle = cycle
        self.control = control
        self.state = StateVars()
        self.Dwell_Time = 0
        self.Ramp_Rate = 0.25
        self.NumCycles = 0
        self.MaxCycles = 100
        self.sub_cycle = 0
        self.ElapsedT = 0.0
        self.IsRunning = False
        self.max_subcycles = len(self.cycle.steps)


    def cycle_start(self):
        #self.NumCycles = self.state.NumCycles
        # debug = True
        debug = True
        if debug:
            print("\n===== DEBUG: cycle_start() =====")

            print("Cycler ID:", id(self))
            print("CycleProgram ID:", id(self.cycle))
            print("cycle start enter: StateVars:", vars(self.state))
            print("Steps inside Cycler:")
            for i, s in enumerate(self.cycle.steps):
                print(f"  Step {i}: {s.color}  name={s.name},"
                      f" V={s.target_voltage},"
                      f" ramp={s.ramp_rate}, "
                      f"dwell={s.duration_s}")

            # Show what Cycler is actually using
            print("Values Cycler is ABOUT TO USE:")
            print("  Vtarg =", self.cycle.steps[0].target_voltage)
            print("  ramp  =", self.cycle.steps[0].ramp_rate)
            print("  dwell =", self.cycle.steps[0].duration_s)

        self.sub_cycle = 0
        #step = self.cycle.steps[0]

        step = self.cycle.steps[0]
        print("CYCLE:", 0, step.color, step.name, step.target_voltage, step.ramp_rate, step.duration_s)
        self.state.Name = step.name
        self.state.Color = step.color
        Vtarg = step.target_voltage
        self.state.Start_Voltage = Vtarg
        ramp_rate = step.ramp_rate
        self.state.Start_Ramp_Rate = ramp_rate
        self.state.Start_Dwell_Time = step.duration_s
        self.state.Target_Dwell_Time = step.duration_s
        self.state.Time_Start = time.time()  # s/b a float
        self.ElapsedT = 0
        self.control.start_ramp(Vtarg, ramp_rate)  # write to VTEC driver

        self.state.State_num = STATE_RAMP
        self.IsRunning = True
        print(f"Start: Cycles:{self.NumCycles}")
        #print("DEBUG: cycle start now: StateVars:", vars(self.state))

    def cycle_halt(self):
        print(f"User Halted at:{self.NumCycles} Cycle")
        self.state.State_num = STATE_HALT

    def cycle_pause_tog(self):
        if not self.IsRunning:
            self.IsRunning = True
            #restart timer at last elapsed time
            self.state.Time_Start = time.time() - self.ElapsedT
            print("Un-Pause, restart elapsed time calc")
        else:
            self.IsRunning = False
            print(f"User Paused at:{self.NumCycles} Cycle")


    def get_time_remaining(self) -> float :
        self.ElapsedT = time.time() - self.state.Time_Start
        trem =  self.state.Target_Dwell_Time - self.ElapsedT
        if trem <= 0: trem = 0
        return trem

    def get_cycles(self) -> int:
        #print("Get Cycles", self.NumCycles)
        return self.NumCycles

    def get_subcycle_name(self):
        return self.state.Name

    def get_subcycle_color(self):
        return self.state.Color

    def get_subcycle_number(self):
        return self.sub_cycle

    def cycle_handler(self):
        if not self.IsRunning:
            self.state.Time_Start = time.time() - self.ElapsedT
            return

        if self.state.State_num == STATE_RAMP:
            self.ElapsedT = time.time() - self.state.Time_Start
            if not self.control.ramp_active : # means ramp voltage has been hit
                if self.ElapsedT >= self.state.Target_Dwell_Time:
                    #print("Cycler: RAMP --> NEXT")
                    self.state.State_num = STATE_NEXT_CYCLE
                    self.state.Time_Start = time.time()  # s/b a float
                return

        if self.state.State_num == STATE_NEXT_CYCLE:
            # Load next cycle and decrement cycle counter
            self.sub_cycle +=1
            cycle_inx = self.sub_cycle
            if (self.sub_cycle == self.max_subcycles
                    or self.cycle.steps[cycle_inx].duration_s == 0.0):
#                self.num_subcycles = cycle_inx
                self.sub_cycle = 0
                self.NumCycles += 1
                self.state.NumCycles = self.NumCycles
                #print(f"Cycles:{self.NumCycles}")
                if self.NumCycles == self.MaxCycles:
                    self.state.State_num = STATE_HALT

            # go to start of next cycle
            cycle_inx = self.sub_cycle
            try:
                self.state.Color = self.cycle.steps[cycle_inx].color
                self.state.Name = self.cycle.steps[cycle_inx].name
                self.state.Target_Voltage= self.cycle.steps[cycle_inx].target_voltage
                self.state.Target_Ramp_Rate= self.cycle.steps[cycle_inx].ramp_rate
                self.state.Target_Dwell_Time= self.cycle.steps[cycle_inx].duration_s
                self.state.Time_Start = time.time()  # s/b a float
            except:
                print(f"CYCLER FAILURE:{cycle_inx}")
                self.state.State_num = STATE_HALT
                return
            #GO TO STATE_RAMP if here
            ramp_rate = self.state.Target_Ramp_Rate
            Vtarg = self.state.Target_Voltage
            self.control.start_ramp(Vtarg,ramp_rate) # write to VTEC
            self.state.State_num = STATE_RAMP

        if self.state.State_num == STATE_HALT:
            print("Cycler: HALTED, DEBUG: stop ramp called")
            self.control.stop_ramp()
            self.IsRunning = False
            return

