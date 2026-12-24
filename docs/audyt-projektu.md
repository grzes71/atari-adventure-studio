# Audyt projektu Atari Adventure Studio

**Data audytu:** 24 grudnia 2026  
**Audytowana wersja:** `1.1.0` (gałąź `main`, commit `603138d`)  
**Zakres audytu:** silnik 6502/MADS (`engine/`), model danych, kompilator i analizator (`src/adventure_studio/`), edytor graficzny PySide6 (`editor/`), podgląd z emulatorem i audio (`preview/`), narzędzia budowania i paczkowania (`tools/`, `setup.py`, `.github/workflows/ci.yml`), przykładowe gry (`examples/`) oraz zestaw testów (`tests/`).

---

## 1. Podsumowanie wykonawcze — w jakim stanie jest projekt?

**Atari Adventure Studio znajduje się w stanie bardzo wysokiej dojrzałości inżynierskiej i produktowej (stabilne wydanie 1.1.0).** Nie jest to prototyp ani szkic, lecz kompletne, spójnie zaprojektowane środowisko do tworzenia gier przygodowych point-and-click dla 8-bitowego Atari XL/XE (64 KB, PAL i NTSC), które zrealizowało **100% zakresu zaplanowanego w Specyfikacji 2.0 oraz w planach Etapów 1–5**, a następnie zostało dopracowane o układ 10 czasowników i automatyczne wydania CI/CD.

### Kluczowe metryki projektu

| Obszar | Wartość | Ocena |
| --- | --- | --- |
| Kod Pythona (`src/adventure_studio/`) | **7 663 linie** (49 modułów) | Bardzo czytelny, modularny, konsekwentnie otypowany |
| Silnik 6502 MADS (`engine/`) | **2 529 linii** (11 plików `.asm` + `hardware.inc`) | Zwięzły (~5 KB z budżetu 8 KB), czysty podział odpowiedzialności |
| Testy automatyczne (`tests/`) | **5 177 linii** (**483 funkcje testowe** w 31 plikach) | Wyjątkowo wysokie pokrycie: jednostkowe, GUI (`offscreen`) i E2E w emulatorze |
| Analiza statyczna (`ruff check src tools`) | **0 błędów / ostrzeżeń** | Bardzo wysoka higiena kodu produkcyjnego |
| Przykładowe gry (`wieza`, `zamek`) | **3 lokacje** (7 kroków) oraz **15 lokacji** (53 kroki) | Obie w pełni ukończalne, zweryfikowane analizatorem i botem `Player` w PAL/NTSC |
| Budżet bloku logiki lokacji (`ROOM_BLOCK`) | Limit **2 048 B**; `wieza` max **974 B**, `zamek` max **896 B** | Ponad 55% zapasu na rozbudowę skryptów i dialogów w pojedynczej lokacji |
| Dystrybucja i CI/CD | Koła `.whl` (`linux_x86_64`, `win_amd64`) + paczka `win64.zip` bez Pythona | Pełna automatyzacja w GitHub Actions wraz z testem uruchomienia `.exe` na ścieżce z `ąę` |

### Najmocniejsze strony architektury

1. **Jedno źródło prawdy (Single Source of Truth):**
   - Kontrakt binarny między Pythonem a 6502 jest zdefiniowany wyłącznie w `src/adventure_studio/abi.py`, skąd generowany jest `abi.inc` dla asemblera MADS.
   - Nie istnieje osobny „udawany” silnik gry w Pythonie na potrzeby podglądu — podgląd (F5) buduje prawdziwy plik `.xex` i uruchamia go w `libatari800`, eliminując ryzyko rozbieżności między edytorem a komputerem docelowym.
   - Z kolei formalny model reguł w `src/adventure_studio/rules.py` (używany przez analizator ukończalności `aas check`) jest weryfikowany w testach krzyżowych z prawdziwym silnikiem 6502 na setkach losowych ruchów oraz pełnych przejściach gier.
2. **Bezpieczeństwo danych i ergonomia pracy twórcy:**
   - Atomowy zapis plików JSON przez plik tymczasowy i `os.replace` (`writer.py`), czytelne formatowanie zachowujące czyste diffy w Gicie, wielopoziomowe `Cofnij`/`Ponów` ze scalaniem ciągłych edycji (`merge`) oraz bezpieczne wykrywanie zmian i konfliktów na dysku (`Watcher` + `Document.check_disk()`).
   - Gorące przeładowanie w podglądzie z zachowaniem bieżącej lokacji, flag, zmiennych i przedmiotów (`Session._restore()`).
   - Weryfikacja kompresji ZX0 v1 w locie (`zx0_pack()` natychmiast rozpakowuje każdy blok przez `zx0_unpack()` i porównuje bajt po bajcie z oryginałem) oraz pamięć podręczna SHA-256 przyspieszająca kolejne kompilacje.
