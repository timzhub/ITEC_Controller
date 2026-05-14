import time
from itertools import cycle

#import control
#from control import ControlManager
#from dataclasses import dataclass
from data_classes import StateVars, CycleProgram
import time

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

class Cycler:
    def __init__(self, cycle: "CycleProgram", control: "ControlManager", state: "StateVars"):
        self.cycle = cycle
        self.control = control
        self.state = state # <-- shared, not private
        self.Dwell_Time = 0
        self.Ramp_Rate = 0.25
        self.NumCycles = 0
        self.MaxCycles = 100
        self.sub_cycle = 0
        self.ElapsedT = 0.0
        self.IsRunning = False

    def cycle_start(self):
        #self.NumCycles = self.state.NumCycles
        # debug = True
        debug = False
        if debug:
            print("\n===== DEBUG: cycle_start() =====")

            print("Cycler ID:", id(self))
            print("CycleProgram ID:", id(self.cycle))
            print("StateVars:", vars(self.state))
            print("Steps inside Cycler:")
            for i, s in enumerate(self.cycle.steps):
                print(f"  Step {i}: name={s.name},"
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
        print("CYCLE:", 0, step.name, step.target_voltage, step.ramp_rate, step.duration_s)
        self.state.Name = self.cycle.steps[0].name
        self.state.Start_Voltage = self.cycle.steps[0].target_voltage
        self.state.Start_Ramp_Rate = self.cycle.steps[0].ramp_rate
        self.state.Start_Dwell_Time = self.cycle.steps[0].duration_s

        Vtarg = self.cycle.steps[0].target_voltage
        #Vtarg = self.state.Start_Voltage
        print(f"Setting target at cycle start to {Vtarg}")
        ramp_rate = self.cycle.steps[0].ramp_rate
        self.control.start_ramp(Vtarg, ramp_rate)  # write to VTEC driver
        self.state.Time_Start = time.time()  # s/b a float
        self.ElapsedT = 0
        self.state.State_num = STATE_RAMP
        self.IsRunning = True
        print(f"Start: Cycles:{self.NumCycles}")
        #print("START cycler id:", id(self))

    def cycle_halt(self):
        print(f"User Halted at:{self.NumCycles} Cycle")
        self.state.State_num = STATE_HALT

    def get_time_remaining(self) -> float :
        trem =  self.state.Target_Dwell_Time - self.ElapsedT
        if trem <= 0: trem = 0
        return trem

    def get_cycles(self) -> int:
        #print("Get Cycles", self.NumCycles)
        return self.NumCycles

    def get_subcycle_name(self):
        name = self.state.Name
        return name
    def get_subcycle_number(self):
        return self.sub_cycle

    def cycle_handler(self):
        if not self.IsRunning:
            return
        self.ElapsedT = time.time() - self.state.Time_Start
#        print(f"Et: {self.ElapsedT} of {self.state.Target_Dwell_Time}")
#        Vtarg = self.state.Target_Voltage
#        print(f"Vtarg={self.state.Target_Voltage} Vset:{Vtarg}")

        if self.state.State_num == STATE_RAMP:
            if not self.control.ramp_active : # means ramp voltage has been hit
                if self.ElapsedT >= self.state.Target_Dwell_Time:
                    #print("Cycler: RAMP --> NEXT")
                    self.state.State_num = STATE_NEXT_CYCLE
                    self.state.Time_Start = time.time()  # s/b a float
            return

        if self.state.State_num == STATE_NEXT_CYCLE:
            # Load next cycle and decrement cycle counter
            self.sub_cycle +=1
            if self.sub_cycle == 4:
                self.sub_cycle = 0
                self.NumCycles += 1
                self.state.NumCycles = self.NumCycles
                #print(f"Cycles:{self.NumCycles}")
                if self.NumCycles == self.MaxCycles:
                    self.state.State_num = STATE_HALT
                    return
            #else...
            cycle_inx = self.sub_cycle
           # print(f"Cycle: Next sub cycle:{cycle_inx}")
            # go to start of next cycle
            self.state.State_num = STATE_RAMP
            try:
                self.state.Name = self.cycle.steps[cycle_inx].name
                self.state.Target_Voltage= self.cycle.steps[cycle_inx].target_voltage
                self.state.Target_Ramp_Rate= self.cycle.steps[cycle_inx].ramp_rate
                self.state.Target_Dwell_Time= self.cycle.steps[cycle_inx].duration_s
                self.state.Time_Start = time.time()  # s/b a float
            except:
                print(f"CYCLER FAILURE:{cycle_inx}")
                self.state.State_num = STATE_HALT
                return
            ramp_rate = self.state.Target_Ramp_Rate
            Vtarg = self.state.Target_Voltage
            self.control.start_ramp(Vtarg,ramp_rate) # write to VTEC

        if self.state.State_num == STATE_HALT:
            print("Cycler: HALTED")
            self.IsRunning = False
            return
