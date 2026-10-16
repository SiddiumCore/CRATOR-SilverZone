// OMR CRATOR.app's main executable: a small native front end for the compiled CRATOR agent.
//
// The agent (Contents/MacOS/payload/CRATOR) is the real program: it serves the UI on
// 127.0.0.1 and opens it in the browser. This launcher gives the app what a Mac user expects
// from it: a Dock icon and menu, a click on the Dock icon that reopens the browser window,
// Quit (Cmd-Q, Dock, logout) that stops the agent cleanly, and a clear message if the agent
// cannot start. It holds no licence logic and no cryptography.
//
// Why a separate executable: macOS writes the bundle's signature into the main executable when
// the app is signed, so the main executable's bytes change last. CRATOR's own tamper check lists
// every payload file with its hash; keeping the payload in its own folder (like the Windows
// launcher and versions/ folder) keeps that list valid after Apple signing.
//
// Build: clang -fobjc-arc -framework Cocoa (see macos/release/build_release_mac.py).

#import <Cocoa/Cocoa.h>
#include <signal.h>
#include <sys/wait.h>

static NSString *const kAppName = @"OMR CRATOR";

@interface CratorAppDelegate : NSObject <NSApplicationDelegate>
@property(nonatomic, strong) NSTask *agent;
@property(nonatomic, strong) NSDate *agentStarted;
@property(nonatomic, strong) id<NSObject> activity;
@property(nonatomic, assign) BOOL quitting;
@end

@implementation CratorAppDelegate

- (NSString *)payloadFolder {
    NSString *macos = [[[NSBundle mainBundle] executablePath] stringByDeletingLastPathComponent];
    return [macos stringByAppendingPathComponent:@"payload"];
}

- (NSURL *)agentURL {
    NSString *port = NSProcessInfo.processInfo.environment[@"CRATOR_AGENT_PORT"];
    NSInteger value = port.integerValue;
    if (value < 1024 || value > 65535) {
        value = 5757;
    }
    return [NSURL URLWithString:[NSString stringWithFormat:@"http://127.0.0.1:%ld/", (long)value]];
}

- (NSString *)logFolder {
    return [NSHomeDirectory() stringByAppendingPathComponent:@"Library/Logs/CRATOR"];
}

- (void)openInBrowser:(id)sender {
    [[NSWorkspace sharedWorkspace] openURL:[self agentURL]];
}

- (void)showLogs:(id)sender {
    NSString *folder = [self logFolder];
    [[NSFileManager defaultManager] createDirectoryAtPath:folder withIntermediateDirectories:YES attributes:nil error:nil];
    [[NSWorkspace sharedWorkspace] openURL:[NSURL fileURLWithPath:folder isDirectory:YES]];
}

- (void)buildMenus {
    NSMenu *bar = [[NSMenu alloc] init];
    NSMenuItem *appItem = [[NSMenuItem alloc] init];
    [bar addItem:appItem];
    NSMenu *appMenu = [[NSMenu alloc] initWithTitle:kAppName];
    [appMenu addItemWithTitle:[NSString stringWithFormat:@"About %@", kAppName]
                       action:@selector(orderFrontStandardAboutPanel:)
                keyEquivalent:@""];
    [appMenu addItem:[NSMenuItem separatorItem]];
    NSMenuItem *open = [appMenu addItemWithTitle:[NSString stringWithFormat:@"Open %@ in Browser", kAppName]
                                          action:@selector(openInBrowser:)
                                   keyEquivalent:@"o"];
    open.target = self;
    NSMenuItem *logs = [appMenu addItemWithTitle:@"Show Logs Folder" action:@selector(showLogs:) keyEquivalent:@""];
    logs.target = self;
    [appMenu addItem:[NSMenuItem separatorItem]];
    [appMenu addItemWithTitle:[NSString stringWithFormat:@"Hide %@", kAppName] action:@selector(hide:) keyEquivalent:@"h"];
    [appMenu addItem:[NSMenuItem separatorItem]];
    [appMenu addItemWithTitle:[NSString stringWithFormat:@"Quit %@", kAppName]
                       action:@selector(terminate:)
                keyEquivalent:@"q"];
    appItem.submenu = appMenu;
    NSApp.mainMenu = bar;
}

- (NSMenu *)applicationDockMenu:(NSApplication *)sender {
    NSMenu *menu = [[NSMenu alloc] init];
    NSMenuItem *open = [menu addItemWithTitle:[NSString stringWithFormat:@"Open %@ in Browser", kAppName]
                                       action:@selector(openInBrowser:)
                                keyEquivalent:@""];
    open.target = self;
    return menu;
}