3. **Przemyślana organizacja pamięci Atari 64 KB:**
   - Małe gry mieszczą się w zwykłej pamięci (`$4000–$9FFF`) i nie dotykają obszarów pod ROM-em, dzięki czemu działają z każdym loaderem (w tym SpartaDOS X).
   - Duże gry automatycznie wykorzystują dodatkowe 14 KB pod ROM-em OS (`$C000–$CFFF` oraz `$D800–$FFF9`, z zachowaniem wektorów procesora `$FFFA–$FFFF`), kopiowane podczas ładowania segmentami `INI` i czytane przy wygaszonym ekranie z wyłączonymi przerwaniami (`SEI`, `NMIEN=0`).
   - DLI w `engine/screen.asm` rozróżnia przerwania po `VCOUNT` (`51` vs `87`), co działa identycznie w PAL i NTSC, a zmiany rejestrów kolorów po `sta WSYNC` mieszczą się przed pierwszym cyklem widocznego pola gry i przed badline DMA ANTIC-a.

---

## 2. Błędy do poprawy (Bugs)

Podczas audytu nie stwierdzono błędów krytycznych blokujących typową pracę, ale wykryto i empirycznie potwierdzono **7 rzeczywistych błędów** (od usterek walidacji i UI prowadzących do błędnych napisów w grze lub możliwego uszkodzenia wskaźnika w 6502 przy skrajnych danych, po zachowanie sprzętowe na prawdziwym Atari XL/XE).

### B1. [Średni/Wysoki] Przepełnienie 8-bitowego indeksu w `engine/dialog.asm` powyżej 126 węzłów dialogu

- **Lokalizacja:** `engine/dialog.asm` (linie 42–49), `src/adventure_studio/model.py` (linie 576–592), `src/adventure_studio/logic.py` (linie 323–336).
- **Opis techniczny:**
  W `model.py` zdefiniowano limity `MAX_OBJECTS = 32`, `MAX_STATES = 62`, `MAX_HOTSPOTS = 20`, `MAX_WALK_AREAS = 8`, `MAX_OPTIONS = 4`, ale **nie nałożono limitu na liczbę węzłów w jednym dialogu (`len(dialog.nodes)`)**. Tymczasem w `engine/dialog.asm` procedura `do_dialog` oblicza offset w tablicy wskaźników węzłów w 8 bitach:
  ```asm
  node    asl
          tay
          iny                     ; pomiń bajt liczby węzłów
          lda (dialog_ptr),y
          sta node_ptr
          iny
          lda (dialog_ptr),y
  ```
  - Dla węzła o indeksie **`127`** (`$7F`): `asl` daje `254` (`$FE`), pierwsze `iny` daje `Y = 255` (`$FF`), a drugie `iny` **zawija rejestr `Y` do `0`**, odczytując bajt liczby węzłów zamiast starszego bajtu adresu `node_ptr` (skok pod losowy adres w pamięci!).
  - Dla węzła o indeksie **`128`** (`$80`): `asl` zeruje akumulator i dialog wraca do węzła `0`.
- **Weryfikacja:** Dialog ze 128 krótkimi węzłami przechodzi bez żadnego błędu `load_project()`, `find_problems()` oraz `compile_room()` (skompilowany blok lokacji zajmuje tylko **1 491 B** z dostępnych **2 048 B**).
- **Rekomendacja:** Dodać `MAX_DIALOG_NODES = 126` w `model.py` (oraz analogicznie limit liczby dialogów na lokację, np. `MAX_ROOM_DIALOGS = 64`), albo przejść w `dialog.asm` na 16-bitowe dodawanie do `dialog_ptr`.

### B2. [Średni] Przycisk `@` („Wstaw tekst wspólny”) w odpowiedziach domyślnych i tekstach wspólnych kompiluje dosłowny napis `"@nazwa"` do gry

