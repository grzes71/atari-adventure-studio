# Etap 2: okno podglądu — plan wdrożenia

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `aas preview KATALOG` otwiera w systemach Windows i Linux okno, w którym gra się w grę klawiaturą i widzi jej flagi, zmienne i ekwipunek.

**Architecture:** Okno PySide6 co klatkę wysyła joystick do procesu z libatari800 i dostaje obraz oraz bajty stanu. Logika podglądu (sesja, dekodowanie stanu, klawisze) nie zna Qt i ma własne testy. Narzędzia i paczkę dla Windows buduje skrypt w systemie Linux.

**Tech Stack:** Python 3.11+, PySide6-Essentials 6.12, libatari800 z atari800 5.2.0, MADS 2.1.9, pytest 9; do paczki mingw-w64, Free Pascal i Python 3.13 z NuGet.

**Spec:** `docs/superpowers/specs/2026-12-24-atari-adventure-studio-design.md`

## Wynik próby z 24 grudnia 2026

- `libatari800` kompiluje się przez mingw-w64 do `atari800.dll` (1 MB) po zmianie jednego wiersza: w `src/libatari800/libatari800.h` warunek `#ifndef ULONG` musi brzmieć `#if !defined(ULONG) && !defined(HAVE_WINDOWS_H)`.
- MADS 2.1.9 kompiluje się skrośnie: `fpc -Twin64 -Px86_64`, pakiety `fp-units-win-rtl-3.2.2` i `fp-units-win-base-3.2.2`. Gotowe pliki w repozytorium MADS to starsze wersje 2.1.7 i 2.1.8.
- Wszystkie 175 testów etapu 1 przeszło na Pythonie 3.13 dla Windows uruchomionym w Wine. Klatka z obrazem zajmuje tam około 4 ms, a budżet to 16,7 ms.
- Prawdziwego systemu Windows nie było w próbie.

## Global Constraints

- Podgląd uruchamia prawdziwy `.xex`. Silnika gry nie powiela się w Pythonie.
- Cel gry bez zmian: Atari z 64 KB, PAL i NTSC.
- Każdy błąd projektu to `ProjectError` z nazwą pliku i elementu, po polsku; okno pokazuje go w pasku i działa dalej.
- Adresy stanu pochodzą tylko z `src/adventure_studio/abi.py`.
- Nazwy narzędzi: Linux `.tools/mads`, `.tools/libatari800.so`; Windows `mads.exe`, `atari800.dll`. Zmienne `AAS_MADS` i `AAS_LIBATARI800` mają pierwszeństwo.
- Program działa z katalogu ze spacjami i polskimi znakami w nazwie.
- Teksty okna są po polsku.

## Review Focus

1. Okno traci fokus przy wciśniętym klawiszu: klawisze zostają zwolnione, a kursor nie jedzie dalej (zadanie 4).
2. Bardzo krótkie naciśnięcie między dwiema klatkami: gra je widzi (zadanie 4).
3. Błąd w JSON w trakcie gry: okno pokazuje komunikat, poprzednia gra działa dalej, a po poprawce wczytuje się nowa (zadanie 6).
4. Zamknięcie okna lub padnięcie emulatora: nie zostaje osierocony proces, a okno pokazuje błąd zamiast znikać (zadania 4 i 5).
5. Ścieżka projektu ze spacją i polskimi znakami w Windows (zadania 2 i 8).

## Struktura plików

| Plik | Odpowiedzialność |
| --- | --- |
| `src/adventure_studio/emulator.py` | Dochodzi `step` i nazwy narzędzi zależne od systemu |
| `src/adventure_studio/builder.py` | Dochodzi start z wybranej lokacji |
| `src/adventure_studio/game_state.py` | Bajty stanu ↔ nazwy z projektu |
| `src/adventure_studio/preview/keys.py` | Klawisze → joystick |
| `src/adventure_studio/preview/session.py` | Budowanie, uruchamianie i odświeżanie gry, bez Qt |
| `src/adventure_studio/preview/window.py` | Okno, ekran i panel stanu |
| `tools/build_windows_tools.sh` | `atari800.dll` i `mads.exe` |
| `tools/package_windows.sh` | Paczka `.zip` dla Windows |

