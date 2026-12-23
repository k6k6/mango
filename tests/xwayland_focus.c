/* Real X11 clients with the four ICCCM input models for merge regressions. */
#include <X11/Xatom.h>
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(int argc, char **argv) {
	if (argc < 3 || argc > 5) {
		fprintf(stderr, "usage: %s title passive|local|global|none|ignore [utility] [parent]\n", argv[0]);
		return 2;
	}
	Display *display = XOpenDisplay(NULL);
	if (!display)
		return 1;
	Window window = XCreateSimpleWindow(display, DefaultRootWindow(display),
		20, 20, 320, 240, 0, 0, 0x406080);
	XStoreName(display, window, argv[1]);
	XClassHint class = {.res_name = argv[1], .res_class = "mango-focus-test"};
	XSetClassHint(display, window, &class);
	bool input = strcmp(argv[2], "passive") == 0 || strcmp(argv[2], "local") == 0;
	bool take_focus = strcmp(argv[2], "passive") != 0 && strcmp(argv[2], "none") != 0;
	bool accept = strcmp(argv[2], "ignore") != 0;
	XWMHints hints = {.flags = InputHint, .input = input};
	XSetWMHints(display, window, &hints);
	Atom protocols = XInternAtom(display, "WM_PROTOCOLS", False);
	Atom take = XInternAtom(display, "WM_TAKE_FOCUS", False);
	Atom close = XInternAtom(display, "WM_DELETE_WINDOW", False);
	Atom supported[] = {close, take};
	XSetWMProtocols(display, window, supported, take_focus ? 2 : 1);
	Atom type = XInternAtom(display, "_NET_WM_WINDOW_TYPE", False);
	Atom value = XInternAtom(display, argc >= 4 && strcmp(argv[3], "utility") == 0
		? "_NET_WM_WINDOW_TYPE_UTILITY" : "_NET_WM_WINDOW_TYPE_NORMAL", False);
	XChangeProperty(display, window, type, XA_ATOM, 32, PropModeReplace,
		(unsigned char *)&value, 1);
	if (argc == 5)
		XSetTransientForHint(display, window, strtoul(argv[4], NULL, 0));
	XSelectInput(display, window, FocusChangeMask | StructureNotifyMask);
	XMapWindow(display, window);
	XFlush(display);
	printf("WINDOW %lu\n", window);
	fflush(stdout);
	for (;;) {
		XEvent event;
		XNextEvent(display, &event);
		if (event.type == ClientMessage && event.xclient.message_type == protocols) {
			if ((Atom)event.xclient.data.l[0] == close)
				break;
			if ((Atom)event.xclient.data.l[0] == take) {
				printf("TAKE_FOCUS %s\n", accept ? "accept" : "ignore");
				fflush(stdout);
				if (accept) {
					XSetInputFocus(display, window, RevertToParent, event.xclient.data.l[1]);
					XFlush(display);
				}
			}
		}
		if (event.type == FocusIn) {
			puts("FOCUS_IN");
			fflush(stdout);
		}
	}
	XDestroyWindow(display, window);
	XCloseDisplay(display);
	return 0;
}
