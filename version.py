REVISION = "REV(1.4.1)"
#1.1.1 improved poll worker to handle errors
#1.2.0 added JSON load of cycles
#1.2.4 not threaded
#1.2.6 crash recovery fix on _query failure
#1.2.8 added server-port interface w/external enable
#1.2.9 cycle stopper and messages updated
#1.3.0 Json file load visible on gui (working and tested as non server at this point)
#1.3.1 fixed start/stop cycler
#1.3.2-3 fixed start/stop cycler
#1.4.0-1 added client/server functions
class Version:
    revision: str = REVISION