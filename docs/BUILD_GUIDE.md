# ROS RYO Runtime Bypass - Build Instructions

## What This Does
- **NO file modifications** to original dylibs
- Injects a runtime hook that disables detection AFTER validation passes
- Blocks artifact file checks, ban API calls, and cleans telemetry

## Files
- `RosRyoBypass.m` - Runtime bypass code (Objective-C)
- `Makefile` - Build script for macOS/Xcode
- `inject_bypass.py` - Python script to inject dylib into IPA

## Build Steps (macOS with Xcode)

### 1. Compile the dylib
```bash
# On macOS or GitHub Actions with Xcode
cd /path/to/RosRyo
make

# Output: RosRyoBypass.dylib
```

### 2. Inject into original IPA
```bash
python3 inject_bypass.py \
    Original_Ipa/ROS-RYO-2.0.1-FIXED-IP.ipa \
    RosRyoBypass.dylib \
    ROS-RYO-2.0.1-RUNTIME-BYPASS.ipa
```

### 3. Sign and install
```bash
# Use your preferred signing tool (Sideloadly, AltStore, etc)
# Sign ROS-RYO-2.0.1-RUNTIME-BYPASS.ipa with your cert
# Install to device
```

## GitHub Actions Workflow (optional)

Create `.github/workflows/build.yml`:

```yaml
name: Build RosRyoBypass

on: [push, workflow_dispatch]

jobs:
  build:
    runs-on: macos-latest
    
    steps:
    - uses: actions/checkout@v3
    
    - name: Build dylib
      run: make
    
    - name: Upload artifact
      uses: actions/upload-artifact@v3
      with:
        name: RosRyoBypass.dylib
        path: RosRyoBypass.dylib
```

## What Gets Hooked
1. `NSFileManager.fileExistsAtPath:` - Hides detection artifacts
2. `NSURLSessionTask.resume` - Blocks ban API calls
3. `NSMutableURLRequest.setValue:forHTTPHeaderField:` - Cleans telemetry headers

## Advantages
- Original dylibs stay clean → passes file integrity checks
- Hooks install AFTER validation → no "files could not be prepared" error
- Runtime only → can be toggled/updated without rebuilding game files
