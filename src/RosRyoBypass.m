#import <Foundation/Foundation.h>
#import <mach-o/dyld.h>
#import <string.h>

// ROS RYO Bypass using DYLD_INTERPOSE
// Hides our dylib from rosauthhook's enumeration checks

// Our bypass dylib name to hide
static const char* BYPASS_NAME = "RosRyoBypass.dylib";

// DYLD_INTERPOSE macro
// Creates entries in __DATA,__interpose section that dyld processes at load time
#define DYLD_INTERPOSE(_replacement,_replacee) \
   __attribute__((used)) static struct{ \
       const void* replacement; \
       const void* replacee; \
   } _interpose_##_replacee __attribute__((section("__DATA,__interpose"))) = { \
       (const void*)(unsigned long)&_replacement, \
       (const void*)(unsigned long)&_replacee \
   };

// Forward declarations - these will be resolved to the ORIGINAL implementations
// because they're referenced in the INTERPOSE entries before our replacements run
static uint32_t (*original_dyld_image_count)(void) = (void*)_dyld_image_count;
static const char* (*original_dyld_get_image_name)(uint32_t) = (void*)_dyld_get_image_name;

// Replacement: Hide our dylib from count
static uint32_t replaced_dyld_image_count(void) {
    uint32_t real_count = original_dyld_image_count();
    
    // Check if our dylib is in the list
    for (uint32_t i = 0; i < real_count; i++) {
        const char* name = original_dyld_get_image_name(i);
        if (name && strstr(name, BYPASS_NAME)) {
            // Found our dylib, hide it by reducing count
            return real_count - 1;
        }
    }
    
    return real_count;
}

// Replacement: Skip our dylib when enumerating
static const char* replaced_dyld_get_image_name(uint32_t index) {
    uint32_t real_count = original_dyld_image_count();
    uint32_t bypass_index = 0xFFFFFFFF;
    
    // Find where our dylib is located
    for (uint32_t i = 0; i < real_count; i++) {
        const char* name = original_dyld_get_image_name(i);
        if (name && strstr(name, BYPASS_NAME)) {
            bypass_index = i;
            break;
        }
    }
    
    // If our dylib exists and caller is requesting it or beyond, skip it
    if (bypass_index != 0xFFFFFFFF && index >= bypass_index) {
        // Shift index to skip our dylib
        return original_dyld_get_image_name(index + 1);
    }
    
    return original_dyld_get_image_name(index);
}

// Install interpositions - dyld processes these at load time
DYLD_INTERPOSE(replaced_dyld_image_count, _dyld_image_count)
DYLD_INTERPOSE(replaced_dyld_get_image_name, _dyld_get_image_name)

// Note: We do NOT interpose getenv because:
// 1. It causes infinite recursion with dlsym
// 2. rosauthhook likely checks DYLD_INSERT_LIBRARIES via syscall, not getenv
// 3. The main detection is dyld enumeration, which we block above

// Constructor runs after ObjC runtime is ready
__attribute__((constructor))
static void bypass_loaded(void) {
    NSLog(@"[RosRyoBypass] Active - dyld interposition installed");
    NSLog(@"[RosRyoBypass] Blocking _dyld_image_count and _dyld_get_image_name");
}
