# ROS RYO Anticheat Analysis

## Overview
ROS RYO uses a 3-layer anticheat system built into dylibs that validate files, monitor runtime behavior, and report telemetry to the server.

---

## Layer 1: File Integrity Validation (rosauthhook.dylib)

**Location**: `rosauthhook.dylib` (403KB)  
**Runs**: At app launch, in Objective-C `+load` methods (before constructors)

### What It Does
1. Computes SHA256 hashes of all game dylibs (session_guard, ui_cache, rosauthcore, main binary)
2. Compares computed hashes against expected values
3. If ANY file is modified, shows error: **"The game files could not be prepared. Reopen the app to retry."**
4. Blocks app launch completely

### Detection Method
- Uses `CC_SHA256` from CommonCrypto framework
- Reads dylib files directly via `fopen`/`stat`
- Validation happens in `buildLaunch` function at offset ~0x4750

### Key Strings Found
- `"The game files could not be prepared. Reopen the app to retry."`
- `"Game files unavailable"`
- `RosLoginVC` class handles validation UI
- Error shown via `UIAlertController`

### Why It's Hard to Bypass
- Runs in `+load` methods which execute BEFORE any injection hooks can install
- No way to intercept validation from outside — it checks files before runtime hooks exist
- Even modifying rosauthhook itself triggers the check (recursive validation)

---

## Layer 2: In-Match Scanner (session_guard.dylib)

**Location**: `session_guard.dylib` (58KB)  
**Runs**: 5 seconds after entering a match

### What It Scans For

#### 1. Artifact Files
Checks if these files exist in app sandbox:
- `ros_cred.txt` - credentials from previous tools
- `ros_auth.txt` - auth tokens
- `ros_token.txt` - session tokens
- `pyerr.log` - Python injection traces
- `rosrecv.log` - network packet logs
- `app.session-privacy` - session state file

#### 2. Overlay Frameworks
Detects UI injection:
- `RyomenXOverlay` - cheat menu overlay
- `CaptureTextField` - input capture
- `CaptureContainer` - view capture
- `CAMetalLayer` hooks - rendering hijacks
- `MTKView` hooks - Metal view inspection

