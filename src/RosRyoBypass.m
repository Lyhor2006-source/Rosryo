#import <Foundation/Foundation.h>
#import <dlfcn.h>
#import <mach-o/dyld.h>
#import <string.h>
#import <stdlib.h>

// ROS RYO Bypass using DYLD_INTERPOSE
// This method works at LINK TIME, before ANY code runs
// No fishhook = no crashes during ObjC initialization

// Forward declare original functions that will be linked by DYLD_INTERPOSE
// These will point to the REAL system implementations
extern uint32_t real_dyld_image_count(void);
extern const char* real_dyld_get_image_name(uint32_t);
extern char* real_getenv(const char*);

// Our bypass dylib name to hide
static const char* BYPASS_NAME = "RosRyoBypass.dylib";

// Replacement: Hide our dylib from count
static uint32_t replaced_dyld_image_count(void) {
    uint32_t real_count = real_dyld_image_count();
    
    // Check if our dylib is in the list
    for (uint32_t i = 0; i < real_count; i++) {
        const char* name = real_dyld_get_image_name(i);
        if (name && strstr(name, BYPASS_NAME)) {
            // Found our dylib, hide it by reducing count
            return real_count - 1;
        }
    }
    
    return real_count;
}

// Replacement: Skip our dylib when enumerating
static const char* replaced_dyld_get_image_name(uint32_t index) {
    uint32_t real_count = real_dyld_image_count();
    uint32_t bypass_index = 0xFFFFFFFF;
    
    // Find where our dylib is located
    for (uint32_t i = 0; i < real_count; i++) {
        const char* name = real_dyld_get_image_name(i);
        if (name && strstr(name, BYPASS_NAME)) {
            bypass_index = i;
            break;
        }
    }
    
    // If our dylib exists and caller is requesting it or beyond, skip it
    if (bypass_index != 0xFFFFFFFF && index >= bypass_index) {
        // Shift index to skip our dylib
        return real_dyld_get_image_name(index + 1);
    }
    
    return real_dyld_get_image_name(index);
}

// Replacement: Hide DYLD_INSERT_LIBRARIES environment variable
// CRITICAL: Must NOT call dlsym or any function that uses getenv internally!
static char* replaced_getenv(const char* name) {
    if (!name) {
        return real_getenv(name);
    }
    
    // Block these environment variables from being detected
    if (strcmp(name, "DYLD_INSERT_LIBRARIES") == 0 ||
        strcmp(name, "DYLD_LIBRARY_PATH") == 0 ||
        strcmp(name, "DYLD_FRAMEWORK_PATH") == 0) {
        return NULL;
    }
    
    return real_getenv(name);
}

// DYLD_INTERPOSE macro for compile-time function replacement
// This creates entries in the __DATA,__interpose section
// The dynamic linker processes these BEFORE any constructors run
#define DYLD_INTERPOSE(_replacement,_replacee) \
   __attribute__((used)) static struct{ const void* replacement; const void* replacee; } _interpose_##_replacee \
            __attribute__ ((section ("__DATA,__interpose"))) = { (const void*)(unsigned long)&_replacement, (const void*)(unsigned long)&_replacee };

// Install interpositions - happens at LOAD TIME by dyld itself
// The 'real_*' symbols are automatically resolved by dyld to point to original implementations
DYLD_INTERPOSE(replaced_dyld_image_count, _dyld_image_count)
DYLD_INTERPOSE(replaced_dyld_get_image_name, _dyld_get_image_name)
DYLD_INTERPOSE(replaced_getenv, getenv)

// Constructor runs AFTER ObjC runtime is ready
__attribute__((constructor))
static void bypass_loaded(void) {
    // Now safe to use NSLog
    NSLog(@"[RosRyoBypass] Active - dyld interposition installed");
    NSLog(@"[RosRyoBypass] Hidden from rosauthhook enumeration");
}