- **Lokalizacja:** `src/adventure_studio/editor/game_view.py` (linie 288, 326), `src/adventure_studio/editor/widgets.py` (linie 412, 446–450), `src/adventure_studio/logic.py` (linie 55–62).
- **Opis techniczny:**
  Strony `DefaultTexts` (domyślne odpowiedzi czasowników) oraz `SharedTextPage` (edycja tekstów wspólnych) w gałęzi `Gra → Teksty` używają widżetu `TextField()`. Widżet ten wyświetla przycisk `@` („Wstaw tekst wspólny”) i po wpisaniu lub wybraniu np. `@cisza` pokazuje poprawny opis `wspólny tekst: ...` bez czerwonego obramowania błędu. `Document.problems()` również zwraca `[]`.
  Jednak funkcja `shared_texts()` w `logic.py` oraz `builder.py` (linia 142) **nie rozwijają referencji `@nazwa`** wewnątrz `texts.defaults` ani `texts.shared` — kodują do pliku `.xex` literalne znaki ASCII `"@cisza"`, które bohater wypowiada na ekranie Atari. W `SharedTextPage` można w ten sposób wstawić nawet samoodwołanie `@a` w tekście `a`.
- **Rekomendacja:** Dodać do `TextField` parametr `allow_shared: bool = True` i przekazać `allow_shared=False` w `DefaultTexts` oraz `SharedTextPage` (ukrywając przycisk `@` i traktując `@` jako zwykły znak tekstu z czytelnym licznikiem wierszy), bądź rozwijać `@klucz` w ` defaults` na etapie kompilacji i refaktoryzacji nazw w `document.py`.

### B3. [Niski/Średni] Wielowierszowy `@tekst` w polu jednowierszowym nie pokazuje błędu w formularzu, a dwuklik na liście `Problemy` nie zaznacza błędnego elementu

- **Lokalizacja:** `src/adventure_studio/editor/widgets.py` (linie 446–456), `src/adventure_studio/logic.py` (linie 187–196), `src/adventure_studio/editor/dialog_view.py` (linia 44), `src/adventure_studio/editor/window.py` (linie 664–682).
- **Opis techniczny:**
  1. W `TextField._size()` gałąź `if text.startswith("@"):` kończy się instrukcją `return` przed sprawdzeniem `if self.single and lines > 1:`. Gdy użytkownik wybierze wielowierszowy tekst wspólny `@dlugi` jako treść odpowiedzi w dialogu (`TextField(single=True)`), pole w formularzu nie dostaje czerwonej ramki `BAD_FIELD`, mimo że kompilator lokacji zgłasza błąd na dolnej liście `Problemy`.
  2. W `RoomCompiler.text()` (`logic.py:193–196`) zmienna `text` jest nadpisywana rozwiniętą treścią (`text = shared[text[1:]]`) *przed* rzuceniem wyjątku `ProjectError(file or self.file, text, "tekst musi zmieścić się w jednym wierszu (38 znaków)")`. Przez to `problem.item` zawiera rozwinięte zdanie zamiast `"@dlugi"`, a funkcja `holders()` szukająca w JSON-ie (gdzie zapisano `"@dlugi"`) zwraca pustą listę — dwuklik na problemie otwiera dialog, ale **nie przełącza zaznaczenia na wadliwy węzeł** (analogicznie dla nazwy hotspotu `@dlugi`).
- **Rekomendacja:** Zachować oryginalny identyfikator `raw_text = text` do pola `ProjectError.item` w `RoomCompiler.text()` i sprawdzać `encode_text(shared_value)` w `TextField._size()` również dla `text.startswith("@")`.

### B4. [Niski/Średni] `reference_problems()` i `load_project()` pomijają walidację `@tekst` w `Hotspot.name`

- **Lokalizacja:** `src/adventure_studio/model.py` (linie 562–574), `src/adventure_studio/problems.py` (linie 11–26).
- **Opis techniczny:**
  Metoda `_Checker.hotspot()` nie wywołuje `self.text(spot.name)` (w odróżnieniu od `item.look`, `node.text`, `option.text`, `say` i `end_game`). W rezultacie:
  - `load_project()` nie zgłasza błędu przy `spot.name = "@nie_ma_takiego"` (wykrywa go dopiero późniejszy `compile_room()`),
  - w edytorze funkcja `find_problems()` uruchamia `compile_room()` wyłącznie wtedy, gdy lista `reference_problems()` jest pusta (`if not problems:`), więc błąd nieistniejącego `@tekstu` w nazwie hotspotu pozostaje ukryty, dopóki w całym projekcie istnieje jakikolwiek inny błąd referencji.
- **Rekomendacja:** Dodać `self.text(spot.name)` w `_Checker.hotspot()`.

### B5. [Niski] Ostrzeżenie o kolorze kursora (`_uses_cursor_color`) pomija obiekty lokacji oraz przypadek kursora w kolorze tła