---

### Task 1: Drobiazgi z etapu 1

**Files:** Modify: `engine/input.asm`, `src/adventure_studio/model.py`; Test: `tests/test_panel.py`, `tests/test_model.py`

- [ ] **Step 1: Testy.**
  - `test_push_interrupted_by_a_text_does_not_move_the_cursor`: wychylenie zaczęte tuż przed SAY i puszczone w trakcie tekstu nie zmienia `CUR_X` po jego zamknięciu.
  - `test_repeated_verb_is_rejected`: dwa razy „Użyj” → `ProjectError` z elementem „Użyj”.
  - `test_too_many_object_states_are_rejected`: 63 stany → `ProjectError`; 62 przechodzą.
- [ ] **Step 2:** `pytest tests/test_panel.py tests/test_model.py` → 3 nowe testy FAIL.
- [ ] **Step 3:** `tick` zeruje `held_frames`, gdy nie wywołuje `move_cursor`. W modelu dodaj `MAX_STATES = 62` i sprawdzenie powtórzeń.
- [ ] **Step 4:** Testy → PASS. Commit: `fix: stale taps, repeated verbs, object state limit`.

### Task 2: Narzędzia dla Windows

**Files:** Create: `tools/build_windows_tools.sh`; Modify: `src/adventure_studio/emulator.py`, `src/adventure_studio/builder.py`, `.gitignore`; Test: `tests/test_emulator.py`

**Interfaces — Produces:** `tool_names(platform: str) -> tuple[str, str]` zwraca `("mads.exe", "atari800.dll")` dla `win32` i `("mads", "libatari800.so")` dla pozostałych. Skrypt zapisuje oba pliki w `.tools/windows/`.

- [ ] **Step 1: Testy.** `test_tool_names` dla `win32` i `linux`. `test_project_path_with_spaces_and_polish_letters`: kopia `mini` w katalogu `Moja gra ąę` buduje się i uruchamia.
- [ ] **Step 2:** `pytest tests/test_emulator.py` → FAIL.
- [ ] **Step 3:** Dodaj `tool_names` i użyj go w `find_mads` i `find_libatari800`. W Windows uruchamiaj MADS z `subprocess.CREATE_NO_WINDOW`. Skrypt używa tych samych wersji źródeł co `build_mads.sh` i `build_libatari800.sh` oraz poprawki z próby.
- [ ] **Step 4:** Testy → PASS. Uruchom skrypt; `file .tools/windows/*` → oba pliki PE32+ x86-64.
- [ ] **Step 5:** Commit: `feat: tools for Windows`.

### Task 3: Jedna klatka i stan gry

**Files:** Create: `src/adventure_studio/game_state.py`; Modify: `src/adventure_studio/emulator.py`, `src/adventure_studio/player.py`; Test: `tests/test_game_state.py`, `tests/test_emulator.py`

**Interfaces — Produces:**
- `Emulator.step(dx: int, dy: int, fire: bool) -> Frame`, gdzie `Frame(pixels: bytes, state: bytes)`; `state` to 183 bajty od `$A000`. `Emulator.palette: list[int]` pobierana raz przy starcie.
- `GameState.read(state: bytes, project: Project) -> GameState` z polami `room: str`, `mode: str`, `hero: tuple[int, int]`, `flags: dict[str, bool]`, `vars: dict[str, int]`, `items: dict[str, str | None]` (nazwa lokacji, `"ekwipunek"` albo `None`).
- `flag_poke(project, name, value, state) -> tuple[int, bytes]`, `var_poke(project, name, value)`, `item_poke(project, name, place)`; adres i bajty dla `Emulator.poke`.

