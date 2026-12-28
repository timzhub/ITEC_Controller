from cmath import nan
from dataclasses import dataclass, field
from typing import List

# ---------------------------------------------------------
# Command definitions (shared by server + client)
# ---------------------------------------------------------
SERVER_IP = "127.0.0.1"   # shared default for all apps
CLIENT_PORT1 = 5001
CLIENT_PORT2 = 5002

@dataclass(frozen=True)
class Command:
    name: str
    description: str = ""
    handler: str | None = None

#----------------------------------------------------------

#----------------------------------------------------------
COMMANDS: List[Command] = [
    Command("START",  "Begin cycle", handler="_cmd_start"),
    Command("STOP",   "Stop cycle",  handler="_cmd_stop"),
    Command("TOGL", "Toggle output", handler="_cmd_toggle"),
    Command("?V",  "Read voltage", handler="_cmd_volt"),
    Command("?I",   "Read current", handler="_cmd_amp"),
    Command("?VS",  "Read last Vset", handler="_cmd_vset"),
    Command("?VIS",   "V,I,Vset", handler="_cmd_vis"),
    Command("?ALL",   "Read All", handler="_cmd_all"),
    Command("?CYCL",  "Cycle.subcycle",handler="_cmd_cycle"),
    Command("?NAME", "Get Name", handler="_cmd_name")
]

# Convenience list for GUI button creation
COMMAND_NAMES = [cmd.name for cmd in COMMANDS]

@dataclass
class StateVars:
    #-------- Configuration -------
    Name : str = "no name assigned"
    Color : str = "red"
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

# use this to auto-assign colors by subcycle index
#RGB = #rrggbb
@dataclass
class ColorConfig:
    colors: List[str] = field(default_factory=lambda: [
        "red", "orange", "#7FFF7F", "#7F7FFF",
        "#FFFF00", "#FF7F7F","cyan","magenta"
    ])

@dataclass
class CycleStep:
    name: str = "no name"
    target_voltage: float = 0.0
    ramp_rate: float = 0.0
    duration_s: float= 0.0  # seconds

@dataclass
class DeviceConfig:
    values: dict = field(default_factory=dict)

#-------------------- cycler data -----------------------------------
#initiators
RAMP= 0.2;    DWELL= 10

@dataclass
class CycleProgram:
    steps: List[CycleStep] = field(default_factory=lambda: [
        CycleStep("Subcycle(1)",    12,  RAMP, DWELL),
        CycleStep("Subcycle(2)", 13,    RAMP, DWELL),
        CycleStep("Subcycle(3)", 14, RAMP, DWELL),
        CycleStep("Subcycle(4)",  15,  RAMP, DWELL),
        CycleStep("Subcycle(5)",   16, RAMP, DWELL),
        CycleStep("Subcycle(6)", 15, RAMP, DWELL),
        CycleStep("Subcycle(7)", 14, RAMP, DWELL),
        CycleStep("Subcycle(8)",   13, RAMP, DWELL),
    ])
    config: DeviceConfig = field(default_factory=DeviceConfig)

