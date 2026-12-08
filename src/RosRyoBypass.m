#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>
#import <objc/runtime.h>
#import <dlfcn.h>
#import <mach-o/dyld.h>
#import "fishhook.h"

// ROS RYO Runtime Bypass
// Blocks dylib enumeration before rosauthhook can detect us
// No file modifications needed

@interface RosRyoBypass : NSObject
@end

@implementation RosRyoBypass

// Store original function pointers
static uint32_t (*original_dyld_image_count)(void) = NULL;
static const char* (*original_dyld_get_image_name)(uint32_t) = NULL;
static char* (*original_getenv)(const char*) = NULL;

// Our dylib name to hide
static const char* BYPASS_DYLIB_NAME = "RosRyoBypass.dylib";

// Hook _dyld_image_count - hide our dylib from count
static uint32_t hooked_dyld_image_count(void) {
    uint32_t realCount = original_dyld_image_count();
    // Return one less to hide ourselves
    return realCount - 1;
}

// Hook _dyld_get_image_name - skip our dylib in enumeration
static const char* hooked_dyld_get_image_name(uint32_t index) {
    // Find our dylib's real index
    uint32_t realCount = original_dyld_image_count();
    uint32_t ourIndex = UINT32_MAX;
    
    for (uint32_t i = 0; i < realCount; i++) {
        const char* name = original_dyld_get_image_name(i);
        if (name && strstr(name, BYPASS_DYLIB_NAME)) {
            ourIndex = i;
            break;
        }
    }
    
    // If requesting our index or higher, shift by 1 to skip us
    if (ourIndex != UINT32_MAX && index >= ourIndex) {
        return original_dyld_get_image_name(index + 1);
    }
    
    return original_dyld_get_image_name(index);
}

// Hook getenv - hide DYLD_INSERT_LIBRARIES and other injection indicators
static char* hooked_getenv(const char* name) {
    if (name) {
        // Block these environment variables
        if (strcmp(name, "DYLD_INSERT_LIBRARIES") == 0 ||
            strcmp(name, "DYLD_LIBRARY_PATH") == 0 ||
            strcmp(name, "DYLD_FRAMEWORK_PATH") == 0) {
            return NULL;
        }
    }
    return original_getenv(name);
}

__attribute__((constructor))
static void initialize() {
    // CRITICAL: Do NOT use Objective-C, dispatch, or any framework calls here!
    // The runtime isn't ready yet.
    
    // Install fishhook SYNCHRONOUSLY (no dispatch)
    struct rebinding rebindings[3];
    
    rebindings[0].name = "_dyld_image_count";
    rebindings[0].replacement = hooked_dyld_image_count;
    rebindings[0].replaced = (void**)&original_dyld_image_count;
    
    rebindings[1].name = "_dyld_get_image_name";
    rebindings[1].replacement = hooked_dyld_get_image_name;
    rebindings[1].replaced = (void**)&original_dyld_get_image_name;
    
    rebindings[2].name = "getenv";
    rebindings[2].replacement = hooked_getenv;
    rebindings[2].replaced = (void**)&original_getenv;
    
    // Install hooks synchronously (no async!)
    rebind_symbols(rebindings, 3);
    
    // DO NOT use NSLog here - it uses Objective-C
    // DO NOT use dispatch - it's not ready
    // Just install hooks and return immediately
}

// Use a separate initializer that runs AFTER Objective-C is ready
__attribute__((constructor(101)))  // Higher priority = runs later
static void initialize_after_objc() {
    // NOW we can use Objective-C
    NSLog(@"[RosRyoBypass] Dyld hooks installed - hidden from enumeration");
    
    // Install other hooks after delay
    dispatch_async(dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT, 0), ^{
        sleep(2);
        [RosRyoBypass installHooks];
    });
}

