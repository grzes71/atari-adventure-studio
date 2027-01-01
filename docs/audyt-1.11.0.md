# Audyt Atari Adventure Studio 1.11.0

- **Data audytu:** 2027-01-01
- **Commit:** `c87f126e10f93ab06378060dc7f7266767618b65` (wersja `1.11.0`)
- **Środowisko:** Windows (64-bit), Python 3.14.3, PySide6-Essentials 6.12.1, Pydantic 2.14.4, PyYAML 6.0.5, zx0 2.2.0, narzędzia `mads.exe` i `atari800.dll` z wydanego pakietu `v1.11.0` (`win_amd64`)
- **Wynik testów:** `pytest -n auto`: **951 zaliczonych, 1 niezaliczony** (`tests/test_export.py::test_closing_does_not_drop_an_export_without_a_word`, przekroczenie limitu 20 s przy równoległym obciążeniu: `20004 < 20000`); ponowne uruchomienie `tests/test_export.py` osobno: **13/13 zaliczonych**. Budowanie i analiza przykładów na kopiach poza repozytorium (`aas build`, `aas build --under-rom`, `aas check` dla `wieza` i `zamek`): wszystkie zakończone powodzeniem (silnik: 5563 B dla `wieza`, 5819 B dla `zamek`; przejścia: 7 i 53 kroki).

## Podsumowanie

Projekt jest w bardzo dobrym stanie architektonicznym i mimo szybkiego tempa rozwoju (od 1.1 do 1.11 w około tydzień) zachowuje spójny model danych, czytelny kod 6502 oraz wysokie pokrycie testami. Mocne strony to pojedyncze źródło prawdy w `abi.py`, podgląd oparty na prawdziwym `.xex` w emulatorze, staranny zapis atomowy z migracją starego formatu oraz dojrzały analizator ukończalności (`rules.py` i `analysis.py`), w którym nie wykryto rozbieżności z silnikiem.

Najważniejszym ryzykiem w wydaniu 1.11.0 jest **krytyczny błąd w oknie podglądu (`P1`)**: słownik `MODE_NAMES` w panelu stanu nie zna trybu `"TITLE"`, więc podgląd zawiesza się z wyjątkiem `KeyError: 'TITLE'` na każdej grze z ekranem tytułowym — w tym na głównym przykładzie `examples/zamek`. Wykryto także dwa problemy wysokiej wagi: brak walidacji ścieżek po rozwinięciu dowiązań symbolicznych / punktów połączenia NTFS (`P3`) oraz brak limitu liczby zestawów znaków i używanych animacji w kontrakcie Python–6502, przez co 256. zestaw znaków (indeks `$FF`) jest cicho pomijany w silniku (`P2`). Ponadto świeży import animacji sprite'ów z commita `8b6540d` zawiera trzy drobniejsze usterki (`P5`), a przypisanie polskiej litery do kodu ekranowego `0` psuje pasek poleceń (`P4`).

Naprawy warto zacząć od **`P1`** (jednowierszowa poprawka odblokowująca podgląd gier z ekranem tytułowym) wraz z testem wywołującym `PreviewWindow.advance()`, następnie domknąć **`P3`** i **`P2`** oraz uzupełnić próby na prawdziwym Atari XL/XE (`L3`).

| ID | Tytuł | Waga | Status | Nakład |
| --- | --- | --- | --- | --- |
| P1 | Podgląd zawiesza się z `KeyError: 'TITLE'` na ekranie tytułowym | Krytyczna | Odtworzone | S |
| P2 | Brak limitu zestawów znaków (255) i używanych animacji (256) w kontrakcie z 6502 | Wysoka | Odtworzone | S |
| P3 | Obejście ograniczenia folderu gry przez dowiązanie symboliczne lub punkt połączenia NTFS | Wysoka | Odtworzone | S |
| P4 | Polska litera pod kodem ekranowym `0` psuje pasek statusu i spacje | Średnia | Odtworzone | S |
| P5 | Usterki importu animacji sprite'ów (commit `8b6540d`): wyścig z `watch_clock`, brak limitu nazwy i wielokrotny wybór plików | Średnia | Odtworzone | S |
| P6 | Brak limitu czasu w `Emulator._reply()` i synchroniczne budowanie blokujące okno podglądu | Średnia | Potwierdzone w kodzie | S |
| P7 | Niestabilny limit czasu (20 s) w `tests/test_export.py` przy równoległym uruchamianiu testów | Niska | Odtworzone | S |
| P8 | Procedura `hide` (`INITAD`) nadpisuje `$80–$83`, `$8E–$8F` i wymusza `NMIEN = $40` podczas ładowania | Średnia | Do sprawdzenia | S |
| L1 | Niepełna lista licencji w `tools/LICENCJE.txt` dla paczek `.whl` i `win64.zip` | Średnia | Potwierdzone w kodzie | S |
| L2 | Zmienne tagi w CI i budowaniu `atari800`, brak lintera w CI oraz zbędna zależność `pillow` | Średnia | Potwierdzone w kodzie | S |
| L3 | Luki w testach okna podglądu i niezweryfikowane na sprzęcie funkcje z wersji 1.3–1.11 | Wysoka | Potwierdzone w kodzie | M |
| L4 | Drobne nieścisłości dokumentacji, komunikatów i wyboru katalogu dla nowego użytkownika | Niska | Potwierdzone w kodzie | S |
| L5 | Brak zapisu stanu gry na Atari, eksportu `.atr` i pakietu dla macOS (ocena wartości) | Niska | Potwierdzone w kodzie | L |

---

## Problemy do naprawy

### P1. Podgląd zawiesza się z `KeyError: 'TITLE'` na ekranie tytułowym
- **Waga / status / nakład:** Krytyczna / Odtworzone / S
- **Miejsce:** `src/adventure_studio/preview/state_panel.py:17-20, 85-87`, `src/adventure_studio/preview/window.py:251-279`, `tests/test_title.py:128-148`
- **Scenariusz:** Uruchomienie podglądu dowolnej gry z ekranem tytułowym — w tym głównego przykładu `examples/zamek` — przez `aas preview examples/zamek`, przez `F5` na stronie `Gra → Ekran tytułowy` w edytorze albo przez kliknięcie „Od początku” w oknie podglądu.
- **Skutek:** Po ok. 0,3 s (gdy silnik ustawia `MODE = MODE_TITLE` i mija `PANEL_PERIOD`) `StatePanel.show_state()` rzuca nieobsłużony `KeyError: 'TITLE'`. Ponieważ `PreviewWindow._tick()` (`window.py:251-260`) korzysta z jednorazowego timera (`singleShot=True`) i wywołuje `self.clock.start(...)` dopiero po `self.advance()`, wyjątek **trwale zatrzymuje pętlę ramek podglądu** — obraz i muzyka zamarzają, nie działa klawiatura ani mysz, a użytkownik widzi komunikat `Błąd programu: KeyError: 'TITLE'` (czerwony pasek w `aas preview` lub okno błędu w edytorze).
- **Dowód:** Odtworzono w trybie `offscreen` na kopii `examples/zamek`: w 17. ramce wywołanie `PreviewWindow.advance()` zakończyło się wyjątkiem `KeyError: 'TITLE'` w `state_panel.py:87` (`self.mode.setText(MODE_NAMES[state.mode])`). Test `tests/test_title.py:128-148` nie wykrył błędu, ponieważ w wierszu 133 zatrzymuje `preview.clock` i wywołuje bezpośrednio `session.step()` zamiast `preview.advance()`.
- **Propozycja:** Dodać `"TITLE": "ekran tytułowy"` do `MODE_NAMES` w `state_panel.py:17-20` (oraz bezpiecznie użyć `MODE_NAMES.get(state.mode, state.mode)`). W `tests/test_title.py:128-148` zastąpić `session.step()` wywołaniami `preview.advance()` z wyzerowanym `_panel_due` lub bezpośrednim `preview.panel.show_state(session.state)`.

