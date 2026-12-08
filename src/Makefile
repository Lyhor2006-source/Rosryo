# Makefile for RosRyoBypass.dylib
# Run on macOS with: make

TARGET = RosRyoBypass.dylib
SOURCE = RosRyoBypass.m

SDK = iphoneos
ARCH = arm64
MIN_IOS = 14.0

SDKROOT = $(shell xcrun --sdk $(SDK) --show-sdk-path)
CLANG = $(shell xcrun --sdk $(SDK) --find clang)

CFLAGS = -arch $(ARCH) \
         -isysroot $(SDKROOT) \
         -miphoneos-version-min=$(MIN_IOS) \
         -framework Foundation \
         -framework UIKit \
         -fobjc-arc \
         -shared \
         -install_name @executable_path/$(TARGET)

all: $(TARGET)

$(TARGET): $(SOURCE)
	@echo "Building $(TARGET)..."
	$(CLANG) $(CFLAGS) -o $(TARGET) $(SOURCE)
	@echo "Done. Output: $(TARGET)"
	@ls -lh $(TARGET)
	@file $(TARGET)

clean:
	rm -f $(TARGET)

.PHONY: all clean
