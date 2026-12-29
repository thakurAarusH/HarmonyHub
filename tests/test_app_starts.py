"""Builds the real window without a screen and feeds it the demo signal."""
import time

import pytest

pytest.importorskip("PyQt5")
from PyQt5 import QtCore, QtWidgets

from app.ui.main_window import NAV_ITEMS, MainWindow
from app.ui.pages.about_page import AboutPage
from app.ui.pages.live_workspace import LiveWorkspacePage
from app.ui.pages.recordings_page import RecordingsPage
from app.ui.pages.settings_page import SettingsPage
from app.ui.pages.song_id_page import SongIdentifierPage
from app.ui.pages.tuner_page import TunerPage
from app.ui.theme import build_stylesheet
from app.state import AppState
from app.workers.audio_engine import DEMO_PORT

PAGES = {
    "live": LiveWorkspacePage, "tuner": TunerPage, "song_id": SongIdentifierPage,
    "recordings": RecordingsPage, "settings": SettingsPage, "about": lambda _state: AboutPage(),
}


@pytest.fixture(scope="session")
def qapp():
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app.setStyleSheet(build_stylesheet())
    return app


@pytest.fixture
def state(qapp, tmp_path, monkeypatch):
    # keep the user's real settings and logs out of it
    real = QtCore.QSettings
    settings = real(str(tmp_path / "settings.ini"), real.IniFormat)
    settings.setValue("logging", False)
    monkeypatch.setattr(QtCore, "QSettings", lambda *a: settings)
    app_state = AppState()
    yield app_state
    app_state.disconnect_engine()


def test_every_page_opens_and_shows_live_audio(qapp, state):
    assert set(PAGES) == {key for key, _icon, _label in NAV_ITEMS}
    window = MainWindow(state)
    for key, build in PAGES.items():
        window.register_page(key, build(state))
    window.show()

    notes, chunks = [], []
    state.pitch_changed.connect(lambda _f, note, _c, _ce: notes.append(note))
    state.samples_ready.connect(chunks.append)
    state.connect_engine(DEMO_PORT, 0)

    for key in PAGES:
        window.show_page(key)
        end = time.monotonic() + 0.3
        while time.monotonic() < end:
            qapp.processEvents()
            time.sleep(0.005)
        assert not window.grab().isNull()

    assert state.is_connected and state.is_demo
    assert len(chunks) > 20
    assert "E2" in notes               # the demo opens with a low E string
    state.disconnect_engine()
    assert not state.is_connected
    window.close()


def test_settings_are_remembered(state):
    state.set_reference_pitch(432.0)
    state.set_noise_reduction_enabled(False)
    again = AppState()
    assert again.reference_pitch_hz == 432.0
    assert again.noise_reduction_enabled is False