- **Lokalizacja:** `src/adventure_studio/analysis.py` (linie 220–229).
- **Opis techniczny:**
  1. `_uses_cursor_color()` sprawdza wyłącznie statyczną mapę tła `render_map(name, project)`, pomijając całkowicie prefaby przypisane do stanów obiektów (`room.objects`), które równie dobrze mogą używać kafli z bitem 7 (`>= 128`) i pikselami `11` (`COLPF3`).
  2. Funkcja nie ostrzega, gdy `room.colors[4] & 0xFE == room.colors[0] & 0xFE` (kolor kursora `COLPF3` identyczny z kolorem tła `COLBK`), w którym to przypadku kursor staje się zupełnie niewidoczny na całym ekranie lokacji nawet bez żadnego kafla z bitem 7.
- **Rekomendacja:** Uwzględnić kafle stanów `room.objects` oraz dodać ostrzeżenie, gdy kolor 4 ma ten sam odcień i jasność co kolor 0 (tło).

### B6. [Niski] Obsługa klawisza `RESET` i flagi `D` na prawdziwym Atari XL/XE

- **Lokalizacja:** `engine/main.asm` (linie 13–19), `engine/memory.asm` (linie 4–23), `docs/proba-na-atari.md` (linia 32).
- **Opis techniczny:**
  1. Dokument `docs/proba-na-atari.md` wymaga: *„Klawisz Reset zaczyna grę od nowa albo ponownie uruchamia komputer, a nie zostawia śmieci na ekranie”*. Obecnie `engine/main.asm` nie ustawia flagi zimnego startu `COLDST` (`$0244 = 1`) ani wektorów `DOSINI`/`CASINI`. Na prawdziwym Atari XL/XE wciśnięcie `RESET` wywołuje *warmstart* OS, który otwiera ekran `E:` pod `$9C20–$9FFF` — zamazując ostatni kilobajt obszaru `DATA` (`$4000–$9FFF`), w którym mogą leżeć spakowane bloki gry — a następnie wraca do DOS/Memo Pada zamiast czysto zrestartować komputer lub grę.
  2. Na komputerach Atari XL/XE zapis `NMIEN = 0` w `rom_off` maskuje przerwania DLI i VBI, ale **nie maskuje przerwania klawisza System Reset (`RNMI`)**. Wciśnięcie `RESET` dokładnie w ułamku sekundy, gdy `PORTB` ma wyłączony ROM (podczas `load_room` lub `hide`), spowoduje skok procesora pod wektor `$FFFA–$FFFB` w pamięci RAM (który jest niezainicjalizowany, mimo że `abi.py` zostawia wolne 6 bajtów `$FFFA–$FFFF`).
  3. W `start` (`engine/main.asm:13`) brakuje instrukcji `cld` (1 bajt) zabezpieczającej arytmetykę `adc`/`sbc` na wypadek niestandardowego loadera `.xex`, który zostawiłby ustawiony tryb dziesiętny BCD.
- **Rekomendacja:** Dodać `cld` oraz `lda #1 / sta $0244` (`COLDST`) w `start`, a przed pierwszym wyłączeniem ROM-u wpisać w RAM pod `$FFF9` instrukcję `rti` (lub procedurę włączającą ROM i skaczącą pod `($FFFC)`) i ustawić wektor `$FFFA` w RAM.

### B7. [Niski] Wyszukiwanie `mads.exe` i `atari800.dll` na Windows przy pracy ze źródeł

- **Lokalizacja:** `src/adventure_studio/emulator.py` (linie 36–54), `src/adventure_studio/paths.py` (linia 10), `setup.py` (linie 17–20), `tools/build_windows_tools.sh` (linia 8).
- **Opis techniczny:**
  Skrypt `build_windows_tools.sh` buduje narzędzia dla Windows do `.tools/windows/{mads.exe,atari800.dll}`, skąd pobiera je `setup.py` podczas składania koła `.whl`. Natomiast przy uruchomieniu z repozytorium na Windows (`pip install -e .`, gdy `paths.INSTALLED == False`), funkcja `_find()` w `emulator.py` sprawdza wyłącznie `.tools/mads.exe` oraz `.tools/atari800.dll`, pomijając podkatalog `.tools/windows/`.
- **Rekomendacja:** Dodać `TOOLS / "windows" / name` (gdy `sys.platform == "win32"`) do listy `candidates` w `emulator.py`.

---

## 3. Luki do załatania (Gaps)

