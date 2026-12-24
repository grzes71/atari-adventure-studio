"""Sound in the preview, with a card that exists only in the test."""

import array
import sys

import pytest

from adventure_studio.emulator import SOUND_RATE
from adventure_studio.preview.audio import LATENCY, Speaker
from adventure_studio.preview.window import PreviewWindow
from test_preview import session  # noqa: F401
from test_window import app  # noqa: F401


class Card:
    """What sounddevice.RawOutputStream does, without the device; `pull` is the device's own rhythm."""

    def __init__(self, callback):
        self.callback, self.active = callback, True

    def pull(self, samples=441) -> array.array:
        data = bytearray(b"\x11" * samples * 2)
        self.callback(data, samples, None, None)
        return array.array("h", bytes(data))

    def abort(self):
        self.active = False

    close = abort


@pytest.fixture
def cards():
    return []


@pytest.fixture
def speaker(cards):
    def open_card(callback):
        cards.append(Card(callback))
        return cards[-1]

    return Speaker(open_card)


def tone(number, samples=884):
    return array.array("h", [number] * samples).tobytes()


@pytest.mark.parametrize("pal, length", [(True, 884), (False, 736)])
def test_frame_brings_its_sound(session, pal, length):  # noqa: F811
    session.pal = pal
    session.restart()
    lengths = [len(session.step().sound) // 2 for _ in range(50)]
    assert all(abs(one - length) <= 2 for one in lengths)


def test_samples_come_out_in_order(speaker, cards):
    for number in range(1, 5):
        speaker.play(tone(number))
        if number > 2:
            cards[0].pull(884)
    heard = cards[0].pull(884)
    assert set(heard) == {3}
    assert set(cards[0].pull(800)) == {4}


def test_empty_buffer_is_silence_and_waits_for_a_reserve(speaker, cards):
    speaker.play(tone(5))
    assert set(cards[0].pull()) == {0}  # one frame is not enough to begin
    speaker.play(tone(6))
    assert set(cards[0].pull(884)) == {5}
    assert set(cards[0].pull(884)) == {6}
    assert set(cards[0].pull()) == {0}
    speaker.play(tone(7))
    assert set(cards[0].pull()) == {0}


def test_buffer_is_short(speaker, cards):
    for number in range(100):  # the card is slower than the game
        speaker.play(tone(number + 1))
    waiting = 0
    while any(heard := cards[0].pull(100)):
        assert min(filter(None, heard)) > 90  # the oldest sound was dropped
        waiting += 100
    assert waiting <= LATENCY * SOUND_RATE + 100 and LATENCY <= 0.1


def test_a_slightly_fast_game_makes_no_gaps(speaker, cards):
    """A PAL frame lasts 1/50 s here and brings 884 samples, 2 more than the card plays."""
    for _ in range(3000):
        speaker.play(tone(9))
        heard = cards[0].pull(882)
        assert speaker.waiting < LATENCY * SOUND_RATE * 0.9
    assert set(heard) == {9}


def test_stop_is_immediate(speaker, cards):
    speaker.play(tone(1))
    speaker.play(tone(1))
    speaker.stop()
    assert set(cards[0].pull()) == {0}


def test_no_sound_card():
    def broken(callback):
        raise OSError("PortAudio library not found")

    speaker = Speaker(broken)
    assert speaker.problem is None
    speaker.play(tone(1))
    speaker.play(tone(1))
    speaker.stop()
    assert "Nie ma dźwięku" in speaker.problem and "PortAudio" in speaker.problem


def test_card_disappears(speaker, cards):
    speaker.play(tone(1))
    cards[0].active = False
    speaker.play(tone(1))
    assert "Nie ma dźwięku" in speaker.problem
    speaker.play(tone(1))
    assert len(cards) == 1  # no attempts at every frame
    speaker.close()
    speaker.play(tone(1))  # the next start of a game tries again
    assert len(cards) == 2 and speaker.problem is None


# --- the window ------------------------------------------------------------


@pytest.fixture
def window(app, mini, speaker, tmp_path, monkeypatch):  # noqa: F811
    from adventure_studio.preview.session import Session

    window = PreviewWindow(Session(mini), speaker=speaker)
    window.clock.stop()
    window.sound_action.setChecked(True)
    yield window
    window.close()


def play_frames(window, count=3):
    for _ in range(count):
        assert window.advance()


def test_window_plays_and_pauses(window, cards):
    play_frames(window)
    assert window.speaker.waiting > 2000
    window.pause_action.trigger()
    assert window.speaker.waiting == 0
    play_frames(window)
    assert window.speaker.waiting == 0  # the frozen frame is not repeated
    window.pause_action.trigger()
    play_frames(window)
    assert window.speaker.waiting > 2000


def test_restart_and_close_are_silent(window, cards):
    play_frames(window)
    window.restart(None)
    window.clock.stop()
    assert window.speaker.waiting == 0
    play_frames(window)
    window.close()
    assert window.speaker.waiting == 0 and not cards[-1].active


def test_sound_can_be_switched_off_for_good(window, mini, speaker):
    from adventure_studio.preview.session import Session

    play_frames(window)
    window.sound_action.trigger()
    assert speaker.waiting == 0
    play_frames(window)
    assert speaker.waiting == 0
    other = PreviewWindow(Session(mini), start=False, speaker=speaker)
    assert not other.sound_action.isChecked()
    other.sound_action.trigger()
    other.close()
    third = PreviewWindow(Session(mini), start=False, speaker=speaker)
    assert third.sound_action.isChecked()
    third.close()


def test_window_says_why_it_is_silent(app, mini):  # noqa: F811
    from adventure_studio.preview.session import Session

    def broken(callback):
        raise OSError("brak karty")

    window = PreviewWindow(Session(mini), speaker=Speaker(broken))
    window.sound_action.setChecked(True)
    window.clock.stop()
    play_frames(window)
    assert "brak karty" in window.statusBar().currentMessage()
    window.close()


def test_problem_goes_away_when_the_sound_is_back(window, cards):
    play_frames(window)
    cards[-1].active = False
    play_frames(window)
    assert "Nie ma dźwięku" in window.statusBar().currentMessage()
    window.restart(None)
    window.clock.stop()
    play_frames(window)
    assert len(cards) == 2 and window.statusBar().currentMessage() == ""


class Library:
    """What this program uses of sounddevice: the list of devices is as old as the last _initialize()."""

    def __init__(self):
        self.plugged, self.known, self.streams, self.ended = False, False, [], 0
        library = self

        class RawOutputStream(Card):
            closed = False

            def __init__(self, callback, **_):
                if not (library.known and library.plugged):
                    raise OSError("brak urządzenia")
                super().__init__(callback)
                library.streams.append(self)

            def start(self):
                pass

            def close(self):
                self.active, self.closed = False, True

        self.RawOutputStream = RawOutputStream

    def _terminate(self):
        assert all(stream.closed for stream in self.streams)
        self.ended += 1

    def _initialize(self):
        self.known = self.plugged


@pytest.fixture
def library(monkeypatch):
    library = Library()
    monkeypatch.setitem(sys.modules, "sounddevice", library)
    return library


def test_a_card_plugged_in_later_is_found(library):
    speaker = Speaker()
    speaker.play(tone(1))
    assert speaker.problem
    library.plugged = True
    speaker.close()
    speaker.play(tone(1))
    assert speaker.problem is None and speaker.waiting
    speaker.close()


def test_looking_for_a_card_leaves_the_other_speaker_alone(library):
    library.plugged = library.known = True
    first, second = Speaker(), Speaker()
    first.play(tone(1))
    library.known = False
    second.play(tone(1))
    assert second.problem and library.ended == 0
    library.streams[0].active = False  # this one was unplugged
    second.close()
    second.play(tone(1))
    assert second.problem is None and library.ended == 1
    first.play(tone(1))
    assert first.problem
    first.close()
    second.close()
