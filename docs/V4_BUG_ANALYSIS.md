# V4 Crash Analysis - Infinite Recursion Bug

## Crash Details

**Type**: Stack Overflow  
**Location**: `replaced_getenv()`  
**Recursion Depth**: 30,840 calls  
**Result**: `EXC_BAD_ACCESS` in stack guard region

```
"recursionInfoArray":[{
  "hottestElided":4,
  "coldestElided":30837,
  "depth":30840,
  "keyFrame":{"symbol":"replaced_getenv","symbolLocation":172}
}]

exception: "KERN_PROTECTION_FAILURE at 0x000000016f72fff0"
vmregioninfo: "Stack Guard 16f72c000-16f730000 [16K] ---/rwx"
```

## Root Cause

### The Bug (V4.0)

```c
static char* (*real_getenv)(const char*) = NULL;

static char* replaced_getenv(const char* name) {
    if (!real_getenv) {
        // BUG: dlsym() internally calls getenv()!
        real_getenv = (char* (*)(const char*))dlsym((void*)-2, "getenv");
    }
    
    if (name) {
        if (strcmp(name, "DYLD_INSERT_LIBRARIES") == 0) {
            return NULL;
        }
    }
    
    return real_getenv(name);
}

DYLD_INTERPOSE(replaced_getenv, getenv)
```

### Why It Crashes

1. **System calls `getenv("SOME_VAR")`**
2. **DYLD_INTERPOSE redirects to `replaced_getenv()`**
3. **`real_getenv` is NULL, so we call `dlsym()`**
4. **`dlsym()` internally needs to check environment variables**
5. **`dlsym()` calls `getenv()`**
6. **DYLD_INTERPOSE redirects AGAIN to `replaced_getenv()`** ← LOOP!
7. **Repeat 30,840 times until stack overflows**

### The Call Chain

```
libsystem_malloc.dylib: malloc_print_configure()
  ↓
  getenv("MallocLogFile")
  ↓
  [INTERPOSE] replaced_getenv()
  ↓
  dlsym() to get real_getenv
  ↓
  dlsym internally: getenv("DYLD_LIBRARY_PATH")
  ↓
  [INTERPOSE] replaced_getenv() ← RECURSION!
  ↓
  dlsym() again...
  ↓
  [INTERPOSE] replaced_getenv() ← DEEPER!
  ↓
  ... 30,840 times ...
  ↓
  Stack overflow → CRASH
```

## The Fix (V4.1)

### Correct Implementation

```c
// Declare original functions as extern
// DYLD_INTERPOSE will automatically link them to real implementations
extern uint32_t real_dyld_image_count(void);
extern const char* real_dyld_get_image_name(uint32_t);
extern char* real_getenv(const char*);

static char* replaced_getenv(const char* name) {
    if (!name) {
        return real_getenv(name);  // Safe - no dlsym call!
    }
    
    // Block detection
    if (strcmp(name, "DYLD_INSERT_LIBRARIES") == 0 ||
        strcmp(name, "DYLD_LIBRARY_PATH") == 0 ||
        strcmp(name, "DYLD_FRAMEWORK_PATH") == 0) {
        return NULL;
    }
    
    return real_getenv(name);  // Safe - points to original getenv
}

DYLD_INTERPOSE(replaced_getenv, getenv)
```

### How DYLD_INTERPOSE Works

When you use `DYLD_INTERPOSE(replaced_getenv, getenv)`, dyld:

1. **At link time**: Sees you have an `extern` declaration for `real_getenv`
2. **Resolves it**: Points `real_getenv` to the **original** `getenv` implementation
3. **Redirects calls**: All `getenv()` calls now go to `replaced_getenv`
4. **No recursion**: `real_getenv` calls the TRUE system `getenv`, not our replacement

### The Magic of `extern`

```c
// This tells the linker: "real_getenv exists, resolve it at load time"
extern char* real_getenv(const char*);

// DYLD_INTERPOSE creates:
// { .replacement = &replaced_getenv, .replacee = &getenv }

// Dyld sees this and:
// 1. Points real_getenv → original getenv (from libsystem_c.dylib)
// 2. Redirects getenv() calls → replaced_getenv
```

**Result**: No dlsym needed, no recursion possible!

## Key Lessons

### ❌ Don't Do This

```c
static void* (*original)(void) = NULL;

void* replacement(void) {
    if (!original) {
        // DANGEROUS: What if dlsym calls the function we're replacing?
        original = dlsym(RTLD_DEFAULT, "original");
    }
    return original();
}
```

### ✅ Do This Instead

```c
// Let dyld resolve it automatically
extern void* original(void);

void* replacement(void) {
    // Safe: original points to real implementation, no dlsym
    return original();
}
```

## Testing V4.1

Expected behavior:
1. ✅ No stack overflow (recursion eliminated)
2. ✅ No ObjC crashes (interpose runs before ObjC init)
3. ❓ Detection status (depends on what else rosauthhook checks)

If still detected after V4.1, rosauthhook is using OTHER methods beyond:
- `_dyld_image_count()` - Now blocked ✅
- `_dyld_get_image_name()` - Now blocked ✅
- `getenv("DYLD_INSERT_LIBRARIES")` - Now blocked ✅

Possible additional detection vectors:
- Direct syscalls: `proc_pidinfo()`, `task_info()`
- Memory scanning for dylib signatures
- File timestamp checks
- Network validation

## Stack Trace Analysis

```
Thread 0 Crashed (30,860 frames):
0   RosRyoBypass.dylib    replaced_getenv + 12
1   RosRyoBypass.dylib    replaced_getenv + 172  ← Calling dlsym
2   RosRyoBypass.dylib    replaced_getenv + 172  ← Recursion
3   RosRyoBypass.dylib    replaced_getenv + 172  ← Recursion
... 30,837 more frames ...
30858 libsystem_malloc      malloc_print_configure + 28
30859 libsystem_malloc      __malloc_init + 1816
30860 dyld                  start + 6396
```

The first caller was `malloc_print_configure()` checking for `MallocLogFile` environment variable during system initialization.

## Prevention

When using `DYLD_INTERPOSE`:
1. **Never call `dlsym()` in your replacement function**
2. **Use `extern` declarations for original functions**
3. **Let dyld resolve symbols automatically**
4. **Test early initialization functions** (malloc, getenv, dlopen)
5. **Watch for recursive dependencies** (what does your replacement call?)

## References

- [dyld source: interposing.h](https://opensource.apple.com/source/dyld/)
- [Apple TN2206: Mac OS X Debugging Magic](https://developer.apple.com/library/archive/technotes/tn2206/)
- Stack guard region: 16KB protected page below stack to catch overflows