Poniższe punkty nie są błędami wykonania obecnego kodu, lecz lukami funkcjonalnymi, ergonomicznymi lub procesowymi pomiędzy obecnym stanem a pełnym potencjałem wersji 1.x.

### G1. Nieodhaczona próba na fizycznym sprzęcie Atari XL/XE

W pliku `docs/proba-na-atari.md` lista 12 punktów kontrolnych dla `zamek.xex` oraz `zamek-pod-rom.xex` pozostaje nieodhaczona (`[ ]`), a dokumentacja Etapu 5 wprost zaznacza, że testy przeprowadzano dotychczas w emulatorze `libatari800`. Próba na prawdziwym komputerze (z SDrive / SIDE / FujiNet i odbiornikiem CRT/LCD) jest kluczowa do ostatecznego potwierdzenia zachowania przy zmianie `PORTB`, współpracy z różnymi loaderami DOS, czytelności czcionki oraz klawisza `RESET`.

### G2. Globalny limit 12 przedmiotów na całą grę zamiast limitu pojemności ekwipunku

- W `abi.py` i `engine/main.asm` stan gry `ITEMS` (`$A060–$A09F`) oraz tablica `ITEM_START` obsługują **64 przedmioty**.
- Mimo to `model.py` (linia 21) narzuca `MAX_ITEMS = 12` na cały projekt wyłącznie dlatego, że panel ekwipunku ma 3 wiersze po 4 pola i nie przewija się.
- W praktyce już 15-lokacyjny przykład `examples/zamek` zużywa 9 z 12 możliwych przedmiotów. W dłuższej grze na 18–22 lokacje gracz zwykle zużywa część przedmiotów na wcześniejszych etapach i nigdy nie niesie więcej niż kilku naraz, ale obecny limit blokuje dodanie 13. przedmiotu w całym projekcie.

### G3. Limit 4 odpowiedzi *w ogóle* w węźle dialogu zamiast 4 *widocznych* odpowiedzi

- Specyfikacja (`docs/superpowers/specs/2026-12-24-atari-adventure-studio-design.md`, linia 154) zakłada: *„Węzeł ma wypowiedź i do 4 widocznych odpowiedzi. Odpowiedź może mieć warunki...”*.
- Obecnie `model.py` (`MAX_OPTIONS = 4`) oraz `DialogView` ograniczają łączną liczbę odpowiedzi zdefiniowanych w węźle do 4, co utrudnia budowanie rozgałęzionych rozmów zależnych od stanu gry (np. 6 wariantowych pytań z warunkami, z których w danym momencie aktywne są najwyżej 3–4).
- Uwaga: przed zwiększeniem limitu odpowiedzi w węźle w `model.py` **konieczne** jest dodanie w `engine/dialog.asm` (w `show_node`, przed `sta shown_option,x`) warunku `cpx #MAX_OPTIONS / bcs done`, ponieważ tablica `shown_option` ma 4 bajty, a panel mieści 4 wiersze opcji.

### G4. Drobne luki spójności UX w edytorze PySide6

1. **Brak szybkiego tworzenia nazw z warunków obiektu i hotspotu:** `ObjectForm` (`forms.py:281`) i `HotspotForm` (`forms.py:361`) tworzą `ConditionList()` bez argumentu `ask`. W świeżo utworzonej grze (`Nowa gra…`, gdzie nie ma jeszcze żadnej flagi, zmiennej ani przedmiotu) przycisk `Dodaj warunek` jest wyszarzony, podczas gdy w zakładce `Reguły` i w `Dialogach` ten sam widżet pozwala od razu utworzyć nową flagę/zmienną/przedmiot z listy rozwijanej.
2. **Opóźniona walidacja nazwy hotspotu w formularzu:** `HotspotForm.name` sprawdza podczas pisania jedynie `text.strip()`, nie oznaczając pola czerwoną ramką przy wpisaniu znaku spoza czcionki lub przekroczeniu 38 znaków (inaczej niż `ItemPage.label` czy `TextField`).
3. **Nawigacja z błędu pozycji startowej:** Dwuklik na błędzie `project.json: start: pozycja startowa leży poza strefami ruchu` otwiera stronę `Gra → Ustawienia` (gdzie pole `Start` jest nieedytowalnym napisem odsyłającym do warstwy `Postacie`), zamiast od razu otworzyć lokację startową na warstwie `Postacie`.
4. **Zmiana numeru postaci NPC (`actor` 1 ↔ 2):** `ActorForm._change_number()` zamienia numery NPC w lokacji, ale nie przepisuje odwołań `anim.actor` w istniejących regułach, skryptach i dialogach tej lokacji.
5. **Wybór pustego katalogu w `Nowa gra…` na Windows:** `ask_new_game()` (`editor/start.py:18`) używa `QFileDialog.getSaveFileName`. W natywnym oknie systemu Windows wybranie istniejącego pustego katalogu powoduje wejście do środka zamiast zatwierdzenia ścieżki, mimo że komunikat `create_game()` sugeruje *„wybierz albo utwórz pusty”*.