### P2. Brak limitu zestawów znaków (255) i używanych animacji (256) w kontrakcie z 6502
- **Waga / status / nakład:** Wysoka / Odtworzone / S
- **Miejsce:** `src/adventure_studio/model.py:23-34`, `src/adventure_studio/logic.py:267-269, 286, 292-295`, `src/adventure_studio/builder.py:188-199`, `engine/screen.asm:19-20, 113-123`
- **Scenariusz:** Projekt definiuje 256 zestawów znaków (`charsets`), z których lokacja używa ostatniego (indeks `255` = `$FF`), albo projekt definiuje 257 zestawów znaków / 257 używanych animacji sprite'ów.
- **Skutek:**
  1. Przy **256 zestawach znaków** walidacja i kompilacja przechodzą bez błędu (256 prostych zestawów po spakowaniu ZX0 mieści się w pamięci — w próbie 4571 B), ale w `engine/screen.asm:19-20, 113-123` zmienne `loaded_a` i `loaded_b` mają wartość początkową `$FF`. Porównanie `cpx loaded_a / beq @+` uznaje zestaw nr 255 za „już wczytany” i **pomija rozpakowanie**, zostawiając zera lub śmieci w `CHARSET_A`/`CHARSET_B`.
  2. Przy **257 zestawach znaków** lub **257 używanych animacjach** `load_project()` przechodzi poprawnie, po czym `find_problems()` / `build()` kończy się nieobsłużonym wyjątkiem `ValueError: bytes must be in range(0, 256)` w `logic.py:269` lub `logic.py:293`.
- **Dowód:** Odtworzono w emulatorze: projekt z 256 zestawami, w którym `c255` wypełniono bajtem `$AA` i przypisano jako `charset_a`, zbudował się bez błędów; w emulatorze po wejściu do lokacji pamięć `CHARSET_A` (`$A800`) zawierała `0000...` zamiast `aaaa...`. Próby z 257 zestawami oraz 257 animacjami rzuciły nieobsłużony `ValueError: bytes must be in range(0, 256)`.
- **Propozycja:** Dodać w `model.py` stałe `MAX_CHARSETS = 255` (ze względu na wartownika `$FF` w `loaded_a`/`loaded_b`) i `MAX_ANIMATIONS = 255` (spójnie z `abi.NONE = 0xFF` używanym w `HERO_UP`/`HERO_DOWN` i `hero_turn`) oraz sprawdzać je w `_Checker` (i w `Document.create`), raportując czytelny `ProjectError`. Dodać testy jednostkowe na progi 255/256.

