from dataclasses import dataclass
from datetime import time

@dataclass
class StateVars:
    #-------- Configuration -------
    NumCycles: int = 5
    Dwell_Start_Time: float = 0.0 # seconds
    Vtarg_Start: float = 12.0
    #------- UP --------------------
    Vtarg_Up: float = 14.4
    RampUp_Rate: float = 0.1
    Dwell_Up_Time: float = 10 # seconds
    #------- Down --------------------
    Vtarg_Down: float = 12.0
    RampDown_Rate: float = 0.1
    Dwell_Down_Time: float = 10# seconds
    #-------- Realtime value ---------
    Vset_is: float = 0.0
    State_num_is: int= 0
    Time_Start_is: float = 0.0

