# GitHub Upload Guide

## Step 1: Initialize Git Repository

```bash
cd /d/RosRyo/RosRyo-Bypass
git init
git add .
git commit -m "Initial commit: ROS RYO Runtime Bypass"
```

## Step 2: Connect to GitHub

```bash
git remote add origin https://github.com/Lyhor2006-source/Rosryo.git
git branch -M main
git push -u origin main
```

## Step 3: Enable GitHub Actions

1. Go to your repo: https://github.com/Lyhor2006-source/Rosryo
2. Click **Actions** tab
3. Enable workflows if prompted
4. The build will run automatically on push

## Step 4: Get Built Dylib

After push, GitHub Actions will:
1. Build `RosRyoBypass.dylib` on macOS runner
2. Upload as artifact

**To download:**
1. Go to **Actions** tab
2. Click latest workflow run
3. Download **RosRyoBypass-{hash}** artifact
4. Extract to get `RosRyoBypass.dylib`

## Alternative: Local Upload via GitHub Desktop

1. Open GitHub Desktop
2. File → Add Local Repository
3. Choose `d:\RosRyo\RosRyo-Bypass`
4. Publish repository to GitHub
5. Push to origin

## What Gets Uploaded

```
✅ README.md (project overview)
✅ LICENSE (MIT)
✅ .gitignore (excludes sensitive files)
✅ docs/ (anticheat analysis + build guide)
✅ src/ (bypass source code + Makefile)
✅ tools/ (injection scripts)
✅ .github/workflows/ (CI/CD automation)

❌ *.dylib (build outputs)
❌ *.ipa (game files)
❌ Original_Ipa/ (too large)
```

## After Upload

Share the repo link:
- **Main**: https://github.com/Lyhor2006-source/Rosryo
- **Actions**: https://github.com/Lyhor2006-source/Rosryo/actions
- **Releases**: https://github.com/Lyhor2006-source/Rosryo/releases

Users can:
1. Clone the repo
2. Run GitHub Actions to build
3. Download `RosRyoBypass.dylib`
4. Use `inject_bypass.py` to inject into their IPA