#### 3. Runtime State
- `systemUptime` - detects sandbox escape (uptime doesn't match device uptime)
- `connectedScenes` - checks for injected windows
- `UIApplication.windows` - counts windows (cheat menus add extras)

### Detection Flow
1. Constructor at offset 0x4000 runs when match starts
2. Registers for `NSNotificationCenter` with name `"ros_session"`
3. When match initializes, scanner callback executes
4. If ANY artifact found, sends ban signal to server
5. Server responds with: **"Activate your account before playing"** (ban message)

### Constructor Details
- Entry: `0x4000` (file offset)
- Registered in `__mod_init_func` at `0x8518`
- Single constructor pointer

---

## Layer 3: Telemetry Reporting (ui_cache.dylib + rosauthhook.dylib)

**Location**: `ui_cache.dylib` (99KB), network hooks in `rosauthhook.dylib`

### What Gets Reported

#### Endpoints
- `/api/game/pulse/finish` - sent every 2s during match
- `/api/game/frame-finish` - sent every frame render
- `/api/game/launch-trace` - sent at app launch

#### Telemetry Payload (JSON)
```json
{
  "extraImages": [...],  // Loaded dylib list with hashes
  "images": [
    {
      "name": "ui_cache.dylib",
      "text": "d5760a69..."  // SHA256 of __TEXT section
    }
  ],
  "windows": [...],  // UI window count/properties
  "lines": [...]     // Log entries
}
```

#### HTTP Headers
- `X-ROS-Check`: Format `1.<dyld>.<dev>.<HK_hash>.<rosauthhook_hash>.<client_hash>.<Assets_hash>`
- `X-ROS-HWID`: Device hardware ID

### How Telemetry Detects Cheats
- Server-side analysis of `extraImages` — looks for unexpected dylibs
- `text` hash comparison — detects modified code sections
- `windows` count — detects overlay injections
- Timeline analysis — impossible player actions flagged

---

## Layer 4: Network-Level Detection (rosauthcore.dylib)

**Location**: `rosauthcore.dylib` (281KB)  
**Runs**: Continuously during gameplay

### Hooks Installed
- `sendto` / `recvfrom` - intercepts all network packets
- `ntLogin` - tracks login flow
- `ntCheckOrder` - monitors in-app purchases

### What It Monitors
- Packet timing anomalies (too fast = bot)
- Login token manipulation
- Purchase verification bypasses

### Key Strings
- `"[rosauthhook] sendto + recvfrom rebound"`
- `"[session] credential accepted"`
- `"[rosauthhook] pay intercepted"`

---

## Detection Timeline

### App Launch (0-2s)
1. `rosauthhook.dylib` loads first
2. `+load` methods run → file integrity check
3. If modified files detected → **BLOCK LAUNCH** with error
4. If pass → continue to main menu

### Match Start (0s)
5. `session_guard.dylib` constructor executes
6. Registers for `ros_session` notification
7. Network telemetry starts (`ui_cache` hooks `NSJSONSerialization`)

### In-Match (5s mark)
8. `session_guard` scanner callback triggers
9. Scans for artifacts, overlays, runtime anomalies
10. If detected → ban signal sent
11. Server kicks player: **"Activate your account before playing"**

### Continuous (every 2s)
12. `ui_cache` sends `/api/game/pulse/finish` with telemetry
13. Server analyzes dylib hashes, window counts, behavior patterns
14. Delayed bans issued if anomalies detected

---

## Why Traditional Patching Fails

### Problem 1: Validation Runs Too Early
- Patching dylibs → changes file hash
- `rosauthhook` checks hashes in `+load` before we can hook
- No way to intercept from outside

### Problem 2: Recursive Validation
- If we patch `rosauthhook` to skip validation → it validates itself first
- Chicken-and-egg problem

### Problem 3: Constructor Timing
- Killing constructors via `__mod_init_func` → validation already ran in `+load`
- `+load` runs before `__mod_init_func`

---

## Bypass Strategy: Runtime Injection

### Why It Works
1. Keep ALL original dylibs untouched → passes file integrity check
2. Inject NEW dylib (`RosRyoBypass.dylib`) that isn't validated
3. Our dylib hooks at runtime AFTER validation passes
4. Blocks detection without modifying game files

### What Our Bypass Does
- Hooks `NSFileManager.fileExistsAtPath:` → hides artifact files
- Hooks `NSURLSessionTask.resume` → blocks ban API calls
- Hooks `setValue:forHTTPHeaderField:` → cleans telemetry headers
- Runs in `+load` but AFTER rosauthhook validates (load order: game dylibs first, injected dylibs second)

---

## Technical Details

### Mach-O Structure
All anticheat dylibs are 64-bit ARM64 mach-o binaries:
- Magic: `0xFEEDFACF`
- Load commands start at offset `0x20` (32 bytes)
- `__TEXT.__text` contains executable code
- `__DATA.__mod_init_func` contains constructor pointers
- `__TEXT.__cstring` contains error strings

### Key Offsets (session_guard.dylib)
- Constructor pointer: `0x8518` → points to `0x4000`
- Entry function: `0x4000` (first instruction in `__text`)
- Error string "ros_session": `0x5ae4`

### Key Offsets (rosauthhook.dylib)
- 15 constructors at: `0x464b8`
- Error string "could not be prepared": `0x379dc`
- Validation functions at: `0x4750`, `0x491c`
- `__text` section: `0x4000` to `0x31b70`

---

## Summary

| Layer | Component | Detection Method | Timing | Bypass Difficulty |
|-------|-----------|------------------|--------|-------------------|
| File Integrity | rosauthhook | SHA256 hash check | Launch (0s) | **HARD** - Runs before hooks |
| In-Match Scanner | session_guard | File + UI scanning | Match start + 5s | Medium - Can hook runtime |
| Telemetry | ui_cache | JSON reports to server | Every 2s | Easy - Hook JSON serialization |
| Network | rosauthcore | Packet interception | Continuous | Medium - Hook network calls |

The **primary challenge** is Layer 1 (file integrity) which blocks all file-based bypasses. The only viable solution is runtime injection with clean files.