+ (void)installHooks {
    NSLog(@"[RosRyoBypass] Installing runtime hooks...");
    
    // 1. Block file existence checks for detection artifacts
    [self hookFileManager];
    
    // 2. Block auto-ban API calls
    [self hookNetworking];
    
    // 3. Clean telemetry headers
    [self hookHeaders];
    
    NSLog(@"[RosRyoBypass] All hooks installed successfully");
}

+ (void)hookFileManager {
    static IMP originalFileExists = NULL;
    
    Method method = class_getInstanceMethod([NSFileManager class], @selector(fileExistsAtPath:));
    if (method) {
        originalFileExists = method_getImplementation(method);
        
        IMP hook = imp_implementationWithBlock(^BOOL(id self, NSString *path) {
            // Block checks for detection artifacts
            NSArray *blockedFiles = @[
                @"ros_cred.txt",
                @"ros_auth.txt", 
                @"ros_token.txt",
                @"pyerr.log",
                @"rosrecv.log",
                @"app.session-privacy"
            ];
            
            for (NSString *blocked in blockedFiles) {
                if ([path containsString:blocked]) {
                    NSLog(@"[RosRyoBypass] Blocked file check: %@", path);
                    return NO;
                }
            }
            
            // Call original
            return ((BOOL(*)(id, SEL, NSString*))originalFileExists)(self, @selector(fileExistsAtPath:), path);
        });
        
        method_setImplementation(method, hook);
        NSLog(@"[RosRyoBypass] Hooked NSFileManager.fileExistsAtPath:");
    }
}

+ (void)hookNetworking {
    static IMP originalResume = NULL;
    
    // Hook NSURLSessionTask resume to block ban API
    Class taskClass = [NSURLSessionTask class];
    Method method = class_getInstanceMethod(taskClass, @selector(resume));
    
    if (!method) {
        // Try private class
        taskClass = NSClassFromString(@"__NSCFURLSessionTask");
        if (taskClass) {
            method = class_getInstanceMethod(taskClass, @selector(resume));
        }
    }
    
    if (method) {
        originalResume = method_getImplementation(method);
        
        IMP hook = imp_implementationWithBlock(^void(NSURLSessionTask *self) {
            NSURLRequest *request = self.currentRequest;
            NSString *url = request.URL.absoluteString;
            
            // Block ban endpoints
            if ([url containsString:@"/api/v1/auto-ban"] ||
                [url containsString:@"/api/game/report"]) {
                NSLog(@"[RosRyoBypass] Blocked request to: %@", url);
                return;
            }
            
            // Call original
            ((void(*)(id, SEL))originalResume)(self, @selector(resume));
        });
        
        method_setImplementation(method, hook);
        NSLog(@"[RosRyoBypass] Hooked NSURLSessionTask.resume");
    }
}

+ (void)hookHeaders {
    static IMP originalSetValue = NULL;
    
    Method method = class_getInstanceMethod([NSMutableURLRequest class], 
                                           @selector(setValue:forHTTPHeaderField:));
    if (method) {
        originalSetValue = method_getImplementation(method);
        
        IMP hook = imp_implementationWithBlock(^void(id self, NSString *value, NSString *field) {
            NSString *finalValue = value;
            
            // Clean X-ROS-Check header (remove extra telemetry)
            if ([field isEqualToString:@"X-ROS-Check"] && value && [value hasPrefix:@"1."]) {
                NSArray *parts = [value componentsSeparatedByString:@"."];
                // Keep only first 7 parts (remove telemetry hashes)
                if (parts.count > 7) {
                    finalValue = [[parts subarrayWithRange:NSMakeRange(0, 7)] componentsJoinedByString:@"."];
                    NSLog(@"[RosRyoBypass] Cleaned X-ROS-Check header");
                }
            }
            
            // Call original
            ((void(*)(id, SEL, NSString*, NSString*))originalSetValue)(self, @selector(setValue:forHTTPHeaderField:), finalValue, field);
        });
        
        method_setImplementation(method, hook);
        NSLog(@"[RosRyoBypass] Hooked setValue:forHTTPHeaderField:");
    }
}

@end
