from dataclasses import dataclass, field
from typing import List

@dataclass
class StateVars:
    #-------- Configuration -------
    Name : str = "no name assigned"
    Target_Voltage: float = 10.0
    Target_Ramp_Rate: float = 0.1
    Target_Dwell_Time: float = 10 # seconds
    #-------- Realtime value ---------
    NumCycles: int = 0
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
START_V= 12.7;  START_RAMP= 0.1;    START_DWELL= 60
TOP_V= 14.8;    TOP_RAMP= 0.05;      TOP_DWELL= 120
BOTTOM_V= 13.0; BOTTOM_RAMP= 0.1;   BOTTOM_DWELL= 60
END_V= 10.8;    END_RAMP= 0.05;      END_DWELL= 120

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
        CycleStep("Start", START_V,  START_RAMP, START_DWELL),
        CycleStep("Top",   TOP_V,    TOP_RAMP, TOP_DWELL),
        CycleStep("Bottom",BOTTOM_V, BOTTOM_RAMP, BOTTOM_DWELL),
        CycleStep("End",   END_V,  END_RAMP, END_DWELL),
    ])
#"""