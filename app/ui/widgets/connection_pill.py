from PyQt5 import QtCore

from app.state import AppState
from app.ui.widgets.indicators import StatusPill


class ConnectionPill(StatusPill):
    """Status pill that tracks the audio source on its own."""

    def __init__(self, app_state: AppState, parent=None):
        super().__init__("Disconnected", "error", parent=parent)
        self.app_state = app_state
        app_state.connection_changed.connect(lambda _c: self.refresh())
        app_state.engine_ready.connect(self.refresh)
        app_state.engine_lost.connect(self.refresh)
        self._refresh_timer = QtCore.QTimer(self)
        self._refresh_timer.timeout.connect(self.refresh)
        self._refresh_timer.start(1000)
        self.refresh()

    def refresh(self):
        s = self.app_state
        if s.engine is None:
            self.set_state("Disconnected", "error", pulsing=False)
        elif s.is_connected:
            label = "Demo signal" if s.is_demo else f"ESP32 · {s.engine.source.port}"
            self.set_state(label, "good", pulsing=False)
        else:
            details = s.connection_details()
            self.set_state(details["state"] + "…", "warn", pulsing=True)
