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
    w.title = @"HSR Worker   ·   0.6.5";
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
        [file addItemWithTitle:@"Скрыть HSR Worker" action:@selector(hide:) keyEquivalent:@"h"];
        [file addItemWithTitle:@"Закрыть окно" action:@selector(performClose:) keyEquivalent:@"w"];
        [file addItemWithTitle:@"Завершить HSR Worker" action:@selector(terminate:) keyEquivalent:@"q"];
        NSMenu *edit = [[NSMenu alloc] initWithTitle:@"Правка"];
        [bar addItemWithTitle:@"Правка" action:nil keyEquivalent:@""].submenu=edit;
        [edit addItemWithTitle:@"Отменить" action:@selector(undo:) keyEquivalent:@"z"];
        [edit addItemWithTitle:@"Вырезать" action:@selector(cut:) keyEquivalent:@"x"];
        [edit addItemWithTitle:@"Копировать" action:@selector(copy:) keyEquivalent:@"c"];
        [edit addItemWithTitle:@"Вставить" action:@selector(paste:) keyEquivalent:@"v"];
        [edit addItemWithTitle:@"Выбрать всё" action:@selector(selectAll:) keyEquivalent:@"a"];
        app.mainMenu=bar;
        [app run];
        (void)delegate;
    }
    return 0;
}
