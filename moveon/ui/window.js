// MoveON's native macOS window: a WebKit view in a real NSWindow, driven by JavaScript for
// Automation, so it needs nothing beyond macOS itself.
// Usage: osascript -l JavaScript window.js <url> <background hex> <width> <height> [dock icon png]
ObjC.import("Cocoa");
ObjC.import("WebKit");

function hexColor(hex) {
  const n = parseInt(hex.replace("#", ""), 16);
  return $.NSColor.colorWithSRGBRedGreenBlueAlpha(((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255, 1);
}

function menuItem(title, action, key) {
  return $.NSMenuItem.alloc.initWithTitleActionKeyEquivalent(title, action, key);
}

function run(argv) {
  const [url, bg = "#f7f6f3", w = "1040", h = "760", iconPath = ""] = argv;
  const app = $.NSApplication.sharedApplication;
  app.setActivationPolicy($.NSApplicationActivationPolicyRegular);
  if (iconPath) {
    const img = $.NSImage.alloc.initWithContentsOfFile(iconPath);
    if (!img.isNil()) app.applicationIconImage = img;
  }

  // Menus, so Cmd-Q / Cmd-W / Cmd-C / Cmd-V behave like any Mac app.
  const bar = $.NSMenu.alloc.init;
  const appItem = $.NSMenuItem.alloc.init;
  const appMenu = $.NSMenu.alloc.initWithTitle("MoveON");
  appMenu.addItem(menuItem("Quit MoveON", "terminate:", "q"));
  appItem.submenu = appMenu;
  bar.addItem(appItem);
  const editItem = $.NSMenuItem.alloc.init;
  const editMenu = $.NSMenu.alloc.initWithTitle("Edit");
  editMenu.addItem(menuItem("Copy", "copy:", "c"));
  editMenu.addItem(menuItem("Paste", "paste:", "v"));
  editMenu.addItem(menuItem("Select All", "selectAll:", "a"));
  editItem.submenu = editMenu;
  bar.addItem(editItem);
  const winItem = $.NSMenuItem.alloc.init;
  const winMenu = $.NSMenu.alloc.initWithTitle("Window");
  winMenu.addItem(menuItem("Close", "performClose:", "w"));
  winMenu.addItem(menuItem("Minimize", "performMiniaturize:", "m"));
  winItem.submenu = winMenu;
  bar.addItem(winItem);
  app.mainMenu = bar;

  const screen = $.NSScreen.mainScreen.visibleFrame;
  const width = Math.min(Number(w), screen.size.width - 80);
  const height = Math.min(Number(h), screen.size.height - 60);
  const rect = $.NSMakeRect(0, 0, width, height);
  // titled | closable | miniaturizable | resizable
  const win = $.NSWindow.alloc.initWithContentRectStyleMaskBackingDefer(rect, 15, $.NSBackingStoreBuffered, false);
  win.titlebarAppearsTransparent = true;
  win.titleVisibility = 1; // hidden: the page draws its own header
  win.title = "MoveON";
  win.backgroundColor = hexColor(bg);
  win.minSize = $.NSMakeSize(760, 560);
  win.releasedWhenClosed = false;

  const config = $.WKWebViewConfiguration.alloc.init;
  const view = $.WKWebView.alloc.initWithFrameConfiguration(rect, config);
  view.setValueForKey(false, "drawsBackground"); // no white flash while loading
  view.loadRequest($.NSURLRequest.requestWithURL($.NSURL.URLWithString(url)));
  win.contentView = view;
  win.center;
  win.makeKeyAndOrderFront(null);
  app.activateIgnoringOtherApps(true);

  // Run until the window is closed.
  const mask = $.NSEventMaskAny || 0xffffffff;
  while (win.isVisible) {
    const event = app.nextEventMatchingMaskUntilDateInModeDequeue(
      mask, $.NSDate.dateWithTimeIntervalSinceNow(0.2), $.NSDefaultRunLoopMode, true);
    if (!event.isNil()) app.sendEvent(event);
  }
  return "closed";
}
