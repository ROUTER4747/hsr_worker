#import <Cocoa/Cocoa.h>
#import <FlutterMacOS/FlutterMacOS.h>

@interface WorkerDelegate : FlutterAppDelegate <NSWindowDelegate>
@property(strong) NSWindow *window;
@end
@implementation WorkerDelegate
- (void)applicationDidFinishLaunching:(NSNotification *)notification {
    FlutterViewController *vc = [[FlutterViewController alloc] initWithProject:nil];
    NSRect area = NSScreen.mainScreen.visibleFrame;
    NSRect bounds = NSMakeRect(0,0,MIN(1240,area.size.width-46),MIN(778,area.size.height-64));
    NSUInteger style = NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskResizable | NSWindowStyleMaskMiniaturizable;
    NSWindow *w = [[NSWindow alloc] initWithContentRect:bounds styleMask:style backing:NSBackingStoreBuffered defer:NO];
    self.window = w;
    self.mainFlutterWindow = w;
    w.releasedWhenClosed = NO;
    w.backgroundColor = [NSColor colorWithSRGBRed:.055 green:.077 blue:.14 alpha:1];
    w.appearance = [NSAppearance appearanceNamed:NSAppearanceNameDarkAqua];
    w.titlebarAppearsTransparent = YES;
    w.contentViewController = vc;
    [w setContentSize:bounds.size];
    w.contentMinSize = NSMakeSize(960,620);
    w.delegate = self;
    [w center];
    w.title = @"HSR Worker   ·   0.8.0";
    [w makeKeyAndOrderFront:nil];
    [NSApp activateIgnoringOtherApps:YES];
}
- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication *)sender {return YES;}
@end
int main(int argc, const char * argv[]) {
    @autoreleasepool {
        NSApplication *app = [NSApplication sharedApplication];
        [app setActivationPolicy:NSApplicationActivationPolicyRegular];
        __attribute__((objc_precise_lifetime)) WorkerDelegate *delegate = [WorkerDelegate new];
        app.delegate = delegate;
        NSMenu *bar = [NSMenu new];
        NSMenu *file = [NSMenu new];
        [bar addItemWithTitle:@"HSR Worker" action:nil keyEquivalent:@""].submenu=file;
        [file addItemWithTitle:@"Hide HSR Worker" action:@selector(hide:) keyEquivalent:@"h"];
        [file addItemWithTitle:@"Close window" action:@selector(performClose:) keyEquivalent:@"w"];
        [file addItemWithTitle:@"Quit HSR Worker" action:@selector(terminate:) keyEquivalent:@"q"];
        NSMenu *edit = [[NSMenu alloc] initWithTitle:@"Editing"];
        [bar addItemWithTitle:@"Editing" action:nil keyEquivalent:@""].submenu=edit;
        [edit addItemWithTitle:@"Undo" action:@selector(undo:) keyEquivalent:@"z"];
        [edit addItemWithTitle:@"Cut" action:@selector(cut:) keyEquivalent:@"x"];
        [edit addItemWithTitle:@"Copy" action:@selector(copy:) keyEquivalent:@"c"];
        [edit addItemWithTitle:@"Paste" action:@selector(paste:) keyEquivalent:@"v"];
        [edit addItemWithTitle:@"Select All" action:@selector(selectAll:) keyEquivalent:@"a"];
        app.mainMenu=bar;
        [app run];
        (void)delegate;
    }
    return 0;
}