### G5. Ostrzeżenia w pierwszym przykładzie edukacyjnym (`examples/wieza`)

Po otwarciu `examples/wieza` (pierwszej gry polecanej w rozdziale „Pierwsze kroki” w `README.md`) panel `Problemy` od razu pokazuje 3 żółte ostrzeżenia `tło używa koloru 4, który jest też kolorem kursora` (dla `karczma`, `podworze` i `wieza`). Choć w testach odnotowano, że użycie piątego koloru w grafice „Wieży” było celowe, nowy użytkownik widzi ostrzeżenia w oficjalnym wzorcu już przy pierwszym kontakcie z programem (dla porównania większy przykład `examples/zamek` ma 0 ostrzeżeń).

### G6. Ograniczenie przestrzenne analizatora `aas check`

Analizator `rules.py` operuje na stanie logicznym `(room, flags, vars, items)` bez śledzenia bieżącej strefy ruchu bohatera w obrębie lokacji. Jeżeli lokacja posiada dwie rozłączne strefy ruchu osiągalne z dwóch różnych wejść (np. lewy i prawy brzeg rzeki), analizator uzna hotspoty na prawym brzegu za osiągalne po wejściu na lewy brzeg. Ograniczenie to jest jasno udokumentowane w `README.md` i uzupełnione statycznym ostrzeżeniem o niepołączonych strefach ruchu, warto jednak mieć je na uwadze przy projektowaniu zagadek przestrzennych.

### G7. Luki w CI/CD, testach i wsparciu platform

1. **Brak wsparcia dla macOS (`darwin`):** `setup.py`, `emulator.py` i `.github/workflows/ci.yml` obsługują wyłącznie `linux_x86_64` i `win_amd64`. Przy stosunkowo niewielkim nakładzie pracy (kompilacja `mads` przez FPC i `libatari800.dylib` przez Clang w macOS runnerze GitHub Actions) program mógłby działać na trzech głównych systemach desktopowych.
2. **Brak `ruff` i raportu `coverage` w CI oraz drobny dług w importach testów:** `src/` i `tools/` mają 0 błędów w `ruff`, ale `ruff check tests` zgłasza 4 nieużywane importy (`F401`) oraz 89 ostrzeżeń `F811` wynikających z importowania fixture'ów Pytesta pomiędzy modułami testowymi (`from test_editor import window`) zamiast umieszczenia ich w `tests/conftest.py`.
3. **Sztywne importy w `conftest.py` i `assets.py`:** `tests/conftest.py` importuje na szczycie `builder.build` (a `assets.py` importuje `zx0`), przez co nawet czysto jednostkowe testy modelu danych (`test_model.py`, `test_geometry.py`, `test_writer.py`) nie uruchamiają się w środowisku bez zainstalowanego pakietu `zx0`.
4. **Wąski przedział wersji `PySide6-Essentials>=6.12,<7` w `pyproject.toml`:** Zestaw testów GUI działa bez zmian również na `PySide6-Essentials 6.11.x`, więc obniżenie dolnej granicy zależności ułatwi instalację z `pip` w istniejących środowiskach Pythona.

---

## 4. Cele łatwe do osiągnięcia (Low-Hanging Fruits)

Poniższe zadania wymagają niewielkiego nakładu pracy (od kilkunastu minut do kilku godzin każde), nie naruszają formatu projektu `version: 1` i przynoszą natychmiastowy zysk w jakości lub wygodzie użytkowania:

| # | Cel | Szacowany nakład | Efekt dla użytkownika / projektu |
| --- | --- | --- | --- |
| **LHF-1** | **Zabezpieczenie `RESET`, `RNMI` i `CLD` w silniku 6502** (`engine/main.asm`, `engine/memory.asm`) | ~30 min | Gwarancja czystego restartu bez śmieci na ekranie na prawdziwym Atari XL/XE (spełnienie punktu z `proba-na-atari.md`). |
| **LHF-2** | **Naprawa `@tekst` w `TextField` i `RoomCompiler`** (`widgets.py`, `game_view.py`, `logic.py`, `model.py`) | ~1 godz. | Usunięcie pułapki kompilującej literalne `"@nazwa"` w tekstach domyślnych/wspólnych oraz poprawa nawigacji dwuklikiem z listy `Problemy` (naprawa B2, B3, B4). |
| **LHF-3** | **Dodanie `MAX_DIALOG_NODES = 126` oraz strażnika `MAX_OPTIONS` w `engine/dialog.asm`** | ~45 min | Zabezpieczenie przed przepełnieniem 8-bitowego indeksu (B1) i możliwość dopuszczenia >4 warunkowych odpowiedzi w węźle dialogu, z których widoczne są pierwsze 4 (zamknięcie G3). |
| **LHF-4** | **Przekazanie `ask` do `ConditionList` w `ObjectForm` i `HotspotForm`** (`forms.py`, `window.py`) | ~30 min | Możliwość dodawania nowych flag, zmiennych i przedmiotów wprost z panelu obiektu i hotspotu od pierwszej minuty pracy nad nową grą. |
| **LHF-5** | **Obsługa `.tools/windows/` w `emulator.py` + poluzowanie dolnej wersji `PySide6-Essentials>=6.11,<7`** | ~15 min | Bezproblemowe uruchamianie testów i edytora bezpośrednio z repozytorium na Windows. |
| **LHF-6** | **Uzupełnienie `_uses_cursor_color()` o obiekty lokacji i test `colors[4] == colors[0]`** (`analysis.py`) | ~30 min | Wykrywanie niewidocznego kursora (kursor w kolorze tła) oraz kolizji koloru kursora w obiektach ze stanami (B5). |
| **LHF-7** | **Konfigurowalne kolory panelu dolnego (`PANEL_BACK`, `PANEL_TEXT`) w `project.json`** | ~1–2 godz. | Obecnie kolory panelu są zahardkodowane w `engine/screen.asm` (`$92` i `$0C`); dodanie 2 opcjonalnych pól z domyślnymi wartościami pozwoli dopasować klimat panelu do gry bez łamania kompatybilności. |
| **LHF-8** | **Sterowanie myszą w oknie `PreviewWindow`** (`preview/window.py`) | ~2–3 godz. | Klikanie i wskazywanie myszą bezpośrednio na obrazie emulatora w podglądzie na PC (przez naprowadzanie wirtualnego joysticka lub opcjonalny tryb deweloperski pozycji kursora) znacząco przyspieszy testowanie zagadek. |
| **LHF-9** | **Porządki w `tests/conftest.py` i dodanie kroku `ruff check` do `.github/workflows/ci.yml`** | ~45 min | 0 ostrzeżeń lintera w całym repozytorium (`src`, `tests`, `tools`), automatycznie pilnowane przy każdym PR. |

---

## 5. Możliwości rozwoju (Roadmap)

Architektura projektu (kompaktowy silnik ~5 KB z 8 KB, abstrakcja `load_room`, pole `target` w `project.json`, wydzielony blok `STATE` pod `$A000`) daje bardzo solidny fundament pod dalszy rozwój bez konieczności przepisywania rdzenia.

### Kierunek 1: Rozbudowa możliwości gier na Atari 64 KB (wersje 1.2 – 1.3)

1. **Przewijany ekwipunek i odblokowanie do 64 przedmiotów w grze:**
   Tablica `ITEMS` w silniku ma już 64 bajty (`$A060–$A09F`). Dodanie przewijania wierszy ekwipunku w panelu (np. strzałki `▲`/`▼` w kolumnie 39 lub przewijanie joystickiem poniżej dolnego wiersza) pozwoli zdjąć limit `MAX_ITEMS = 12` dla całego projektu, otwierając drogę do dużych, wielowątkowych przygodówek.
2. **Zapis i wczytywanie stanu gry na Atari (Save / Load):**
   W `abi.py` blok `FLAGS..FACING` (`$A000–$A0A3`, zaledwie **164 bajty**) został już ułożony specjalnie pod zapis stanu gry. Ponieważ podczas normalnej rozgrywki systemowy ROM Atari OS pozostaje włączony, silnik może niewielkim kosztem pamięciowym zapisywać i wczytywać plik stanu przez standardowe CIO (`D:SAVE.GAM`) — np. pod klawiszami klawiatury Atari lub z menu pod `SELECT`/`OPTION`.