- (void)fail:(NSString *)message detail:(NSString *)detail {
    NSAlert *alert = [[NSAlert alloc] init];
    alert.alertStyle = NSAlertStyleCritical;
    alert.messageText = message;
    alert.informativeText = detail;
    [alert addButtonWithTitle:@"OK"];
    [alert addButtonWithTitle:@"Show Logs"];
    [NSApp activateIgnoringOtherApps:YES];
    if ([alert runModal] == NSAlertSecondButtonReturn) {
        [self showLogs:nil];
    }
}

- (void)applicationDidFinishLaunching:(NSNotification *)notification {
    [self buildMenus];
    // Sheets are read while the browser is in front: never let App Nap slow the agent down.
    self.activity = [NSProcessInfo.processInfo
        beginActivityWithOptions:NSActivityUserInitiatedAllowingIdleSystemSleep
                          reason:@"OMR CRATOR serves its window in your browser and reads sheets"];

    NSString *agentPath = [[self payloadFolder] stringByAppendingPathComponent:@"CRATOR"];
    if (![[NSFileManager defaultManager] isExecutableFileAtPath:agentPath]) {
        [self fail:[NSString stringWithFormat:@"%@ is incomplete.", kAppName]
            detail:@"A part of the app is missing. Download OMR CRATOR again and replace the app in Applications."];
        [NSApp terminate:nil];
        return;
    }
    NSMutableArray<NSString *> *arguments = [NSMutableArray array];
    for (NSString *argument in [NSProcessInfo.processInfo.arguments subarrayWithRange:NSMakeRange(1, NSProcessInfo.processInfo.arguments.count - 1)]) {
        if (![argument hasPrefix:@"-psn_"]) {  // Finder's process serial number from older macOS
            [arguments addObject:argument];
        }
    }
    NSTask *task = [[NSTask alloc] init];
    task.executableURL = [NSURL fileURLWithPath:agentPath];
    task.arguments = arguments;
    task.currentDirectoryURL = [NSURL fileURLWithPath:[self payloadFolder] isDirectory:YES];
    task.standardInput = [NSFileHandle fileHandleWithNullDevice];
    __weak CratorAppDelegate *weakSelf = self;
    task.terminationHandler = ^(NSTask *finished) {
        dispatch_async(dispatch_get_main_queue(), ^{
            [weakSelf agentEnded:finished];
        });
    };
    NSError *error = nil;
    self.agentStarted = [NSDate date];
    if (![task launchAndReturnError:&error]) {
        [self fail:[NSString stringWithFormat:@"%@ could not start.", kAppName]
            detail:error.localizedDescription ?: @"The app could not be started."];
        [NSApp terminate:nil];
        return;
    }
    self.agent = task;
}

- (void)agentEnded:(NSTask *)task {
    self.agent = nil;
    if (self.quitting) {
        [NSApp replyToApplicationShouldTerminate:YES];
        return;
    }
    // The agent ends by itself when the UI's Quit is used, or when CRATOR is already running
    // (it then opens the browser and exits 0). Both need no message.
    BOOL ok = task.terminationReason == NSTaskTerminationReasonExit && task.terminationStatus == 0;
    if (!ok) {
        NSString *detail = [NSString stringWithFormat:
            @"The OMR CRATOR program stopped unexpectedly (code %d). If another app is using port %@, "
             "close it and open OMR CRATOR again. Details are in the logs folder.",
            task.terminationStatus, [self agentURL].port];
        [self fail:[NSString stringWithFormat:@"%@ stopped.", kAppName] detail:detail];
    }
    [NSApp terminate:nil];
}

- (BOOL)applicationShouldHandleReopen:(NSApplication *)sender hasVisibleWindows:(BOOL)flag {
    [self openInBrowser:nil];
    return NO;
}

- (NSApplicationTerminateReply)applicationShouldTerminate:(NSApplication *)sender {
    NSTask *task = self.agent;
    if (task == nil || !task.running) {
        return NSTerminateNow;
    }
    self.quitting = YES;
    // SIGTERM lets the agent stop every running batch and its worker process groups first.
    kill(task.processIdentifier, SIGTERM);
    pid_t pid = task.processIdentifier;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(20 * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
        if (self.agent != nil && self.agent.processIdentifier == pid && self.agent.running) {
            kill(pid, SIGKILL);
        }
    });
    return NSTerminateLater;
}

- (void)applicationWillTerminate:(NSNotification *)notification {
    if (self.activity != nil) {
        [NSProcessInfo.processInfo endActivity:self.activity];
    }
}

@end

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        NSApplication *app = [NSApplication sharedApplication];
        CratorAppDelegate *delegate = [[CratorAppDelegate alloc] init];
        app.delegate = delegate;
        [app setActivationPolicy:NSApplicationActivationPolicyRegular];
        [app run];
    }
    return 0;
}
