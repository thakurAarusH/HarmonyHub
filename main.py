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
        boot_state["app_state"] = app_state   # kept alive on boot state for the lifetime of the app

        
        app.aboutToQuit.connect(app_state.disconnect_engine)

        window = MainWindow()
        _wire_pages(window, app_state)
        boot_state["window"] = window

        boot_state["boot_done"] = True
        maybe_reveal_window()

    splash.finished.connect(on_splash_finished)
    splash.start()

    
    QtCore.QTimer.singleShot(50, boot)

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
