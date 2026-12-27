"""Music of the title screen: Music DSL of atari-music-composer turned into data for its 6502 player.

The language: https://github.com/grzes71/atari-music-composer/blob/main/docs/reference/music-dsl.md
The data is what `export_mads_asm(..., format_version=2)` of that project gives, byte for byte.
"""

from __future__ import annotations

import math
import re
import shlex
from dataclasses import dataclass, field

CLOCK = 1773447 / 28  # Hz, what POKEY counts at PAL
FRAMES = 50  # a second
LOWEST = 0xFE  # the largest divider; $FF ends a track
CHANNELS = 4
MAX_SEQUENCE = 127  # the player's index is one byte and counts by two
MAX_INSTRUMENTS = 32
MAX_STEPS = 255  # of one note
PURE, NOISE, POLY4 = 0xA0, 0x80, 0xC0
JOINED = 0x10  # AUDCTL: channels 1 and 2 are one with a 16-bit divider
TEMPOS = (80, 6), (110, 5), (145, 4), (250, 3)  # up to this BPM, a step lasts this many frames
PROGRAM_CHANGE = 0, 0, 1
VERSION = 2
NO_MACRO = 0xFF

# Words in the name of an instrument or in its character; the first that fits decides about the sound:
# distortion, then attack, decay, sustain and release.
CHARACTERS = (
    ("kick tom thud", (POLY4, 0, 4, 6, 3)),
    ("percussion perc noise drum snare hihat hat cymbal clap shake", (NOISE, 0, 3, 8, 2)),
    ("bass", (POLY4, 0, 4, 11, 2)),
    ("dark pad drone", (PURE, 2, 6, 10, 4)),
    ("echo delay", (PURE, 1, 3, 8, 3)),
    ("harm chord counter", (PURE, 1, 3, 9, 2)),
    ("bell ornament arp high", (PURE, 0, 2, 14, 1)),
    ("", (PURE, 1, 3, 13, 2)),
)
SOUND = {"dist": 0, "distortion": 0, "att": 1, "attack": 1, "dec": 2, "decay": 2, "sus": 3, "sustain": 3,
         "rel": 4, "release": 4}
SEMITONES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
RESTS = {"R", "REST", "-", "OFF", "SIL"}
IGNORED = {"AUTHOR", "KEY", "MODE"}
DIRECTIVES = {"TITLE", *IGNORED, "BPM", "CHANNELS", "BASS", "BASS16", "LOOP", "SEQUENCE", "FORM", "INSTRUMENT"}


class MusicError(ValueError):
    """A mistake in the file; the message says in which line."""


@dataclass(frozen=True)
class Song:
    """A song ready to be placed in memory."""

    title: str
    seconds: int  # of the whole sequence
    low_notes: int  # notes too low for the Atari, which plays them higher
    loop: int  # number in the sequence
    frames: int  # of one step
    audctl: int
    instruments: tuple[tuple[int, ...], ...]
    first: tuple[int, ...]  # the instrument of every channel at the beginning
    sequence: tuple[int, ...]
    patterns: tuple[tuple[bytes, ...], ...]  # the tracks

    def data(self, address: int) -> bytes:
        """The song as the player reads it, for this place in memory."""
        def words(*values: int) -> bytes:
            return b"".join(value.to_bytes(2, "little") for value in values)

        count = len(self.instruments)
        macros = address + 6 + 8 + 12 * count
        sequence = macros + 2
        place, places, body = sequence + 2 * len(self.sequence) + 2, [], b""
        for tracks in self.patterns:
            places.append(place)
            starts = [place + 8 + sum(map(len, tracks[:number])) for number in range(CHANNELS)]
            block = words(*starts) + b"".join(tracks)
            body += block
            place += len(block)
        rows = [bytes(column) for column in zip(*self.instruments)]
        rows += [bytes(count), bytes([NO_MACRO] * count), bytes(5 * count)]  # without modulation, macros, vibrato
        return b"".join((
            bytes([self.frames, self.audctl]), words(address + 6, sequence),
            bytes([VERSION, count, *self.first]), words(macros), *rows, words(0),
            words(*(places[number] for number in self.sequence), 0xFFFF), body))


@dataclass(frozen=True)
class _Note:
    pitch: int | None  # MIDI number; None is a rest
    steps: int
    volume: int = 0


