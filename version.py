REVISION = "REV(1.10.2)"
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
#1.5.0 added color selection, new JSON files format
#1.6.0 added suggested configuration to JSON with popup on gui
#1.7.1 added gui client, shortened server/client network information xfer
#1.7.2 updatable name fields
#1.7.5 fixed server i/f and colors
#1.8.2 autocoloring and saved colors in json file + PAUSe feature
#1.9.0 logging added
#1.10.0 Started using Claude Code Here, added simulator
#1.10.1 added OUTPUT IS OFF warning while a cycle runs
#1.10.2 added live Vset readback to the realtime display
class Version:
    revision: str = REVISION