- [ ] **Step 1: Testy.** Stan po otwarciu drzwi i podniesieniu klucza w `mini` ma `flags["otwarte"]`, `items["klucz"] == "ekwipunek"`. Flaga 15 leży w drugim bajcie. Każdy `*_poke` wykonany w emulatorze i odczytany przez `GameState.read` daje ustawioną wartość, a sąsiednie flagi się nie zmieniają. `step` oddaje 384 × 240 bajtów i ten sam obraz co `screenshot`.
- [ ] **Step 2:** `pytest tests/test_game_state.py tests/test_emulator.py` → FAIL.
- [ ] **Step 3:** Napisz moduł. `Player` korzysta z `GameState` zamiast własnego dekodowania.
- [ ] **Step 4:** Testy → PASS. Commit: `feat: frame step and named game state`.

### Task 4: Sesja podglądu i klawisze

**Files:** Create: `src/adventure_studio/preview/{__init__,keys,session}.py`; Modify: `src/adventure_studio/builder.py`; Test: `tests/test_preview.py`, `tests/test_build.py`

**Interfaces — Produces:**
- `build(root: Path, start_room: str | None = None) -> BuildResult`. Podana lokacja zastępuje `start.room`; bohater staje w środku pierwszej strefy ruchu. Wynik trafia do `build/podglad.xex`, więc nie nadpisuje gry do wydania.
- `Keys.press(name)`, `Keys.release(name)`, `Keys.release_all()`, `Keys.next_frame() -> tuple[int, int, bool]`. Nazwy: `left right up down fire`. Naciśnięcie trwa co najmniej 2 klatki; przeciwne kierunki się znoszą.
- `Session(root: Path)`: `restart(room: str | None = None)`, `step() -> Frame`, `keys: Keys`, `project: Project`, `frame_time: float` (1/50 lub 1/60 s), `pal: bool`, `paused: bool`, `close()`. `restart` buduje nową grę, zanim zamknie starą; błąd zostawia starą.

- [ ] **Step 1: Testy.**
  - `test_starts_in_the_chosen_room`: `build(mini, "sien")` → `ROOM` to `sien`, bohater w strefie ruchu.
  - `test_short_press_reaches_the_game`: `press("fire")` i `release("fire")` przed klatką otwierają drzwi pod kursorem.
  - `test_release_all_stops_the_cursor`.
  - `test_failed_restart_keeps_the_old_game`: zepsuty JSON → `ProjectError`, a `step()` nadal działa.
  - `test_close_ends_the_process`: po `close()` proces emulatora nie żyje.
- [ ] **Step 2:** `pytest tests/test_preview.py tests/test_build.py` → FAIL.
- [ ] **Step 3:** Napisz moduły.
- [ ] **Step 4:** Testy → PASS. Commit: `feat: preview session`.

### Task 5: Okno

**Files:** Create: `src/adventure_studio/preview/window.py`; Modify: `src/adventure_studio/cli.py`, `pyproject.toml`; Test: `tests/test_window.py`, `tests/conftest.py`

**Interfaces — Produces:** polecenie `aas preview KATALOG [--room LOKACJA]`; `PreviewWindow(session: Session)`.

- Ekran: środkowe 336 × 240 pikseli, skalowane z zachowaniem proporcji, bez rozmywania.
- Sterowanie: strzałki lub WSAD; przycisk to spacja lub Enter. Zegar `Qt.PreciseTimer` trzyma 50 lub 60 klatek; po zacięciu nie nadrabia więcej niż 3 klatek.
- Pasek: lista lokacji, „Od początku”, „Wczytaj ponownie” (F5), „Pauza” (P), PAL/NTSC, powiększenie.
- Panel stanu: lokacja, tryb, pozycja bohatera, flagi, zmienne i miejsca przedmiotów. Odświeża się 5 razy na sekundę i wyróżnia ostatnie zmiany.

