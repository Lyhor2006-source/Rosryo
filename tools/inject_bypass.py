#!/usr/bin/env python3
"""
Inject RosRyoBypass.dylib into IPA
Usage: python inject_bypass.py <original.ipa> <bypass.dylib> <output.ipa>
"""

import sys
import zipfile
import os
import shutil
import struct
from pathlib import Path

def modify_macho_load_commands(binary_path, new_dylib_name):
    """Add LC_LOAD_DYLIB command to main binary"""
    with open(binary_path, 'rb') as f:
        data = bytearray(f.read())
    
    magic = struct.unpack('<I', data[0:4])[0]
    if magic != 0xFEEDFACF:
        print(f"Not a 64-bit mach-o: {binary_path}")
        return False
    
    ncmds = struct.unpack('<I', data[16:20])[0]
    sizeofcmds = struct.unpack('<I', data[20:24])[0]
    
    # Build LC_LOAD_DYLIB command
    dylib_path = f"@executable_path/{new_dylib_name}"
    dylib_path_padded = dylib_path.encode('utf-8') + b'\x00'
    # Pad to 8-byte alignment
    while len(dylib_path_padded) % 8 != 0:
        dylib_path_padded += b'\x00'
    
    # LC_LOAD_DYLIB = 0x0C
    cmd_size = 24 + len(dylib_path_padded)  # sizeof(dylib_command) + path
    
    load_cmd = struct.pack('<I', 0x0C)  # cmd
    load_cmd += struct.pack('<I', cmd_size)  # cmdsize
    load_cmd += struct.pack('<I', 24)  # name offset
    load_cmd += struct.pack('<I', 0)   # timestamp
    load_cmd += struct.pack('<I', 0)   # current version
    load_cmd += struct.pack('<I', 0)   # compatibility version
    load_cmd += dylib_path_padded
    
    # Insert after mach header (at offset 32)
    data = data[:32] + load_cmd + data[32:]
    
    # Update ncmds and sizeofcmds
    struct.pack_into('<I', data, 16, ncmds + 1)
    struct.pack_into('<I', data, 20, sizeofcmds + cmd_size)
    
    with open(binary_path, 'wb') as f:
        f.write(data)
    
    print(f"Injected load command for {new_dylib_name}")
    return True

def inject_dylib(ipa_path, dylib_path, output_path):
    """Inject dylib into IPA"""
    print(f"Extracting {ipa_path}...")
    temp_dir = Path("temp_ipa_extract")
    if temp_dir.exists():
        shutil.rmtree(temp_dir)
    temp_dir.mkdir()
    
    with zipfile.ZipFile(ipa_path, 'r') as zip_ref:
        zip_ref.extractall(temp_dir)
    
    # Find app bundle
    payload_dir = temp_dir / "Payload"
    app_dirs = list(payload_dir.glob("*.app"))
    if not app_dirs:
        print("No .app bundle found in IPA")
        return False
    
    app_dir = app_dirs[0]
    print(f"Found app bundle: {app_dir.name}")
    
    # Copy dylib into app
    dylib_name = Path(dylib_path).name
    dest_dylib = app_dir / dylib_name
    shutil.copy(dylib_path, dest_dylib)
    print(f"Copied {dylib_name} to app bundle")
    
    # Modify main binary to load dylib
    main_binary = app_dir / app_dir.stem
    if not main_binary.exists():
        # Try "client" as binary name
        main_binary = app_dir / "client"
    
    if main_binary.exists():
        print(f"Patching main binary: {main_binary.name}")
        modify_macho_load_commands(str(main_binary), dylib_name)
    else:
        print("Warning: Could not find main binary to patch")
    
    # Repack IPA
    print(f"Building {output_path}...")
    with zipfile.ZipFile(output_path, 'w', zipfile.ZIP_DEFLATED) as zip_out:
        for root, dirs, files in os.walk(temp_dir):
            for file in files:
                file_path = Path(root) / file
                arcname = file_path.relative_to(temp_dir)
                zip_out.write(file_path, arcname)
    
    # Cleanup
    shutil.rmtree(temp_dir)
    
    print(f"Done! Output: {output_path}")
    return True

if __name__ == "__main__":
    if len(sys.argv) != 4:
        print("Usage: python inject_bypass.py <original.ipa> <bypass.dylib> <output.ipa>")
        sys.exit(1)
    
    ipa_path = sys.argv[1]
    dylib_path = sys.argv[2]
    output_path = sys.argv[3]
    
    if not Path(ipa_path).exists():
        print(f"IPA not found: {ipa_path}")
        sys.exit(1)
    
    if not Path(dylib_path).exists():
        print(f"Dylib not found: {dylib_path}")
        sys.exit(1)
    
    inject_dylib(ipa_path, dylib_path, output_path)
