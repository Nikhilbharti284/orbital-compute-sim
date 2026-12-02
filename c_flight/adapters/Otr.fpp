module Payload {
  passive component Otr {
    sync input port schedIn: Svc.Sched
    command recv port cmdIn
    command reg port cmdRegOut
    command resp port cmdResponseOut
    event port eventOut
    text event port textEventOut
    telemetry port tlmOut
    time get port timeGetOut
    param get port prmGetOut
    param set port prmSetOut
    telemetry Mode: U32 id 0
    telemetry Action: U32 id 1
    event ModeChanged(mode: U32) severity activity high id 0 format "Mode {}"
    param RAD_GUARD: U32 default 600 id 0 set opcode 10 save opcode 11
    sync command REARM opcode 12
  }
}