- [ ] **Step 1: Testy** z `QT_QPA_PLATFORM=offscreen`. Zdarzenia klawiszy przesuwają kursor w grze. Utrata fokusu zwalnia klawisze. Autopowtarzanie klawisza nie daje nowych naciśnięć. Wybór lokacji uruchamia grę w niej. Zabity proces emulatora daje komunikat w oknie, a „Od początku” przywraca grę. Zamknięcie okna kończy proces.
- [ ] **Step 2:** `pytest tests/test_window.py` → FAIL.
- [ ] **Step 3:** Napisz okno. Dodaj zależność `PySide6-Essentials>=6.12,<7`.
- [ ] **Step 4:** Testy → PASS. Zrób zrzut okna i go obejrzyj. Commit: `feat: preview window`.

### Task 6: Odświeżanie po zmianie plików

**Files:** Modify: `src/adventure_studio/preview/{session,window}.py`; Test: `tests/test_window.py`

- [ ] **Step 1: Testy.** Zapis pliku lokacji w trakcie gry buduje grę ponownie, a bohater zostaje w tej samej lokacji. Zepsuty JSON pokazuje błąd z nazwą pliku, gra działa dalej, a poprawka usuwa błąd. Zapis w `build/` nic nie uruchamia.
- [ ] **Step 2:** `pytest tests/test_window.py` → FAIL.
- [ ] **Step 3:** Raz na 0,5 s porównuj czasy i rozmiary plików projektu bez katalogu `build/`; buduj, gdy dwa kolejne odczyty są równe.
- [ ] **Step 4:** Testy → PASS. Commit: `feat: reload when files change`.

### Task 7: Zmiana stanu z panelu

Tego nie ma w specyfikacji. Bez tego start z dalszej lokacji ma puste flagi i pusty ekwipunek.

**Files:** Modify: `src/adventure_studio/preview/{session,window}.py`; Test: `tests/test_window.py`

- [ ] **Step 1: Testy.** Zaznaczenie flagi, wpisanie zmiennej i wybór miejsca przedmiotu zmieniają `GameState`. Po „Wczytaj lokację ze stanem” obiekty wyglądają zgodnie z nowymi flagami, a flagi zostają.
- [ ] **Step 2:** `pytest tests/test_window.py` → FAIL.
- [ ] **Step 3:** Kontrolki wywołują `*_poke` z zadania 3. „Wczytaj lokację ze stanem” uruchamia grę w bieżącej lokacji i wpisuje zapamiętany stan, gdy `MODE` opuści `LOADING`, po czym odświeża obiekty przez ponowne wejście do lokacji.
- [ ] **Step 4:** Testy → PASS. Commit: `feat: edit game state in the preview`.

### Task 8: Paczka dla Windows

**Files:** Create: `tools/package_windows.sh`, `LICENSE`; Modify: `README.md`, `src/adventure_studio/builder.py`

Paczka to katalog: Python 3.13 z NuGet, koła dla Windows, program, silnik, narzędzia, przykład „Wieża”, licencje i `Podglad.bat`. Plik `.bat` otwiera przykład, a przeciągnięty na niego katalog otwiera inną grę. Nic nie trzeba instalować.

- [ ] **Step 1:** Skrypt pobiera przypięte wersje i sprawdza sumy SHA-256, a potem składa `dist/atari-adventure-studio-win64.zip`.
- [ ] **Step 2:** Rozpakuj do katalogu `Moja gra ąę`. W Wine uruchom z paczki testy bez okna oraz `aas build examples/wieza` → PASS i `.xex` identyczny z wersją z systemu Linux.
- [ ] **Step 3:** Dodaj `LICENSE` z tekstem GPL v3 (libatari800 jest na GPL v2 lub nowszej, MADS na MIT) i opis podglądu w `README.md`.
- [ ] **Step 4:** Commit: `feat: Windows package`.
- [ ] **Step 5:** Etap jest gotowy, gdy autor projektu uruchomi paczkę w Windows, a okno, klawisze i odświeżanie działają.
