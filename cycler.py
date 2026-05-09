import time

#import control
#from control import ControlManager
#from dataclasses import dataclass
from data_classes import StateVars
import time

"""
------------------ CYCLE STATE MACHINE CONTROLLER-----------------------------
called from control?
get_state(self)
    Dwell Start --> Ramp up --> Dwell top --> Ramp down --> Dwell bottom->RampUp_Rate->Vtarg_Start
"""
STATE_START = 0
STATE_RAMP_UP = 1
STATE_RAMP_DOWN = 2

class Cycler:
    def __init__(self, control: "ControlManager", state: "StateVars"):
        self.control = control
        self.state = state
        self.state.State_num = STATE_START
        self.Dwell_Time = 0
        self.Vtarg = 12.0
        self.NumCycles = 0
        self.ElapsedT = 0.0

    def cycle_start(self):
        self.NumCycles = self.state.NumCycles
        self.state.State_num = STATE_START
        self.state.Vset_is = self.state.Vtarg_Start
        self.Dwell_Time = self.state.Dwell_Start_Time
        self.control.set_voltage( self.state.Vset_is)
        self.state.Time_Start = time.time() # s/b a float

    def cycle_handler(self):

        self.ElapsedT = time.time() - self.state.Time_Start_is

        if self.state.State_num == STATE_START:
            if self.ElapsedT >= self.Dwell_Time:
                self.state.State_num = STATE_RAMP_UP
                VTarg = self.state.Vtarg_Up
                self.state.Vset_is = VTarg # TODO may not need this
                self.control.ramp_rate = self.state.RampUp_Rate
                self.control.start_ramp(VTarg) # write to VTEC
            return

        if self.state.State_num == STATE_RAMP_UP:
            if not self.control.ramp_active : # means ramp voltage has been hit
                if self.ElapsedT >= self.Dwell_Time:
                    self.state.State_num = STATE_RAMP_DOWN
                    self.Dwell_Time = self.state.Dwell_Down_Time
                    VTarg = self.state.Vtarg_Down
                    self.state.Vset_is = VTarg # TODO may not need this
                    self.control.ramp_rate = self.state.RampDown_Rate
                    self.control.start_ramp(VTarg) # write to VTEC
                    self.state.Time_Start = time.time()  # s/b a float
            return

        if self.state.State_num == STATE_RAMP_DOWN:
            if not self.control.ramp_active:  # means ramp voltage has been hit
                if self.ElapsedT >= self.Dwell_Time:
                    self.state.State_num = STATE_START
                    self.Dwell_Time = self.state.Dwell_Start_Time
                    VTarg = self.state.Vtarg_Start
                    self.state.Vset_is = VTarg # TODO may not need this
                    self.control.ramp_rate = self.state.RampUp_Rate
                    self.control.start_ramp(VTarg) # write to VTEC
                    self.state.Time_Start = time.time()  # s/b a float
            return

