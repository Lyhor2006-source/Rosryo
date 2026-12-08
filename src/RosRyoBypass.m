#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>
#import <objc/runtime.h>
#import <dlfcn.h>

// ROS RYO Runtime Bypass
// Hooks at runtime after file validation passes
// No file modifications needed

@interface RosRyoBypass : NSObject
@end

@implementation RosRyoBypass

__attribute__((constructor))
static void initialize() {
    // Constructor runs after all dylibs loaded, safe to use dispatch
    dispatch_async(dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT, 0), ^{
        // Wait 2 seconds for rosauthhook validation to complete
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
