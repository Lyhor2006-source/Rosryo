# ROS RYO Runtime Bypass

**A runtime anticheat bypass for ROS RYO Mobile that works without modifying game files.**

[![Build Status](https://img.shields.io/github/actions/workflow/status/Lyhor2006-source/Rosryo/build.yml?branch=main)](https://github.com/Lyhor2006-source/Rosryo/actions)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-iOS%2014%2B-lightgrey.svg)](https://www.apple.com/ios)

---

## ⚠️ Disclaimer

This project is for **educational purposes only**. Using cheats or bypasses in online games violates terms of service and can result in permanent bans. Use at your own risk.

---

## 🎯 Features

- ✅ **Zero File Modifications** - Original game dylibs stay untouched
- ✅ **Runtime Injection** - Hooks install after integrity checks pass
- ✅ **Multi-Layer Protection** - Blocks file scanning, telemetry, and ban APIs
- ✅ **Easy Integration** - Single dylib injection into clean IPA

### What Gets Bypassed

| Layer | Method | Status |
|-------|--------|--------|
| File Integrity Check | Avoided (clean files) | ✅ |
| In-Match Scanner | Hooked at runtime | ✅ |
| Telemetry Reporting | Headers cleaned | ✅ |
| Ban API Calls | Blocked | ✅ |

---

## 📋 Requirements

### Build Requirements (macOS)
- macOS 10.15+
- Xcode 12.0+
- Command Line Tools

### Runtime Requirements (iOS)
- iOS 14.0+
- Non-jailbroken device supported
- Signing certificate (free or paid Apple Developer)

---

## 🚀 Quick Start

### 1. Build the Bypass Dylib

**On macOS:**
```bash
cd src
make
```

**Or use GitHub Actions:**
- Fork this repo
- Go to Actions tab
- Run "Build RosRyoBypass" workflow
- Download `RosRyoBypass.dylib` artifact

### 2. Inject into IPA

```bash
cd tools
python3 inject_bypass.py \
    /path/to/original.ipa \
    ../src/RosRyoBypass.dylib \
    output.ipa
```

### 3. Sign and Install

Use your preferred signing tool:
- [Sideloadly](https://sideloadly.io/)
- [AltStore](https://altstore.io/)
- [Esign](https://esign.yyyue.xyz/)

---

## 📖 Documentation

- **[Anticheat Analysis](docs/ANTICHEAT_ANALYSIS.md)** - Deep dive into ROS RYO's anticheat system
- **[Build Guide](docs/BUILD_GUIDE.md)** - Detailed compilation and injection instructions

---

## 🛠️ How It Works

### Traditional Bypass (Fails ❌)
```
1. Patch game dylib files
2. Repack IPA
3. Launch app
4. ❌ Integrity check detects modified files
5. ❌ "Files could not be prepared" error
```

### Runtime Bypass (Works ✅)
```
1. Keep ALL game files original
2. Inject NEW dylib (RosRyoBypass.dylib)
3. Launch app
4. ✅ Integrity check passes (files are clean)
5. ✅ Our dylib hooks anticheat at runtime
6. ✅ Detection blocked without file mods
```

### Hook Points

**NSFileManager.fileExistsAtPath:**
- Hides detection artifact files (`ros_cred.txt`, `pyerr.log`, etc)

**NSURLSessionTask.resume:**
- Blocks requests to ban endpoints (`/api/v1/auto-ban`)

**NSMutableURLRequest.setValue:forHTTPHeaderField:**
- Cleans telemetry from `X-ROS-Check` header

---

## 📁 Project Structure

```
RosRyo-Bypass/
├── README.md                    # This file
├── docs/
│   ├── ANTICHEAT_ANALYSIS.md   # Reverse engineering notes
│   └── BUILD_GUIDE.md          # Detailed build instructions
├── src/
│   ├── RosRyoBypass.m          # Main bypass implementation
│   └── Makefile                # Build configuration
├── tools/
│   ├── inject_bypass.py        # IPA injection script
│   └── patch_201_fixed_ip.py   # Legacy patch (reference)
└── .github/
    └── workflows/
        └── build.yml            # CI/CD automation
```

---

## 🤝 Contributing

Contributions are welcome! Please:
1. Fork the repository
2. Create a feature branch
3. Submit a pull request

For major changes, open an issue first to discuss.

---

## 📜 License

MIT License - see [LICENSE](LICENSE) for details.

---

## 🔗 Links

- **GitHub**: [Lyhor2006-source/Rosryo](https://github.com/Lyhor2006-source/Rosryo)
- **Issues**: [Report bugs](https://github.com/Lyhor2006-source/Rosryo/issues)
- **Discussions**: [Community chat](https://github.com/Lyhor2006-source/Rosryo/discussions)

---

## ⭐ Support

If this project helped you, consider giving it a star ⭐

---

**Note**: This bypass targets ROS RYO version 2.0.1. Future game updates may require code adjustments.