3. **Muzyka w tle na układzie POKEY:**
   Efekty dźwiękowe w `engine/sound.asm` wykorzystują wyłącznie kanał 1 (`AUDF1`/`AUDC1`), pozostawiając kanały 2–4 POKEY wolne. Pozwala to dodać prosty 2–3-kanałowy odtwarzacz muzyki tła przypisanej do lokacji (lub import z narzędzia `atari-music`) przy zachowaniu efektów dźwiękowych na kanale 1, a w silniku zostało jeszcze ok. **3 KB wolnego miejsca** (`$2000–$3FFF`).
4. **Drobne wzbogacenia wizualne silnika:**
   - Animowane kafle tła (cykliczna podmiana wybranych znaków w zestawie `CHARSET_A`/`CHARSET_B` co N ramek VBI — woda, pochodnie, migające ekrany, prawie bez kosztu RAM).
   - Ekran tytułowy / plansza powitalna przed wejściem do pierwszej lokacji.
   - Zestawy językowe czcionki i czasowników (EN, DE, CS, ES) — podmiana tablicy glifów w `make_font.py` i szablonu czasowników otworzyłaby Atari Adventure Studio na całą międzynarodową społeczność Atari (AtariAge, ABBUC, Kaz Kompo / Silly Venture).

### Kierunek 2: Samowystarczalność edytora („All-in-One Studio”)

1. **Wbudowany mikro-edytor znaków `.fnt` oraz sprite'ów PMG:**
   Obecnie tworzenie znaków i sprite'ów wymaga zewnętrznych programów (Atari FontMaker, Sprite Editor), podczas gdy w `prefab_editor.py` i `sprite_view.py` istnieje już podgląd palety, siatki kafli i klatek animacji oraz mechanizm `Cofnij`/`Ponów`. Dodanie prostego edytora pikseli 4×8 (dla znaku ANTIC 4) oraz 8×24 (dla klatki PMG) pozwoliłoby tworzyć i poprawiać całą grę od zera bez opuszczania programu.
2. **Import obrazka PNG jako tła lokacji (integracja z `atari-charset-trainer` / konwerterem ANTIC 4):**
   Możliwość wskazania pliku PNG (160×144) i automatycznego wygenerowania z niego pary zestawów znaków `charset_a` + `charset_b` (po 128 znaków dla górnej i dolnej połowy ekranu) oraz prefabów tła radykalnie obniżyłaby próg wejścia dla grafików przyzwyczajonych do współczesnych programów graficznych.
3. **Uwzględnienie stref ruchu (`walk`) w analizatorze ukończalności (`aas check`):**
   Rozszerzenie `State` w `rules.py` o indeks spójnej składowej strefy ruchu, w której znajduje się bohater po `start` i każdym `goto_room` (jedynie w lokacjach, w których `connected(room.walk) == False`), wyeliminowałoby fałszywie pozytywne przejścia przy rozłącznych strefach ruchu praktycznie bez zwiększenia przestrzeni stanów w zwykłych lokacjach.

### Kierunek 3: Nowe nośniki i rozszerzona pamięć (wersja 2.0)

1. **Eksport gotowych obrazów dyskietek `.atr` (bootowalnych):**
   Dodanie w eksporterze opcji zapisu nie tylko surowego `.xex`, ale też gotowego bootowalnego obrazu `.atr` (z lekkim mikro-loaderem binarnym i opcjonalnym miejscem na plik zapisu stanu gry) ułatwi uruchamianie gier w emulatorach, na FujiNet, SDrive-MAX oraz nagrywanie na fizyczne dyskietki.
2. **Wsparcie `target: "xe128"` (Atari 130XE — bankowane 64 KB w oknie `$4000–$7FFF`) oraz kartridży (`target: "cart"`):**
   Dzięki temu, że w obecnym silniku **tylko jedna procedura (`load_room` w `engine/screen.asm`) wie, skąd rozpakowywane są bloki lokacji i zestawów znaków**, dodanie przełączania banków `PORTB` dla 130XE lub rejestrów bankowania kartridża (np. AtariMax 1 Mb / XEGS / SIC!) nie wymaga zmian w interpreterze skryptów, dialogach ani obsłudze obiektów, a zwiększy pojemność gry z ~15–22 lokacji do **50–80 lokacji** z bogatą oprawą dźwiękową i animacjami.
3. **Obsługa myszy Atari ST / Amiga w silniku 6502 oraz pakiety edytora dla macOS:**
   Opcjonalna obsługa myszy w drugim porcie joysticka na prawdziwym Atari oraz publikacja pakietu dla macOS (Apple Silicon) w GitHub Releases dopełniłyby zarówno stronę retro-sprzętową, jak i współczesną dostępność narzędzia.