@dataclass
class _Pattern:
    line: int
    length: int | None = None
    notes: dict[int, list[_Note]] = field(default_factory=dict)  # by channel, from 1
    instruments: dict[int, str] = field(default_factory=dict)

    @property
    def steps(self) -> int:
        longest = max((sum(note.steps for note in notes) for notes in self.notes.values()), default=0)
        return self.length or longest or 16


def parse_music(text: str) -> Song:
    """Read a song in Music DSL; MusicError tells what is wrong with it."""
    return _Parser().read(text)


class _Parser:
    def __init__(self):
        self.line = 0
        self.title, self.bpm, self.channels, self.joined, self.loop = "", 120, CHANNELS, False, 0
        self.sequence: list[str] = []
        self.instruments: dict[str, tuple[int, ...]] = {}
        self.basses: set[str] = set()  # instruments that turn into a pure tone on joined channels
        self.patterns: dict[str, _Pattern] = {}
        self.pattern: _Pattern | None = None
        self.channel = 0
        self.volume = 14

    def fail(self, message: str, line: int | None = None):
        raise MusicError(f"wiersz {line or self.line}: {message}")

    def number(self, text: str, name: str, low: int, high: int) -> int:
        if not re.fullmatch(r"[0-9]{1,5}", text) or not low <= int(text) <= high:
            self.fail(f"{name} musi być liczbą od {low} do {high}, a jest „{text}”")
        return int(text)

    # --- lines ---------------------------------------------------------------

    def read(self, text: str) -> Song:
        for self.line, raw in enumerate(text.splitlines(), 1):
            line = _without_comment(raw).strip()
            if not line:
                continue
            words = line.split()
            word = re.match(r"\w*", line)[0].upper()
            if line.startswith("["):
                self._pattern(line)
            elif re.fullmatch("CH[0-9]+", words[0].upper()):
                self._channel(words)
            elif self.channel and word not in DIRECTIVES:
                self._notes(words)
            else:
                self._directive(line, word)
        return self._song()

    def _pattern(self, line: str) -> None:
        found = re.fullmatch(r"\[(?:PATTERN\s+)?(\w+)((?:\s+\w+=\S+)*)\s*\]", line, re.ASCII)
        if not found:
            self.fail("nagłówek wzorca musi mieć postać [PATTERN nazwa]")
        name = found[1]
        if name in self.patterns:
            self.fail(f"wzorzec {name} jest już w wierszu {self.patterns[name].line}")
        self.pattern, self.channel = _Pattern(self.line), 0
        self.patterns[name] = self.pattern
        for option in found[2].split():
            key, _, value = option.partition("=")
            if key.lower() in ("len", "length", "length_steps"):
                self.pattern.length = self.number(value, "długość wzorca", 1, 99999)

    def _channel(self, words: list[str]) -> None:
        number = self.number(words[0][2:], "numer kanału", 1, CHANNELS)
        if self.pattern is None:
            self.fail(f"kanał {number} jest poza wzorcem; przed nim musi być [PATTERN nazwa]")
        if number in self.pattern.notes:
            self.fail(f"kanał {number} jest w tym wzorcu drugi raz")
        self.channel, self.volume, instrument = number, 14, f"ch{number}"
        rest = words[1:]
        while rest and "/" not in rest[0]:
            word = rest.pop(0)
            if re.fullmatch("[Vv][0-9]+", word):
                self.volume = self.number(word[1:], "głośność", 0, 15)
            else:
                instrument = word.lower()
        self.pattern.notes[number], self.pattern.instruments[number] = [], instrument
        self._notes(rest)

    def _notes(self, words: list[str]) -> None:
        for word in words:
            found = re.fullmatch(r"([A-Za-z0-9#-]+)/([0-9]+)(?::([0-9]+))?", word)
            if not found:
                self.fail(f"„{word}” nie jest nutą; nuta wygląda tak: C#4/8 albo C#4/8:12, a pauza R/8")
            steps = self.number(found[2], "długość nuty", 1, MAX_STEPS)
            volume = self.volume if found[3] is None else self.number(found[3], "głośność", 0, 15)
            pitch = self._pitch(found[1].upper())
            self.pattern.notes[self.channel].append(_Note(pitch, steps, 0 if pitch is None else volume))

    def _pitch(self, name: str) -> int | None:
        if name in RESTS:
            return None
        found = re.fullmatch("([A-G])([#B]?)-?([0-9])", name)
        if not found:
            self.fail(f"nieznana nuta „{name}”")
        return 12 * (int(found[3]) + 1) + SEMITONES[found[1]] + {"#": 1, "B": -1, "": 0}[found[2]]

    def _directive(self, line: str, word: str) -> None:
        self.channel = 0
        try:
            values = shlex.split(line)[1:]
        except ValueError:
            self.fail("brakuje cudzysłowu")
        if word not in DIRECTIVES:
            self.fail(f"nieznane polecenie „{line.split()[0]}”")
        if word == "BASS16":
            self.joined = True
        elif word == "BASS":
            self.joined = not values or values[0].upper() not in ("8", "8BIT", "FALSE", "NO", "OFF")
        elif not values:
            self.fail(f"po {word} brakuje wartości")
        elif word == "TITLE":
            self.title = " ".join(values)
        elif word == "BPM":
            self.bpm = self.number(values[0], "BPM", 40, 250)
        elif word == "CHANNELS":
            self.channels = self.number(values[0], "liczba kanałów", 1, CHANNELS)
        elif word == "LOOP":
            self.loop = self.number(values[0], "LOOP", 0, MAX_SEQUENCE - 1)
        elif word in ("SEQUENCE", "FORM"):
            self.sequence = values
        elif word == "INSTRUMENT":
            self._instrument(values[0].lower(), values[1:])

    def _instrument(self, name: str, options: list[str]) -> None:
        character, changes = name, {}
        for option in options:
            key, equals, value = option.partition("=")
            key = key.lower()
            if key in ("catalog", "cat", "catalog_id"):
                self.fail("instrumentów z katalogu (catalog=) program jeszcze nie obsługuje; użyj character=")
            elif key in ("char", "character"):
                character = value.lower()
            elif key in SOUND and SOUND[key] == 0:
                sound = re.fullmatch(r"(?:\$|0[xX])([0-9A-Fa-f]{1,2})|([0-9]{1,3})", value)
                number = -1 if not sound else int(sound[1], 16) if sound[1] else int(sound[2])
                if number not in range(0, 256, 32):
                    self.fail(f"{key} musi być jedną z wartości $00, $20, $40 … $E0, a jest „{value}”")
                changes[0] = number
            elif key in SOUND:
                changes[SOUND[key]] = self.number(value, key, 0, 15 if SOUND[key] == 3 else 255)
            elif not equals or key not in ("name", "title"):
                self.fail(f"nieznane ustawienie instrumentu „{option}”")
        self._add_instrument(name, character, changes)

    def _add_instrument(self, name: str, character: str, changes: dict[int, int]) -> None:
        words, sound = next(one for one in CHARACTERS if any(word in character for word in one[0].split() or [""]))
        self.instruments[name] = tuple(changes.get(number, value) for number, value in enumerate(sound))
        self.basses.discard(name)
        if words == "bass" and 0 not in changes:
            self.basses.add(name)

    # --- the song ------------------------------------------------------------

    def _song(self) -> Song:
        if not self.patterns:
            raise MusicError("w pliku nie ma żadnego wzorca [PATTERN nazwa]")
        sequence = self.sequence or list(self.patterns)
        for name in sequence:
            if name not in self.patterns:
                raise MusicError(f"SEQUENCE: nie ma wzorca {name}")
        if len(sequence) > MAX_SEQUENCE:
            raise MusicError(f"SEQUENCE ma {len(sequence)} wzorców; limit to {MAX_SEQUENCE}")
        if self.loop >= len(sequence):
            raise MusicError(f"LOOP {self.loop}: SEQUENCE ma tylko {len(sequence)} wzorców, liczonych od 0")
        for name, pattern in self.patterns.items():
            self._check_pattern(name, pattern)
            for instrument in pattern.instruments.values():
                if instrument not in self.instruments:
                    self._add_instrument(instrument, instrument, {})
        if len(self.instruments) > MAX_INSTRUMENTS:
            raise MusicError(f"{len(self.instruments)} instrumentów; limit to {MAX_INSTRUMENTS}")
        if self.joined:
            for name in self.basses:
                self.instruments[name] = (PURE, *self.instruments[name][1:])
        frames = next(frames for bpm, frames in TEMPOS if self.bpm <= bpm)
        steps = sum(self.patterns[name].steps for name in sequence)
        names = list(self.patterns)
        order = [names.index(name) for name in sequence]
        first, patterns, low = self._compile(order)
        return Song(self.title, round(steps * frames / FRAMES), low, self.loop, frames, JOINED if self.joined else 0,
                    tuple(self.instruments.values()) or (CHARACTERS[-1][1],), first, tuple(order), patterns)

    def _check_pattern(self, name: str, pattern: _Pattern) -> None:
        for channel, notes in pattern.notes.items():
            steps = sum(note.steps for note in notes)
            if steps > pattern.steps:
                self.fail(f"kanał {channel} wzorca {name} ma {steps} kroków, a length={pattern.length}", pattern.line)
            sounds = any(note.pitch is not None for note in notes)
            if sounds and channel > self.channels:
                self.fail(f"wzorzec {name} używa kanału {channel}, a CHANNELS to {self.channels}", pattern.line)
            if sounds and channel == 2 and self.joined:
                self.fail(f"wzorzec {name}: przy BASS 16BIT kanał 2 musi być pusty, bo gra razem z kanałem 1", pattern.line)

    def _compile(self, order: list[int]) -> tuple[tuple[int, ...], tuple[tuple[bytes, ...], ...], int]:
        """The first instruments, the tracks of the patterns and the number of notes that are too low.

        The player remembers a channel's instrument, so a track sets it only when it may be another one:
        the song is followed to the end and once more from its loop point.
        """
        numbers, patterns = list(self.instruments), list(self.patterns.values())
        used = []  # by pattern and channel; None when the channel is silent there
        for pattern in patterns:
            used.append([numbers.index(pattern.instruments[channel])
                         if any(note.pitch is not None for note in pattern.notes.get(channel, [])) else None
                         for channel in range(1, CHANNELS + 1)])
        if self.joined:
            for row in used:
                row[1] = row[0]
        first = tuple(next((row[channel] for row in used if row[channel] is not None), 0) for channel in range(CHANNELS))
        before = [[set() for _ in range(CHANNELS)] for _ in patterns]
        now = list(first)
        for number in order + order[self.loop :]:
            for channel in range(CHANNELS):
                before[number][channel].add(now[channel])
                if used[number][channel] is not None:
                    now[channel] = used[number][channel]
        tracks, low = [], 0
        for number, pattern in enumerate(patterns):
            row = []
            for channel in range(CHANNELS):
                source = 1 if self.joined and channel < 2 else channel + 1
                instrument = used[number][channel]
                change = instrument if before[number][channel] != {instrument} else None
                notes = pattern.notes.get(source, [])
                sound = None if instrument is None else list(self.instruments.values())[instrument][0]
                row.append(self._track(notes, pattern.steps, channel, sound, change))
                if sound is not None and sound & 0xE0 != POLY4 and not (self.joined and channel < 2):
                    low += sum(note.pitch is not None and _divider(note.pitch) > LOWEST for note in notes)
            tracks.append(tuple(row))
        return first, tuple(tracks), low

    def _track(self, notes: list[_Note], steps: int, channel: int, sound: int | None, change: int | None) -> bytes:
        track, left = bytearray(), steps - sum(note.steps for note in notes)
        rests = [_Note(None, min(MAX_STEPS, left - start)) for start in range(0, left, MAX_STEPS)]
        for note in [*notes, *rests]:
            if note.pitch is None:
                track += bytes([0, note.steps, 0])
                continue
            if change is not None:
                track += bytes([*PROGRAM_CHANGE, change])
                change = None
            volume = note.volume
            if self.joined and channel < 2:  # the second one is heard
                divider = min(_divider(note.pitch), 0xFFFF)
                pitch, volume = (divider >> 8, volume) if channel else (min(divider & 255, LOWEST), 0)
            elif sound & 0xE0 == POLY4:
                pitch = _poly4(note.pitch)
            else:
                pitch = max(0, min(_divider(note.pitch), LOWEST))
            track += bytes([pitch, note.steps, volume])
        return bytes(track + b"\xFF")


def _without_comment(line: str) -> str:
    """A sharp is not a comment, because it is not after a space."""
    quoted = False
    for place, char in enumerate(line):
        if char == '"':
            quoted = not quoted
        elif char == "#" and not quoted and (place == 0 or line[place - 1].isspace()):
            return line[:place]
    return line


def _hertz(pitch: int) -> float:
    return 440 * 2 ** ((pitch - 69) / 12)


def _divider(pitch: int) -> int:
    return round(CLOCK / (2 * _hertz(pitch))) - 1


def _poly4(pitch: int) -> int:
    """This tone repeats every 15 periods, and falls silent or jumps when they divide by 3 or 5."""
    wanted = _hertz(pitch)
    return min((divider for divider in range(LOWEST + 1) if (divider + 1) % 3 and (divider + 1) % 5),
               key=lambda divider: abs(math.log2(CLOCK / (15 * (divider + 1)) / wanted)))
