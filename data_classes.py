from dataclasses import dataclass, field
from typing import List

@dataclass
class StateVars:
    #-------- Configuration -------
    NumCycles: int = 5
    Target_Voltage: float = 10.0
    Target_Ramp_Rate: float = 0.1
    Target_Dwell_Time: float = 10 # seconds
    #-------- Realtime value ---------
 #   Vset_is: float = 0.0
    State_num: int= 0
    Time_Start: float = 0.0

@dataclass
class ConfigLimits:
    v_min: float | None = None
    v_max: float | None = None
    i_min: float | None = None
    i_max: float | None = None

@dataclass
class ConfigData:
    limits: ConfigLimits = field(default_factory=ConfigLimits)

#-------------------- cycler data -----------------------------------
#initiators
RATE_RAMP = 0.1 # V/s
SECS_DWELL = 30 # seconds
V_START = 13.2
V_TOP = 14.4
V_BOTTOM = 12.0
V_END = 13.2

@dataclass
class CycleStep:
    name: str = ""
    target_voltage: float = 0.0
    ramp_rate: float = 0.0
    duration_s: float = 0.0   # seconds

#"""
@dataclass
class CycleProgram:
    steps: List[CycleStep] = field(default_factory=lambda: [
        CycleStep("Start", V_START,  RATE_RAMP, SECS_DWELL),
        CycleStep("Top",   V_TOP,    RATE_RAMP, SECS_DWELL),
        CycleStep("Bottom",V_BOTTOM, RATE_RAMP, SECS_DWELL),
        CycleStep("End",   V_START,  RATE_RAMP, SECS_DWELL),
    ])
#"""