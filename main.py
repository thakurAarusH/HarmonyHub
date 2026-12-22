import sys
import argparse
import traceback

from PyQt5 import QtWidgets, QtCore

from app.ui.theme import build_stylesheet
from app.ui.splash_screen import SplashScreen
from app.ui.main_window import MainWindow
from app.state import AppState
from app.config import DEFAULT_BAUD_RATE
from app.workers.audio_engine import DEMO_PORT


def _parse_args():
    parser = argparse.ArgumentParser(description="HarmonyHub")
    parser.add_argument("--port", default=None,
                        help="Serial port of the ESP32, e.g. /dev/ttyUSB0 (default: last used, or auto-detect)")
    parser.add_argument("--baud", type=int, default=None,
                        help=f"Serial baud rate (default {DEFAULT_BAUD_RATE})")
    parser.add_argument("--demo", action="store_true",
                        help="Use the built-in demo signal instead of the ESP32")
    parser.add_argument("--no-connect", action="store_true",
                        help="Start without opening any audio source")
    args, _unknown = parser.parse_known_args()
    return args


def _wire_pages(window: MainWindow, app_state: AppState):
    from app.ui.pages.live_workspace import LiveWorkspacePage
    from app.ui.pages.tuner_page import TunerPage
    from app.ui.pages.song_id_page import SongIdentifierPage
    from app.ui.pages.recordings_page import RecordingsPage
    from app.ui.pages.settings_page import SettingsPage
    from app.ui.pages.about_page import AboutPage

    pages = [
        ("live", lambda: LiveWorkspacePage(app_state)),
        ("tuner", lambda: TunerPage(app_state)),
        ("song_id", lambda: SongIdentifierPage(app_state)),
        ("recordings", lambda: RecordingsPage(app_state)),
        ("settings", lambda: SettingsPage(app_state)),
        ("about", lambda: AboutPage()),
    ]
    for key, build in pages:
        try:
            window.register_page(key, build())
        except Exception:
            # keep the rest of the app usable; the placeholder says to check here
            print(f"[HarmonyHub] failed to build page '{key}':", file=sys.stderr)
            traceback.print_exc()


def _build_app_state(args) -> AppState:
    app_state = AppState()
    if args.demo:
        app_state.connect_engine(DEMO_PORT, 0)
    elif not args.no_connect:
        port = args.port or app_state.serial_port
        if port == DEMO_PORT:
            port = "auto"
        app_state.connect_engine(port, args.baud or app_state.baud_rate)
    return app_state


def main():
    args = _parse_args()

    QtCore.QCoreApplication.setAttribute(QtCore.Qt.AA_EnableHighDpiScaling, True)
    QtCore.QCoreApplication.setAttribute(QtCore.Qt.AA_UseHighDpiPixmaps, True)
    app = QtWidgets.QApplication(sys.argv)
    app.setStyleSheet(build_stylesheet())
    app.setApplicationName("HarmonyHub")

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
        boot_state["app_state"] = app_state   # kept alive for the lifetime of the app
        app.aboutToQuit.connect(app_state.disconnect_engine)

        window = MainWindow(app_state)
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
