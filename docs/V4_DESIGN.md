# V4 Design: DYLD_INTERPOSE Approach

## Why V1-V3 Failed

All previous versions crashed with `_objc_fatal` during ObjC runtime initialization:

```
symbol: _objc_fatal(char const*, ...)
symbol: map_images_nolock, symbolLocation: 7976
termination: {namespace: OBJC, flags: 646, code: 1}
```

**Root Cause**: fishhook's `rebind_symbols()` calls `_dyld_register_func_for_add_image()` which triggers ObjC notifications before the runtime is fully initialized.

**Timeline of Failure**:
1. Our dylib loads
2. Constructor runs `rebind_symbols()`
3. fishhook calls `_dyld_register_func_for_add_image()`
4. This triggers ObjC image mapping callbacks
5. ObjC runtime isn't ready yet → `_objc_fatal()` → CRASH

## V4 Solution: DYLD_INTERPOSE

Instead of runtime hooking with fishhook, we use **dyld's built-in interposing mechanism**.

### How DYLD_INTERPOSE Works

1. **Compile Time**: Creates entries in `__DATA,__interpose` section
2. **Load Time**: dyld reads this section and replaces function pointers
3. **Before Constructors**: All replacements happen BEFORE any `__attribute__((constructor))` runs
4. **No Runtime Hooking**: No calls to `_dyld_register_func_for_add_image()` or other dangerous APIs

### Code Structure

```c
// Define replacement functions
static uint32_t replaced_dyld_image_count(void) { ... }
static const char* replaced_dyld_get_image_name(uint32_t index) { ... }

// Register them with dyld (compile-time only)
DYLD_INTERPOSE(replaced_dyld_image_count, _dyld_image_count)
DYLD_INTERPOSE(replaced_dyld_get_image_name, _dyld_get_image_name)
```

### Key Differences from Fishhook

| Aspect | Fishhook (V1-V3) | DYLD_INTERPOSE (V4) |
|--------|------------------|---------------------|
| **When Applied** | Runtime (during constructor) | Link time (by dyld before constructors) |
| **Method** | PLT/GOT patching via `rebind_symbols()` | Section-based function replacement |
| **ObjC Safe?** | ❌ Crashes during early init | ✅ Runs before ObjC initialization |
| **Requires Code** | fishhook.c (500+ lines) | Built-in macro (10 lines) |
| **Performance** | Slower (iterates Mach-O headers) | Faster (dyld native) |

## What Gets Hidden

V4 hides our dylib from these detection methods:

1. **`_dyld_image_count()`** - Returns count - 1 (excluding our dylib)
2. **`_dyld_get_image_name()`** - Skips our dylib when enumerating
3. **`getenv()`** - Returns NULL for `DYLD_INSERT_LIBRARIES` and similar

## Testing Strategy

1. **Verify No Crash**: App should start without `_objc_fatal` crash
2. **Check Detection**: Monitor if rosauthhook still triggers "files could not be prepared"
3. **If Still Detected**: rosauthhook may be using different detection methods:
   - Direct syscalls (`proc_pidinfo`, `task_info`)
   - Memory scanning for dylib signatures
   - File timestamp checks
   - Network-based validation

## Next Steps If V4 Still Detected

If rosauthhook STILL detects our dylib despite hiding from dyld enumeration:

1. **Analyze rosauthhook.dylib further**: Find what OTHER detection methods it uses
2. **Hook syscalls**: Block `proc_pidinfo`, `task_info`, etc.
3. **Memory protection**: Use anti-scanning techniques
4. **Different injection**: Try Frida gadget or substrate instead of DYLD_INSERT_LIBRARIES

## Build Instructions

```bash
# On macOS with Xcode
cd src
make

# Output: RosRyoBypass.dylib
```

## Injection

Same as V1-V3:
```bash
python tools/inject_bypass.py input.ipa output.ipa
```

The dylib will be automatically loaded via Info.plist modification.
