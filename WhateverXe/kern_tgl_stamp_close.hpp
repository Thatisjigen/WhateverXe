// Stamps a GPU recovery leaves behind. The work on an engine that was not reset can stay behind for good: it waits on a
// semaphore for work the reset dropped, or it never reached the ring. IOAccel's progress check compares the value last
// submitted on a stamp and sees nothing; IOAccelEventMachineFast2::finishStamp waits for the value last handed out (event
// machine +0xFC + 24*index), one second at a time, and restarts the channel after each wait that times out.
// finishAllStamps does that for every stamp at a sleep, at a mode change and when a framebuffer powers off: the first
// panel power-off after such a recovery waits for good and restarts the channel while the displays power off.
// At the end of each recovery the driver keeps the stamps behind their last handed-out value, with the value each had
// reached. Before finishAllStamps, at least QuietNs after that recovery, a stamp that was behind then and has not moved
// since is raised to its last handed-out value (TGLRecovery::completeStamp, never beyond it), as the sweep does for the
// ring's own table. Work queued behind it on the same stamp cannot run either and is closed with it. A stamp that has
// moved since the recovery is live work and is left to finishAllStamps.
#pragma once
#include <stdint.h>
namespace StampClose {
constexpr uint64_t QuietNs=5000000000ULL;
constexpr bool frozen(bool behindAtRecovery,uint32_t liveAtRecovery,uint32_t live,uint32_t handedOut) {
 return behindAtRecovery && live==liveAtRecovery && static_cast<int32_t>(handedOut-live)>0;
}
}
