"""
main.py
========
Entry point.

BOOT SEQUENCE:
The splash screen runs its own fixed animated sequence (see
app/ui/splash_screen.py) while real initialization — constructing the
audio engine, attempting the serial connection, building the main
window and wiring in whichever tool pages exist — happens in parallel
on the same (GUI) thread but without blocking paint events, since none
of that construction work does blocking I/O itself (the serial port is
opened inside its own background thread, same as the original
dashboard). The main window is only shown once BOTH the splash's
animated sequence and real init have finished, whichever comes last.

RUN:
    python main.py [--port /dev/ttyUSB0] [--baud 921600]

If --port is omitted, the app starts in a disconnected state and you
can still explore every tool's UI — Settings lets you connect later.
"""

import sys
import argparse

from PyQt5 import QtWidgets, QtCore

from app.ui.theme import build_stylesheet
from app.ui.splash_screen import SplashScreen
from app.ui.main_window import MainWindow
from app.state import AppState
from app.config import DEFAULT_SERIAL_PORT, DEFAULT_BAUD_RATE


def _parse_args():
    parser = argparse.ArgumentParser(description="Harmony Hub")
    parser.add_argument("--port", default=None,
                         help=f"Serial port for the ESP32 (default: try {DEFAULT_SERIAL_PORT})")
    parser.add_argument("--baud", type=int, default=DEFAULT_BAUD_RATE,
                         help="Serial baud rate")
    parser.add_argument("--no-connect", action="store_true",
                         help="Skip serial connection entirely (UI-only exploration)")
    args, _unknown = parser.parse_known_args()
    return args


def _wire_pages(window: MainWindow, app_state: AppState):
    """
    The single place that knows about all six tool pages. As each page
    module is added in later development steps, one import + one
    register_page() call gets added here — nothing existing is
    rewritten. Guarded with try/except ImportError so the app runs with
    honest "coming soon" placeholders for any tool not yet built, rather
    than crashing on a missing module.

    Every page receives the same `app_state` (an AppState instance, never
    None) rather than a raw engine — engine connectivity is just one of
    AppState's properties (`app_state.is_connected`), so pages don't need
    a special code path for "no engine yet" vs. "engine exists."
    """
    try:
        from app.ui.pages.live_workspace import LiveWorkspacePage
        window.register_page("live", LiveWorkspacePage(app_state))
    except ImportError:
        pass

    try:
        from app.ui.pages.tuner_page import TunerPage
        window.register_page("tuner", TunerPage(app_state))
    except ImportError:
        pass

    try:
        from app.ui.pages.song_id_page import SongIdentifierPage
        window.register_page("song_id", SongIdentifierPage(app_state))
    except ImportError:
        pass

    try:
        from app.ui.pages.recordings_page import RecordingsPage
        window.register_page("recordings", RecordingsPage(app_state))
    except ImportError:
        pass

    try:
        from app.ui.pages.settings_page import SettingsPage
        window.register_page("settings", SettingsPage(app_state))
    except ImportError:
        pass

    try:
        from app.ui.pages.about_page import AboutPage
        window.register_page("about", AboutPage())
    except ImportError:
        pass


def _build_app_state(args) -> AppState:
    """Always returns a real AppState — engine connectivity is just one
    of its properties, not a None-vs-not-None branching concern for the
    rest of the app. Attempts to connect immediately unless --no-connect
    was passed; a failed connection attempt just leaves is_connected
    False (see SerialLink's own exception handling), it doesn't raise."""
    app_state = AppState()
    if not args.no_connect:
        port = args.port or DEFAULT_SERIAL_PORT
        app_state.connect_engine(port, args.baud)
    return app_state


def main():
    args = _parse_args()

    app = QtWidgets.QApplication(sys.argv)
    app.setStyleSheet(build_stylesheet())
    app.setApplicationName("Harmony Hub")

    splash = SplashScreen()

    boot_state = {"window": None, "app_state": None, "splash_done": False, "boot_done": False}

    def maybe_reveal_window():
        if boot_state["splash_done"] and boot_state["boot_done"] and boot_state["window"] is not None:
            boot_state["window"].show()

    def on_splash_finished():
        boot_state["splash_done"] = True
        maybe_reveal_window()

    def boot():
        app_state = _build_app_state(args)
        boot_state["app_state"] = app_state   # kept alive on boot_state; see note below

        window = MainWindow()
        _wire_pages(window, app_state)
        boot_state["window"] = window

        boot_state["boot_done"] = True
        maybe_reveal_window()

    splash.finished.connect(on_splash_finished)
    splash.start()

    # Defer real init to the next event-loop tick so the splash has
    # actually painted its first frame before we do any construction work.
    QtCore.QTimer.singleShot(50, boot)

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