### P3. Obejście ograniczenia folderu gry przez dowiązanie symboliczne lub punkt połączenia NTFS
- **Waga / status / nakład:** Wysoka / Odtworzone / S
- **Miejsce:** `src/adventure_studio/model.py:406-435, 396-403`, `src/adventure_studio/editor/document.py:172-192`
- **Scenariusz:** Użytkownik rozpakowuje niezaufaną grę zawierającą dowiązanie symboliczne (Linux) lub punkt połączenia katalogów NTFS (`mklink /J`, Windows — nie wymaga uprawnień administratora) wskazujące katalog spoza folderu gry, a `project.yaml` odwołuje się do zasobu przez tę ścieżkę (np. `leak: ext/secret.fnt`).
- **Skutek:** Walidacja `_resources()` sprawdza wyłącznie postać tekstową ścieżki (`..`, `\`, `:`, początkowe `/`), ale nie sprawdza, dokąd ścieżka prowadzi po rozwinięciu w systemie plików. `load_project()` odczytuje pliki spoza folderu gry, a `Document.save_as()` kopiuje ich zawartość jako zwykłe pliki do nowego katalogu (możliwy wyciek danych z dysku przy otwieraniu i przekazywaniu cudzej gry lub zapisywaniu jej kopii). Dodatkowo `_resources()` nie odrzuca nazw urządzeń Windows (`nul`, `con`, `aux`, `prn`, `com1`–`lpt9`): `rooms/nul` otwiera systemowe urządzenie `NUL` zamiast zgłosić niedozwoloną ścieżkę.
- **Dowód:** Odtworzono na Windows bez uprawnień administratora: utworzono punkt połączenia `mklink /J game\ext outside`, w `outside\secret.fnt` umieszczono 1024 B zaczynające się od `b"SECRET!"`, a w `project.yaml` dodano `leak: ext/secret.fnt`. `load_project(game)` wczytał bajty `b"SECRET!"` spoza folderu gry, a `Document(game).save_as(exfil)` skopiował je do `exfil/ext/secret.fnt`.
- **Propozycja:** W `_read_bytes()` (oraz w `Layout.__init__` / przed zapisem w `save()` i `save_as()`) sprawdzać `Path(root, file).resolve().is_relative_to(Path(root).resolve())` i w razie wyjścia poza katalog projektu rzucać `ProjectError(file, "", "ścieżka prowadzi poza folder gry")`. W `_resources()` odrzucać także segmenty ścieżki będące zastrzeżonymi nazwami urządzeń Windows (`RESERVED` jak w `document.py`). Dodać test w `tests/test_project_file.py` (z `symlink` na Linuksie / punktem połączenia na Windows).

### P4. Polska litera pod kodem ekranowym `0` psuje pasek statusu i spacje
- **Waga / status / nakład:** Średnia / Odtworzone / S
- **Miejsce:** `src/adventure_studio/model.py:306`, `src/adventure_studio/editor/font_view.py:71-72, 129-132`, `engine/text.asm:253-266`
- **Scenariusz:** Na stronie `Gra → Czcionka` użytkownik wybiera polską literę (np. `ź`) i klika pierwszy kafelek tabeli znaków (kod ekranowy `0`), albo wpisuje `letters: {ź: 0}` w `project.yaml`.
- **Skutek:** W silniku Atari kod ekranowy `0` pełni rolę spacji i wypełnienia pól czasowników (`VERB_LABELS`). W `engine/text.asm:255-266` (`update_status`) pętla pomija bajt `0` (`beq @+`), nie aktualizując indeksu ostatniego znaku `column`. Dla czasownika `"Idź"` i hotspotu `"Drzwi"` pasek poleceń gubi spację oddzielającą i wyświetla `"IdźDrzwi"`. Co więcej, jeśli w czcionce pod kodem `0` znajduje się glif litery, każda spacja w panelu i na ekranie tytułowym zamienia się w tę literę.
- **Dowód:** Odtworzono w emulatorze na kopii `tests/fixtures/mini` z `letters: {ź: 0}`: po wybraniu `"Idź"` i najechaniu na `"Drzwi"` pierwszy wiersz `PANEL` zawierał kody `[0, 41, 100, 0, 36, 114, 122, 119, 105, 0, ...]` (`'I'`, `'d'`, `0='ź'`, `'D'`, `'r'`, `'z'`, `'w'`, `'i'` — brak spacji między czasownikiem a celem).
- **Propozycja:** Zmienić zakres w `Config.letters` (`model.py:306`) z `ge=0, le=127` na `ge=1, le=127` (kod `0` zarezerwowany wyłącznie dla spacji) oraz w `FontPage._place_letter()` (`font_view.py:129-132`) zablokować przypisanie kodu `0` z komunikatem wyjaśniającym. Dodać test w `tests/test_font.py`.

### P5. Usterki importu animacji sprite'ów (commit `8b6540d`): wyścig z `watch_clock`, brak limitu nazwy i wielokrotny wybór plików
- **Waga / status / nakład:** Średnia / Odtworzone / S
- **Miejsce:** `src/adventure_studio/editor/sprite_view.py:507-541`, `src/adventure_studio/sprite_edit.py:88-137`, `src/adventure_studio/editor/window.py:84-85, 276-278, 559-566`
- **Scenariusz:**
  1. Użytkownik otwiera w edytorze sprite'a, klika `Importuj z pliku…` i zostawia otwarte okno `ImportAnimationsDialog`; w tym czasie zewnętrzny program (np. `git checkout` lub menedżer plików) usuwa edytowany plik `.sprite.json`, po czym użytkownik zatwierdza import.
  2. Plik źródłowy zawiera animację o 40-znakowej nazwie, która już istnieje w pliku docelowym (z odznaczonym „Zastąp”), albo animację z opisem złożonym z samych spacji (`"   "`).
  3. W oknie wyboru pliku dla `Importuj z pliku…` (a także `Wczytaj czcionkę…` i `Wybierz plik DSL…`) użytkownik zaznacza kilka plików naraz.
- **Skutek:**
  1. Ponieważ `watch_clock` nie jest wstrzymywany na czas modalnego `dialog.exec()` (inaczej niż przy `ask_conflict` w `window.py:771-777`), usunięcie pliku podczas otwartego dialogu kończy się nieobsłużonym wyjątkiem `KeyError: 'sprites/....sprite.json'` w slocie `apply` (`sprite_view.py:537`).
  2. `import_animations()` nie sprawdza reguł z `_check_name()` (`MAX_NAME = 40`, niepusta nazwa): dla kolizji 40-znakowej nazwy `_unique()` tworzy nazwę 41-znakową, a nazwa `"   "` przechodzi bez błędu — mimo że późniejsza próba zmiany lub dodania takiej nazwy jest odrzucana.
  3. `EditorWindow` przekazuje do `SpriteView` wielokrotny wybór plików (`QFileDialog.getOpenFileNames` w `window.py:276-278`), mimo że `sprite_view.py:517` i `_load_single` (`window.py:560`) cicho ignorują wszystkie pliki poza pierwszym.
- **Dowód:** Odtworzono wszystkie przypadki: (1) symulacja usunięcia `sprites/bohater.sprite.json` w trakcie `choose_import()` rzuciła `KeyError: 'sprites/bohater.sprite.json'` w `sprite_view.py:537`; (2) `import_animations()` dla 40-znakowej kolidującej nazwy zwróciło nazwę długości 41 znaków, a dla `"   "` zaimportowało `"   "`.
- **Propozycja:** (1) W `apply()` sprawdzić, czy `self.name` nadal istnieje w `document.project.sprites` (w przeciwnym razie zgłosić `ProjectError`), lub wstrzymać `watch_clock` na czas okna dialogowego; (2) w `sprite_edit.import_animations()` przycinać i normalizować nazwy docelowe do limitu `MAX_NAME` (również z sufiksem numerycznym w `_unique`) i nadawać nazwę zastępczą dla pustych opisów; (3) dla wyboru pojedynczego pliku (import animacji, czcionka, muzyka) używać osobnego `ask_file` (`QFileDialog.getOpenFileName`).

### P6. Brak limitu czasu w `Emulator._reply()` i synchroniczne budowanie blokujące okno podglądu
- **Waga / status / nakład:** Średnia / Potwierdzone w kodzie / S
- **Miejsce:** `src/adventure_studio/emulator.py:151-162, 193-197`, `src/adventure_studio/preview/window.py:198-219`
- **Scenariusz:** Błąd w zbudowanym `.xex` lub zawieszenie biblioteki `libatari800` wewnątrz `libatari800_next_frame`; albo automatyczne przeładowanie dużej gry (`examples/zamek`, 15 lokacji) po zapisie w edytorze.
- **Skutek:**
  1. `Emulator._reply()` wywołuje blokujące `self._pipe.recv()` bez `poll(timeout)`. Gdy proces potomny emulatora przestanie odpowiadać (bez zamknięcia potoku), główny wątek Qt w `PreviewWindow` (oraz wątek odsłuchu w `SoundView`) zawiesza się bezterminowo. Ponadto `Emulator.close()` (`emulator.py:193-197`) po `self._process.terminate()` nie wywołuje `join()` ani `close()`, co na Linuksie może chwilowo zostawiać proces zombie.
  2. `PreviewWindow.restart()` (`preview/window.py:206`) wywołuje `self.session.restart()` synchronicznie w wątku GUI. Przy większych grach (lub wyczyszczonej pamięci podręcznej ZX0) okno podglądu nie odpowiada przez kilka sekund, w przeciwieństwie do eksportu w `EditorWindow`, który działa w osobnym procesie (`Background`).
- **Dowód:** Bezpośredni przegląd `emulator.py:151-162, 193-197` oraz `preview/window.py:198-219`.
- **Propozycja:** W `Emulator._reply()` dodać `if not self._pipe.poll(timeout):` (np. `timeout=10.0`), po przekroczeniu którego proces emulatora jest ubijany (`terminate()` + `join()`) i rzucany jest `EmulatorError("Emulator przestał odpowiadać")`; w `Emulator.close()` dodać `self._process.join(timeout=1)` po `terminate()`. (Przeniesienie budowania podglądu do `Background` to opcjonalna poprawka nakładu M, mniej pilna niż sam timeout).

### P7. Niestabilny limit czasu (20 s) w `tests/test_export.py` przy równoległym uruchamianiu testów
- **Waga / status / nakład:** Niska / Odtworzone / S
- **Miejsce:** `tests/test_export.py:134-140`, `tests/test_analyst.py:17-21`
- **Scenariusz:** Uruchomienie pełnego zestawu testów poleceniem `pytest -n auto` na wielordzeniowej maszynie z Windows, gdy równocześnie pracuje kilkanaście procesów budujących gry i uruchamiających `mads.exe` / `zx0`.
- **Skutek:** Test `test_closing_does_not_drop_an_export_without_a_word` buduje cały 15-lokacyjny przykład `examples/zamek` z domyślnym limitem `wait_until(..., limit=20000)` (20 s), podczas gdy sąsiedni test w tym samym pliku (`test_memory_page_when_the_game_does_not_fit`, wiersz 70) ma już zwiększony limit `100000`. Pod dużym obciążeniem test fałszywie nie przechodzi z powodu minimalnego przekroczenia czasu.
- **Dowód:** Odtworzono podczas pełnego uruchomienia `pytest -n auto`: `AssertionError: za długo (assert 20004 < 20000)` w `tests/test_export.py:138`; ponowne uruchomienie `pytest tests/test_export.py` zakończyło się wynikiem 13/13 zaliczonych.
- **Propozycja:** Zwiększyć limit czasu w `test_closing_does_not_drop_an_export_without_a_word` (np. `wait_until(..., 60000)`) albo użyć w tym teście mniejszego projektu (lub `mini` ze sztucznie opóźnionym `export_game`), co dodatkowo skróci czas testu.

### P8. Procedura `hide` (`INITAD`) nadpisuje `$80–$83`, `$8E–$8F` i wymusza `NMIEN = $40` podczas ładowania
- **Waga / status / nakład:** Średnia / Do sprawdzenia / S
- **Miejsce:** `engine/memory.asm:25-46`, `engine/main.asm:8-9`
- **Scenariusz:** Ładowanie dużej gry korzystającej z pamięci pod ROM-em (`zamek-pod-rom.xex` lub projekt > 24 KB danych) na prawdziwym Atari XL/XE za pomocą różnych loaderów DOS / dyskowych / kart SD, przed wywołaniem głównego punktu startowego `RUNAD` (`start`).
- **Skutek:** Segment `INITAD` wywołuje `hide_high`/`hide_low` w trakcie ładowania pliku `.xex`, gdy sterowanie ma jeszcze wrócić do loadera:
  1. `hide` używa zmiennych strony zerowej `src` (`$80–$81`), `dst` (`$82–$83`) i `length` (`$8E–$8F`) bez zachowania i odtworzenia ich zawartości na stosie (6 bajtów). Standardowe DOS 2.5 / MyDOS nie używają tego zakresu, ale część niestandardowych loaderów z menu może trzymać tam własny stan.
  2. Zakończenie `hide` (`engine/memory.asm:44-45`) bezwarunkowo wpisuje `lda #$40 / jmp rom_on` (`NMIEN = $40`), wyłączając ewentualne przerwania DLI aktywne w graficznym menu loadera (choć na Atari nie ma rejestru odczytu `NMIEN`, warto mieć świadomość efektu przy loaderach z własnym ekranem).
- **Dowód:** Potwierdzone w kodzie `engine/memory.asm:37-46` i `engine/main.asm:8-9`. Wymaga próby z rzeczywistymi loaderami (SIDE, SDrive, FujiNet, MyPicoDOS, DOS 2.5) — emulator `libatari800` ładuje `.xex` własnym wewnętrznym loaderem bez użycia tych obszarów strony zerowej i bez własnych DLI.
- **Propozycja:** Zapisać i odtworzyć 6 bajtów strony zerowej (`src`, `dst`, `length`) w `hide` przed wywołaniem `rom_off` / po `rom_on` (kilkanaście bajtów kodu w budżecie silnika z ponad 2,3 KB zapasu) oraz zweryfikować `zamek-pod-rom.xex` pod kilkoma popularnymi loaderami na sprzęcie.

---

## Luki

### L1. Niepełna lista licencji w `tools/LICENCJE.txt` dla paczek `.whl` i `win64.zip`
- **Waga / status / nakład:** Średnia / Potwierdzone w kodzie / S
- **Komu i kiedy brakuje:** Autorowi przy dystrybucji gotowych paczek binarnych na GitHub Releases (zwłaszcza `atari-adventure-studio-win64.zip`) oraz użytkownikom weryfikującym zgodność licencyjną.
- **Dowód:** `tools/package_windows.sh:16-45` pakuje do `win64.zip` interpreter Pythona (PSF), `pydantic` / `pydantic-core` (MIT), `zx0` (BSD-3-Clause, która wymaga zachowania informacji o prawach autorskich i treści licencji w dystrybucjach binarnych), `cffi` / `pycparser` (MIT / BSD-3-Clause) oraz `pillow` (MIT-CMU). Tymczasem `tools/LICENCJE.txt:1-8` wymienia tylko część zależności, a dla `engine/player.asm` (`LICENCJE.txt:8`) podaje adres repozytorium bez nazwy licencji (brak informacji licencyjnej także w nagłówku `engine/player.asm:1-15`).
- **Propozycja:** Uzupełnić `tools/LICENCJE.txt` o nazwę licencji `engine/player.asm` (spójnie z repozytorium `atari-music-composer`) oraz o wykaz i wymagane noty licencyjne wszystkich bibliotek dołączanych do `win64.zip` (zwłaszcza `zx0` BSD-3-Clause i Python PSF).

### L2. Zmienne tagi w CI i budowaniu `atari800`, brak lintera w CI oraz zbędna zależność `pillow`
- **Waga / status / nakład:** Średnia / Potwierdzone w kodzie / S
- **Komu i kiedy brakuje:** Autorowi przy utrzymaniu powtarzalnych wydań CI/CD oraz użytkownikom instalującym pakiet przez `pip`.
- **Dowód:**
  1. W `.github/workflows/ci.yml` akcje (`actions/checkout@v7`, `actions/setup-python@v7`, `actions/cache@v6`, `actions/upload-artifact@v7`, `actions/download-artifact@v8`) są przypięte do zmiennych tagów głównych zamiast do skrótów commitów SHA. Podobnie `tools/build_libatari800.sh:4` i `tools/build_windows_tools.sh:5` klonują zmienny tag `ATARI800_5_2_0` (podczas gdy `mads` jest już wzorowo przypięty do pełnego SHA `b54b2f50...`).
  2. W `pyproject.toml:12` zależność `pillow>=11` nie ma górnej granicy wersji i jest pakowana do `win64.zip` (`pillow==13.0.0`), mimo że jedyne wywołanie `PIL` w całym `src/` to nieużywana nigdzie metoda `Emulator.screenshot()` (`emulator.py:185-191`). Dolna granica `PySide6-Essentials>=6.12,<7` jest też nadal węższa niż wymagana (kod działa już na 6.11).
  3. CI nie uruchamia lintera (np. `ruff`), a moduły testowe nadal importują fixture'y między sobą (`from test_editor import ...`) zamiast ze wspólnego `tests/conftest.py`.
- **Propozycja:** Przypiąć `atari800` do konkretnego SHA commita tagu `ATARI800_5_2_0` (i rozważyć SHA dla akcji w `ci.yml`), przenieść `pillow` do `optional-dependencies` (lub usunąć nieużywaną `Emulator.screenshot()`, zmniejszając `win64.zip` o ok. 3 MB) oraz dodać krok `ruff check src tools` w `ci.yml`.

### L3. Luki w testach okna podglądu i niezweryfikowane na sprzęcie funkcje z wersji 1.3–1.11
- **Waga / status / nakład:** Wysoka / Potwierdzone w kodzie / M
- **Komu i kiedy brakuje:** Autorowi przed kolejnymi wydaniami oraz twórcom gier uruchamiającym wynikowe `.xex` na fizycznym Atari XL/XE.
- **Dowód:**
  1. Test `tests/test_title.py:128-148` omijał pętlę `PreviewWindow.advance()` i `StatePanel.show_state()`, co przepuściło błąd krytyczny `P1` do wydania `1.11.0`. Brak też testów weryfikujących wyjście poza folder przez dowiązania (`P3`) oraz progi 255/256 dla zestawów znaków i animacji (`P2`).
  2. Lista w `docs/proba-na-atari.md` pozostaje nieodhaczona; funkcje wprowadzone po wersji 1.0 (ekran tytułowy ANTIC 2, muzyka POKEY w tym `BASS 16BIT` i korekta tempa NTSC 5/6, pionowy chód bohatera ze zmianą wysokości i liczby graczy PMG, klawisz `Reset` z `COLDST = 1`) nie zostały jeszcze potwierdzone na fizycznym komputerze.
- **Propozycja:** Uzupełnić testy automatyczne o brakujące przypadki (`P1`–`P5`) oraz przeprowadzić i odhaczyć próbę na fizycznym Atari XL/XE według listy z sekcji „Próby na prawdziwym sprzęcie i Windows”.

### L4. Drobne nieścisłości dokumentacji, komunikatów i wyboru katalogu dla nowego użytkownika
- **Waga / status / nakład:** Niska / Potwierdzone w kodzie / S
- **Komu i kiedy brakuje:** Nowemu użytkownikowi (nieprogramiście), który instaluje gotowy pakiet `.whl` lub `win64.zip` i korzysta z `README.md` oraz komunikatów edytora.
- **Dowód:**
  1. `README.md:59` odsyła po opis formatu Music DSL do `.agents/skills` — katalogu deweloperskiego, którego **nie ma** ani w `.whl`, ani w `win64.zip` (`setup.py:30` pakuje tylko `engine`, `examples` i `templates`).
  2. `README.md:55-57` nie wspomina o wprowadzonym w 1.11.0 imporcie wybranych animacji w edytorze sprite'ów (`Importuj z pliku…`).
  3. Komunikaty błędów w `src/adventure_studio/model.py:710, 768` wciąż wymieniają dawny plik `texts.json` (usunięty w wersji 1.5 na rzecz `project.yaml`), podczas gdy `logic.py:187` wskazuje już `project.yaml`.
  4. `ask_new_game()` (`editor/start.py:18`) nadal używa `QFileDialog.getSaveFileName`, przez co na Windows wybór istniejącego pustego katalogu wchodzi do jego wnętrza zamiast go zatwierdzić.
  5. `EditorWindow.save_as()` (`editor/window.py:739`) blokuje zapis w `self.document.root`, ale pozwala zapisać kopię gry w podkatalogu otwartej gry (np. `zamek/kopia`), tworząc zagnieżdżoną kopię wewnątrz projektu źródłowego.
- **Propozycja:** Poprawić odnośnik w `README.md:59` na bezpośredni link do dokumentacji `atari-music-composer` na GitHubie i dopisać zdanie o imporcie animacji; zmienić `texts.json` na `project.yaml` w `model.py:710, 768`; w `window.py:739` sprawdzić `folder.resolve().is_relative_to(self.document.root)`.

### L5. Brak zapisu stanu gry na Atari, eksportu `.atr` i pakietu dla macOS (ocena wartości)
- **Waga / status / nakład:** Niska / Potwierdzone w kodzie / L
- **Komu i kiedy brakuje:** Graczom dłuższych gier (jak 53-krokowy `zamek`) oraz twórcom pracującym na macOS lub publikującym gry na obrazach dyskietek.
- **Dowód i ocena wartości:**
  1. **Zapis stanu gry na Atari (wysoka wartość):** Blok `FLAGS..FACING` (`$A000–$A0A3`, 164 bajty) jest już przygotowany w `abi.py:27-35`, a w budżecie silnika (`$2000–$3FFF`) zostało ok. 2,3 KB wolnego miejsca. Dla dłuższych przygodówek (15+ lokacji) brak zapisu na dyskietce/SD jest największym realnym ograniczeniem z punktu widzenia gracza.
  2. **Eksport bootowalnego `.atr` (średnia wartość):** Ułatwiłby uruchamianie gier bez osobnego loadera DOS (szczególnie w parze z zapisem stanu gry), ale dla samego `.xex` współczesne urządzenia (SIDE, SDrive, FujiNet, Altirra) radzą sobie bezpośrednio.
  3. **Pakiet dla macOS (niska–średnia wartość):** Nakład obejmuje budowanie `mads` i `libatari800.dylib` w runnerze macOS (oraz ewentualne podpisywanie / ostrzeżenia Gatekeepera). Ma sens głównie wtedy, gdy pojawią się realni użytkownicy z macOS.
- **Propozycja:** Jako kolejny większy krok rozwojowy po ustabilizowaniu 1.11.x najwyższy zwrot z nakładu daje zapis i odczyt stanu gry na Atari (CIO `D:`); `.atr` warto połączyć z tą funkcją, a pakiet macOS traktować jako opcjonalny.

---

## Łatwe cele

Wyłącznie zadania o nakładzie **S**, ułożone od najlepszego stosunku korzyści do nakładu:

| ID | Co zrobić | Gdzie | Korzyść |
| --- | --- | --- | --- |
| P1 | Dodać `"TITLE"` do `MODE_NAMES` i test `PreviewWindow.advance()` | `preview/state_panel.py:17-20, 87`, `tests/test_title.py:128-148` | Natychmiast usuwa krytyczne zawieszanie podglądu na ekranie tytułowym (`zamek` i każda gra z tytułem) |
| P3 | Sprawdzić `resolve().is_relative_to(root.resolve())` i nazwy urządzeń Windows | `model.py:396-435` | Zamyka wyciek plików spoza folderu gry przez symlinki i punkty połączenia NTFS |
| P2 | Dodać limity `MAX_CHARSETS = 255` i `MAX_ANIMATIONS = 255` | `model.py`, `logic.py:268-295` | Eliminuje ciche pomijanie 256. zestawu znaków w 6502 oraz nieobsłużony `ValueError` |
| P5 | Zabezpieczyć `SpriteView._import_from_file`, walidować nazwy w `import_animations` i dodać `ask_file` | `editor/sprite_view.py:507-541`, `sprite_edit.py:88-137`, `editor/window.py:84-85, 559` | Eliminuje `KeyError` przy zewnętrznym usunięciu pliku, nazwy > 40 znaków i mylący multiselect |
| P4 | Zablokować przypisanie polskiej litery do kodu `0` (spacja) | `model.py:306`, `editor/font_view.py:129-132` | Zapobiega sklejaniu czasownika z celem na pasku statusu i psuciu spacji |
| P6 | Dodać `poll(timeout)` w `Emulator._reply()` oraz `join()` po `terminate()` w `close()` | `emulator.py:151-162, 193-197` | Zapobiega wiecznemu zawieszeniu podglądu, gdy emulator przestanie odpowiadać |
| P7 | Zwiększyć limit `wait_until` w teście zamykania podczas eksportu | `tests/test_export.py:138` | Usuwa fałszywe porażki `pytest -n auto` pod dużym obciążeniem CPU |
| L1 | Uzupełnić `tools/LICENCJE.txt` o licencję `player.asm` oraz `zx0`, Pythona i `pydantic` | `tools/LICENCJE.txt:1-8` | Pełna zgodność licencyjna (szczególnie BSD-3-Clause dla `zx0`) w paczce `win64.zip` |
| L2 | Przypiąć `atari800` do SHA, usunąć nieużywaną zależność `pillow` (lub dać ją opcjonalnie) i dodać `ruff` w CI | `tools/build_*.sh`, `pyproject.toml:12`, `.github/workflows/ci.yml` | Powtarzalne budowanie, mniejszy `win64.zip` (~3 MB mniej) i automatyczna higiena kodu |
| L4 | Poprawić odnośnik `.agents/skills` w `README.md`, napisy `texts.json` w `model.py` i blokadę podkatalogu w `save_as` | `README.md:57, 59`, `model.py:710, 768`, `editor/window.py:739` | Brak martwych odsyłaczy i mylących komunikatów dla nowego użytkownika |

---

## Stan poprzedniego audytu

Porównanie każdego punktu raportu z wersji 1.1.0 (`docs/audyt-projektu.md`) ze stanem kodu w commicie `c87f126`:

| Punkt | Stan dziś | Dowód |
| --- | --- | --- |
| B1 (przepełnienie 8-bitowe węzłów dialogu) | naprawiony | `model.py:29-30` definiuje `MAX_NODES = 127` i `MAX_ROOM_DIALOGS = 128`, sprawdzane w `model.py:748, 787`; arytmetyka w `engine/dialog.asm` bezpieczna dla 0..126 (`2*126+2 = 254`) i 0..127 (`2*127+1 = 255`) |
| B2 (`@` w odpowiedziach domyślnych i tekstach wspólnych) | naprawiony | `editor/widgets.py:409, 456-457` (`can_share=False` w `DefaultTexts` i `SharedTextPage` w `game_view.py`) blokuje `@` na początku i ukrywa przycisk |
| B3 (wielowierszowy `@tekst` w polu 1-wierszowym i nawigacja z Problemów) | naprawiony | `editor/widgets.py:461-462` sprawdza `line_length(shared)` dla `single=True`; `logic.py:182-194` zachowuje `owner = owner or text` |
| B4 (brak walidacji `@tekst` w `Hotspot.name`) | naprawiony | `model.py:767-768` sprawdza `spot.name.startswith("@")` w `_Checker.hotspot()` |
| B5 (`_uses_cursor_color` bez obiektów i koloru tła) | naprawiony | `analysis.py:224-245` sprawdza `room.objects`, kolizję koloru kursora z tłem lokacji oraz z tłem panelu |
| B6 (`CLD`, `COLDST`, wektor `RNMI`) | częściowo (część odrzucona) | `engine/main.asm:13-18` zawiera `cld` oraz `lda #1 / sta COLDST`; część o wektorze `NMI` odrzucona przez autora (klawisz Reset na XL/XE działa sprzętowo) |
| B7 (wyszukiwanie `.tools/windows/` na Windows) | naprawiony | `emulator.py:37` dodaje `TOOLS / "windows" / name` dla `sys.platform == "win32"` |
| G1 (nieodhaczona próba na fizycznym Atari XL/XE) | aktualny | `docs/proba-na-atari.md` nadal nieodhaczony; funkcje 1.3–1.11 niepotwierdzone na sprzęcie (`L3`) |
| G2 (limit 12 przedmiotów na całą grę) | naprawiony | `model.py:24` `MAX_ITEMS = 64`, `engine/text.asm:137-206` i `main.asm:129-135` obsługują przewijanie stron ekwipunku („Dalej >”) |
| G3 (limit 4 odpowiedzi w węźle zamiast 4 widocznych) | naprawiony | `model.py:27` `MAX_OPTIONS = 12`, `abi.py:52` `VISIBLE_OPTIONS = 4`, strażnik w `engine/dialog.asm` i ostrzeżenie `crowded` w `analysis.py:187` |
| G4.1 (tworzenie nazw z warunków obiektu/hotspotu) | naprawiony | `editor/forms.py` przekazuje `self.ask` do `ConditionList(self.ask)` w `ObjectForm` i `HotspotForm` |
| G4.2 (walidacja `HotspotForm.name` podczas pisania) | naprawiony | `editor/forms.py:337-346` (`check_name`) sprawdza `@tekst` i `line_length(...)` na bieżąco |
| G4.3 (dwuklik na błędzie pozycji startowej) | naprawiony | `editor/window.py:665-670` otwiera lokację startową na warstwie `actors` i zaznacza bohatera |
| G4.4 (przepisanie `anim.actor` przy zamianie numerów NPC) | naprawiony | `editor/layers.py:224-237` (`ActorLayer.renumber` + `_renumber_animations`) aktualizuje skrypty i dialogi lokacji |
| G4.5 (`getSaveFileName` w `Nowa gra…` na Windows) | aktualny | `editor/start.py:18` nadal używa `QFileDialog.getSaveFileName` (`L4`) |
| G5 (3 ostrzeżenia o kolorze kursora w `examples/wieza`) | odrzucony | Świadoma decyzja autora przykładu (udokumentowane w testach i opisie projektu) |
| G6 (rozłączne strefy ruchu w analizatorze) | naprawiony | `rules.py:29, 125-128, 223-225, 299` śledzi spójną składową `part` i wykrywa niedostępne przejścia `cut_off` |
| G7.1 (brak wsparcia dla macOS) | aktualny | Brak docelowego pakietu macOS (ocenione w `L5`) |
| G7.2 (brak `ruff` w CI i importy fixture'ów w `tests/`) | aktualny | Brak kroku lintera w `ci.yml`, `from test_editor import ...` obecne w 10+ plikach testowych (`L2`) |
| G7.3 (sztywny import `zx0` przez `tests/conftest.py`) | aktualny | `tests/conftest.py:11` nadal importuje `builder.build` na poziomie modułu (niski priorytet przy pełnym `.venv`) |
| G7.4 (wąski zakres `PySide6-Essentials>=6.12,<7`) | aktualny | `pyproject.toml:12` nadal wymaga `>=6.12,<7` (`L2`) |
| LHF-1 (zabezpieczenie `CLD`, `COLDST`) | naprawiony | `engine/main.asm:13-18` (jak B6) |
| LHF-2 (naprawa `@tekst` w `TextField` i `RoomCompiler`) | naprawiony | `widgets.py`, `logic.py`, `model.py` (jak B2–B4) |
| LHF-3 (`MAX_NODES` i strażnik `VISIBLE_OPTIONS`) | naprawiony | `model.py`, `engine/dialog.asm` (jak B1 i G3) |
| LHF-4 (`ask` w `ObjectForm` i `HotspotForm`) | naprawiony | `editor/forms.py` (jak G4.1) |
| LHF-5 (`.tools/windows/` + dolna wersja `PySide6`) | częściowo | `.tools/windows/` naprawione (`emulator.py:37`), dolna wersja `PySide6-Essentials` bez zmian (`>=6.12`) |
| LHF-6 (`_uses_cursor_color` obiekty + kolor tła) | naprawiony | `analysis.py:224-245` (jak B5) |
| LHF-7 (konfigurowalne kolory panelu) | naprawiony | `model.py:276-280` (`Panel`), `editor/game_view.py`, `engine/screen.asm` |
| LHF-8 (mysz w oknie podglądu) | naprawiony | `preview/window.py:72-97`, `preview/session.py:101-147` |
| LHF-9 (porządek w `conftest.py` i `ruff` w CI) | aktualny | Nadal brak kroku lintera w `ci.yml` (`L2`) |

---

## Próby na prawdziwym sprzęcie i Windows

### Prawdziwe Atari XL/XE (64 KB, PAL i — jeśli dostępne — NTSC)
1. **Zbuduj pliki próbne:** `aas build examples/zamek` (`zamek.xex`) oraz `aas build --under-rom examples/zamek` (`zamek-pod-rom.xex`).
2. **Ekran tytułowy i muzyka POKEY (`zamek.xex`):**
   - Uruchom grę z wyłączonym BASIC-iem (i osobno sprawdź zachowanie bez wciskania OPTION przy standardowym loaderze, aby zweryfikować `PORTB |= %10` w `main.asm:14-16`).
   - Poprawny wynik: wyraźny ekran tytułowy (białe litery na czarnym tle, bez artefaktów sprite'ów), melodia gra w równym tempie i płynnie zapętla się po zakończeniu; wciśnięcie przycisku natychmiast ją ucisza i czysto przechodzi do pierwszej lokacji bez pozostałości ustawień `AUDCTL` (efekt podniesienia listu brzmi prawidłowo).
3. **Pełne przejście i powrót na tytuł (`zamek.xex`):**
   - Przejdź grę do końca (lub przetestuj skróconą grę z `end_game` i `BASS 16BIT` w muzyce).
   - Poprawny wynik: po zakończeniu i wciśnięciu przycisku gra wraca na ekran tytułowy, muzyka startuje ponownie od początku, a ponowne rozpoczęcie gry zeruje flagi, zmienne i ekwipunek.
4. **Pionowy chód bohatera (gra próbna z `hero.up` i `hero.down` o innych wysokościach i kolorach niż `walk`):**
   - Chodź po skosie (góra-lewo, dół-prawo) i zatrzymuj bohatera w trakcie zmiany kierunku.
   - Poprawny wynik: brak „duchów” (pozostałych linii pikseli z wyższej klatki PMG), brak mignięć kolorów między klatkami.
5. **Klawisz `Reset`:**
   - Wciśnij `Reset` w trakcie gry, w trakcie ekranu tytułowego oraz w momencie zmiany lokacji.
   - Poprawny wynik: komputer wykonuje czysty zimny start (`COLDST = 1`), bez śmieci na ekranie ani zawieszenia.
6. **Pamięć pod ROM-em i różne loadery (`zamek-pod-rom.xex`):**
   - Wczytaj `zamek-pod-rom.xex` przez dostępne loadery (np. SIDE, SDrive, FujiNet, MyPicoDOS, DOS 2.5 — pamiętając o znanym ograniczeniu SpartaDOS X).
   - Poprawny wynik: plik ładuje się bez zawieszenia na segmentach `INITAD` (`P8`), a wszystkie 15 lokacji wyświetlają poprawne tła, zestawy znaków i teksty.

### Windows (paczka `atari-adventure-studio-win64.zip` na komputerze bez Pythona)
1. **Ścieżka z polskimi znakami i wysoki DPI (125% / 150%):**
   - Rozpakuj `win64.zip` do katalogu ze spacjami i polskimi znakami (np. `Testy ąę`) i uruchom `Atari Adventure Studio.exe`.
   - Poprawny wynik: okno startowe, edytor, tabela znaków ekranu tytułowego (wszystkie 16 kolumn) i okno podglądu mieszczą się bez ucinania etykiet; współrzędne kliknięć myszą w podglądzie trafiają dokładnie w hotspoty i odpowiedzi dialogu.
2. **Podgląd gry z ekranem tytułowym (po poprawce `P1`):**
   - Otwórz `zamek`, przejdź do `Gra → Ekran tytułowy` i naciśnij `F5`, potem poczekaj 2 sekundy, kliknij myszą na ekranie i naciśnij `Od początku`.
   - Poprawny wynik: brak okna błędu, muzyka gra, panel stanu pokazuje tryb „ekran tytułowy”, a kliknięcie przechodzi płynnie do gry.
3. **Brak urządzenia audio / zmiana słuchawek:**
   - Uruchom podgląd i „Posłuchaj” w `Dźwięki` przy wyłączonym/odłączonym urządzeniu wyjściowym audio.
   - Poprawny wynik: program nie zamyka się ani nie zawiesza, pokazuje komunikat o braku dźwięku na pasku stanu.
4. **Nowa gra, „Zapisz jako” i import animacji:**
   - Utwórz nową grę przez `Nowa gra…`, zmień coś, użyj `Zapisz jako…` oraz zaimportuj animacje z pliku Sprite Editora (`Importuj z pliku…`), a potem wyeksportuj `.xex`.
   - Poprawny wynik: wszystkie operacje kończą się czysto bez błędów uprawnień czy ścieżek, a wyeksportowany `.xex` uruchamia się w Altirze.

---

## Proponowana kolejność prac

1. **`P1`** — Jednowierszowa naprawa `MODE_NAMES` w `state_panel.py` + test `PreviewWindow.advance()` w `test_title.py`; przywraca działanie podglądu dla `examples/zamek` i każdej gry z ekranem tytułowym.
2. **`P3`** — Weryfikacja `resolve().is_relative_to()` i zastrzeżonych nazw urządzeń Windows w `model.py`; zamyka ryzyko bezpieczeństwa przy otwieraniu niezaufanych projektów.
3. **`P2`** — Limity `MAX_CHARSETS = 255` i `MAX_ANIMATIONS = 255` w `model.py`; zamyka ostatnie luki 8-bitowego kontraktu między Pythonem a silnikiem 6502.
4. **`P5`** — Poprawki importu animacji z commita `8b6540d` (wyścig z `watch_clock`, limit `MAX_NAME`, wybór pojedynczego pliku); domyka najnowszą funkcję bez osobnego PR.
5. **`P4`** — Zakaz mapowania polskiej litery na kod ekranowy `0`; usuwa pułapkę w edytorze czcionki i pasku statusu.
6. **`P6`** — Limit czasu w `Emulator._reply()` i domknięcie procesu w `Emulator.close()`; zabezpiecza okno podglądu przed trwałym zawieszeniem.
7. **`P7`** — Podniesienie limitu czasu w `tests/test_export.py`; stabilizuje pełne uruchamianie `pytest -n auto`.
8. **`L1` i `L2`** — Uzupełnienie `tools/LICENCJE.txt`, przypięcie `atari800` do SHA, wyczyszczenie zależności `pillow` i dodanie `ruff` w CI.
9. **`P8` i `L3`** — Zabezpieczenie 6 bajtów strony zerowej w `hide` i wykonanie prób na prawdziwym Atari XL/XE (odhaczenie `docs/proba-na-atari.md`).
10. **`L4` (a w kolejnym większym wydaniu `L5`)** — Drobne poprawki w `README.md`, komunikatach `model.py` i `save_as`, a następnie rozważenie zapisu stanu gry na Atari jako głównej nowej funkcji.

---

## Zakres i ograniczenia

- **Przejrzano dokładnie:** `abi.py`, `model.py`, `builder.py`, `logic.py`, `assets.py`, `music.py`, `rules.py`, `analysis.py`, `writer.py`, `emulator.py`, `game_state.py`, `player.py`, `listen.py`, `paths.py`, `problems.py`, `sprites.py`, `sprite_edit.py`, `cli.py`, `app.py`, `picture.py`, cały katalog `engine/` (`main.asm`, `screen.asm`, `title.asm`, `music.asm`, `player.asm`, `hero.asm`, `input.asm`, `text.asm`, `dialog.asm`, `script.asm`, `sound.asm`, `memory.asm`, `hardware.inc`), kluczowe moduły `editor/` (`document.py`, `window.py`, `sprite_view.py`, `font_view.py`, `title_view.py`, `game_view.py`, `forms.py`, `actions.py`, `canvas.py`, `layers.py`, `prefab_editor.py`, `sound_view.py`, `background.py`, `analyst.py`, `start.py`, `widgets.py`, `memory.py`) i `preview/` (`window.py`, `session.py`, `state_panel.py`, `audio.py`, `watcher.py`, `keys.py`, `settings.py`, `wheel.py`), a także `setup.py`, `pyproject.toml`, `.github/workflows/ci.yml`, `tools/package_windows.sh`, `tools/build_*.sh`, `tools/LICENCJE.txt`, `README.md`, `docs/audyt-projektu.md` i `docs/proba-na-atari.md`.
- **Przejrzano pobieżnie:** pozostałe pliki testowe z 39 modułów w `tests/` (szczegółowo sprawdzono `conftest.py`, `test_title.py`, `test_music.py`, `test_font.py`, `test_sprite_edit.py`, `test_sprite_view.py`, `test_save_as.py`, `test_project_file.py`, `test_document.py`, `test_preview.py`, `test_window.py`, `test_export.py`, `test_walk.py`, `test_memory.py`, `test_analysis.py`) oraz skrypty rysujące przykłady (`tools/draw_*.py`).
- **Nie badano:** katalogów pomocniczych `.agents/skills/` (zgodnie z zakresem), fizycznego sprzętu Atari XL/XE (brak dostępu do sprzętu w środowisku audytu) oraz uruchomienia GUI z fizycznym ekranem (testy Qt uruchamiano w `QT_QPA_PLATFORM=offscreen`).
- **Obszary, w których nie znaleziono błędów:**
  - *Zapis wieloplikowy i migracja ze starego formatu 1.4 → 1.5 (`Document.save()`):* kolejność zapisu (najpierw zasoby, potem `project.yaml`, na końcu usuwanie usuniętych i starych plików) oraz atomowe `os.replace` chronią przed utratą pracy przy przerwaniu zapisu.
  - *Analizator ukończalności (`rules.py`, `analysis.py`):* nie wykryto błędów fałszywie dodatnich ani fałszywie ujemnych ani rozbieżności z `script.asm` i `dialog.asm`; limity czasu i stanów działają poprawnie, a nieodwiedzone stany nie generują fałszywych ślepych zaułków.
  - *Brak karty dźwiękowej (`preview/audio.py`):* błędy PortAudio są przechwytywane i komunikowane bez przerywania podglądu.
  - *Uszkodzone pliki YAML/JSON/DSL:* głębokie zagnieżdżenia JSON/YAML, błędne typy, niepoprawne klucze mapowania YAML, przekroczenie rozmiaru muzyki (`3072 B`) i większość skrajnych wartości DSL są poprawnie zamieniane na `ProjectError` / `MusicError`.
- **Przyjęte założenia:** Ponieważ narzędzia binarne `.tools/` nie są obecne w świeżym klonie repozytorium na Windows, użyto `mads.exe` i `atari800.dll` pobranych z oficjalnego wydania `v1.11.0` (`win_amd64`) i wypakowanych do katalogu tymczasowego poza repozytorium; wszystkie skrypty próbne i kopie gier również trzymano poza repozytorium.
