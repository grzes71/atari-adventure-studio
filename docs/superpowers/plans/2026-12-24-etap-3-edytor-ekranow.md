# Etap 3: edytor ekranów — plan wdrożenia

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `aas edit KATALOG` otwiera okno, w którym lokacje z etapu 1 (tło, obiekty, hotspoty, strefy, postacie, kolory) da się odtworzyć bez ręcznej edycji JSON.

**Architecture:** Dokument bez Qt trzyma modele Pydantic wszystkich plików projektu, zmienia je w całości i zapisuje; na nim stoją cofanie i lista problemów. Okno PySide6 rysuje lokację w Pythonie z tych samych kafli, które pakuje builder, a do grania otwiera okno podglądu z etapu 2.

**Tech Stack:** Python 3.11+, Pydantic 2, PySide6-Essentials 6.12, Pillow, pytest 9. Nowych bibliotek nie ma.

**Spec:** `docs/superpowers/specs/2026-12-24-atari-adventure-studio-design.md`

## Wynik próby z 24 grudnia 2026

- Lokacja narysowana w Pythonie (kafle, obiekty, bohater, NPC) zgadza się z obrazem z emulatora co do piksela we wszystkich 3 lokacjach przykładu; różni się tylko kursor. Rysowanie trwa około 3 ms.
- Wszystkie pliki przykładu po wczytaniu do modelu i zapisaniu (`model_dump(mode="json", by_alias=True, exclude_unset=True)`) mają identyczną treść. Reguły i skrypty przechodzą więc przez edytor bez zmian.
- Okno edytora istnieje tylko jako szkic; myszy i przeciągania nie sprawdzano.

## Zakres

**Nie wchodzi:** edycja reguł, skryptów, dialogów, flag, zmiennych i przedmiotów (etap 4); edytor pikseli znaków i sprite'ów. Pliki `.fnt` powstają w osobnym programie, na przykład Atari FontMaker, a sprite'y w Sprite Editorze. Edytor pokazuje ich zmiany zaraz po zapisie.

Ustalone 24 grudnia 2026: edytor prefabów jest w tym etapie, a edytora znaków nie ma.

**Opcja spoza specyfikacji:** import tła z obrazka PNG (zadanie 8). Wykonuje się je tylko po osobnej zgodzie; reszta planu od niego nie zależy.

## Global Constraints

- Format plików projektu się nie zmienia: gra zapisana w edytorze buduje się poleceniem `aas build`.
- Edytor nie zmienia treści, której nie pokazuje: `rules`, `on_enter`, `on_exit`, dialogów, plików `*.sprite.json`.
- Limity pochodzą z `model.py`; w edytorze nie ma ich kopii.
- Projekt z błędami da się otworzyć, edytować i zapisać. Błąd składni w pliku JSON blokuje tylko otwarcie i podaje nazwę pliku.
- Zapis jest atomowy: plik tymczasowy o nazwie zaczynającej się od `.` w tym samym katalogu, potem `replace`. Zapisują się tylko zmienione pliki.
- Każda zmiana projektu, także utworzenie i usunięcie pliku, da się cofnąć.
- Nazwy plików tworzonych w edytorze: `[a-z0-9_]+`, najwyżej 40 znaków.
- Teksty okna są po polsku. Program działa w systemach Windows i Linux, także z katalogu ze spacjami i polskimi znakami.

## Review Focus

1. Plik zmieniony na dysku (Sprite Editor, FontMaker, edytor tekstu), gdy w edytorze są niezapisane zmiany: nic nie ginie bez pytania (zadanie 5).
2. Zmiana nazwy lub usunięcie używanego prefabu albo lokacji: odwołania w regułach i dialogach zmieniają się razem z nazwą, a usunięcie używanego elementu jest odmówione z listą miejsc (zadanie 2).
3. Błąd zapisu (dysk pełny, plik tylko do odczytu): stary plik zostaje cały, okno mówi, co się stało, a zmiany nadal są oznaczone jako niezapisane (zadania 2 i 5).
4. Przeciąganie poza ekran, rysowanie prostokąta „od prawej do lewej” i zmiana rozmiaru do zera: wynik zawsze mieści się w 40 × 18 i ma co najmniej 1 × 1 (zadania 5 i 6).
5. Zamknięcie okna z niezapisanymi zmianami albo z otwartym podglądem: pytanie o zapis, a proces emulatora nie zostaje (zadanie 9).

## Struktura plików

| Plik | Odpowiedzialność |
| --- | --- |
| `src/adventure_studio/model.py` | Dochodzi `read_project` bez sprawdzania odwołań i `find_problems` |
| `src/adventure_studio/writer.py` | Model → czytelny JSON, zapis atomowy |
| `src/adventure_studio/picture.py` | Lokacja, prefab i klatka sprite'a → piksele z numerami kolorów; paleta PAL |
| `src/adventure_studio/picture_import.py` | PNG → znaki i prefab |
| `src/adventure_studio/editor/document.py` | Otwarty projekt: zmiany, cofanie, zapis, nazwy; bez Qt |
| `src/adventure_studio/editor/geometry.py` | Komórki, prostokąty i uchwyty; bez Qt |
| `src/adventure_studio/editor/canvas.py` | Obraz lokacji i praca myszą w pięciu warstwach |
| `src/adventure_studio/editor/forms.py` | Właściwości zaznaczonego elementu i lokacji, warunki, wybór koloru |
| `src/adventure_studio/editor/prefab_editor.py` | Składanie prefabu ze znaków |
| `src/adventure_studio/editor/sprite_view.py` | Import i podgląd animacji |
| `src/adventure_studio/editor/window.py` | Okno: drzewo projektu, paski, lista problemów |
| `templates/nowa_gra/` | Najmniejsza działająca gra, wzór dla „Nowa gra” |

---

### Task 1: Projekt z błędami i zapis plików

**Files:** Modify: `src/adventure_studio/model.py`; Create: `src/adventure_studio/writer.py`; Test: `tests/test_model.py`, `tests/test_writer.py`

**Interfaces:**
- Produces: `read_project(root: Path) -> Project` (tylko składnia i kształt plików); `find_problems(project: Project) -> list[ProjectError]`; `load_project` bez zmian dla wywołujących (rzuca pierwszy problem). `writer.to_json(model: BaseModel) -> str`; `writer.save_file(path: Path, data: bytes) -> None`.

- [ ] **Step 1: Testy.**
  - `test_all_problems_are_found`: mini z dwoma błędami w `pokoj.json` (nieznany prefab, hotspot z nieznanym przedmiotem) i jednym w `sien.json` → 3 problemy, każdy z właściwym `file` i `item`.
  - `test_a_prefab_outside_the_screen_is_a_problem` i `test_overlapping_objects_are_a_problem`: błędy, które dziś zgłasza dopiero builder, są na liście.
  - `test_load_project_raises_the_first_problem`.
  - `test_saved_example_has_the_same_content`: dla każdego pliku JSON w `examples/wieza` poza `sprites/` treść po `to_json` jest równa oryginałowi.
  - `test_tiles_are_saved_one_row_a_line`: `karczma_tlo_gora` ma w pliku 9 wierszy kafli.
  - `test_failed_save_keeps_the_old_file`: `os.replace` rzuca `OSError` → stary plik bez zmian, bez pliku tymczasowego.
- [ ] **Step 2: Uruchom.** `.venv/bin/pytest -q tests/test_model.py tests/test_writer.py`; Expected: FAIL, brak `find_problems` i `writer`.
- [ ] **Step 3: Implementacja.** `_Checker` zbiera błędy zamiast przerywać: każdy element (przedmiot, prefab, obiekt, NPC, hotspot, skrypt, węzeł) sprawdza się osobno, a pierwszy błąd elementu kończy tylko jego. Lokacje bez problemów w odwołaniach przechodzą jeszcze przez `compile_room` i `render_map`. `to_json`: wcięcie 2, obiekt lub lista w jednym wierszu, gdy mieści się w 110 znakach; wiersz kafli zawsze w jednym wierszu.
- [ ] **Step 4: Uruchom całość.** `.venv/bin/pytest -q -n auto`; Expected: PASS.
- [ ] **Step 5: Commit.** `feat: collect project problems, write project files`

### Task 2: Dokument z cofaniem

**Files:** Create: `src/adventure_studio/editor/{__init__,document}.py`; Test: `tests/test_document.py`

**Interfaces:**
- Consumes: `read_project`, `find_problems`, `to_json`, `save_file`.
- Produces:
  ```python
  class Document:
      root: Path; project: Project; label_undo: str | None; label_redo: str | None
      def __init__(self, root: Path)
      def change(self, label: str, files: dict[str, BaseModel | bytes | None], merge: str | None = None) -> None
      def undo(self) -> None
      def redo(self) -> None
      def save(self) -> None
      def changed_files(self) -> set[str]           # różne od dysku
      def disk_changed(self, files: set[str]) -> set[str]   # konflikty; pozostałe są już wczytane
      def take_disk_version(self, files: set[str]) -> None
      def problems(self) -> list[ProjectError]
      def uses(self, kind: str, name: str) -> list[str]     # "rooms/podworze.json: hotspot karczma"
      def create(self, kind: str, name: str, data) -> None
      def rename(self, kind: str, old: str, new: str) -> None
      def delete(self, kind: str, name: str) -> None        # ProjectError, gdy uses() niepuste
  ```
  `files` ma klucze ze ścieżek względnych; `None` usuwa plik. `kind` to `rooms`, `prefabs`, `charsets` lub `sprites`.

- [ ] **Step 1: Testy.**
  - `test_undo_and_redo`: dwie zmiany, dwa cofnięcia, `changed_files()` puste, ponowienie przywraca obie.
  - `test_undo_after_save_marks_the_file_changed`.
  - `test_changes_with_the_same_merge_key_are_one_undo_step`: przeciąganie i pisanie w polu.
  - `test_only_changed_files_are_saved`: `st_mtime_ns` pozostałych bez zmian.
  - `test_undoing_a_deletion_brings_the_file_back`.
  - `test_renaming_a_room_updates_every_reference`: `project.json` start, `items.json` start, `goto_room` zagnieżdżone w `if`, dialog `room`; po zapisie `load_project` przechodzi, a gra ma ten sam `data.bin`, gdy kolejność nazw się nie zmieniła.
  - `test_renaming_a_prefab_a_charset_and_a_sprite` (parametryzowany).
  - `test_a_used_prefab_cannot_be_deleted`: komunikat wymienia lokację i obiekt.
  - `test_bad_names_are_rejected`: `""`, `"Karczma"`, `"a/b"`, `"ą"`, `"con"`, istniejąca nazwa.
  - `test_disk_change_without_edits_is_loaded` i `test_disk_change_with_edits_is_a_conflict`.
  - `test_a_broken_file_on_disk_keeps_the_old_version`: błąd składni → `ProjectError`, dokument bez zmian.
  - `test_failed_save_keeps_files_marked_as_changed`.
- [ ] **Step 2: Uruchom.** `.venv/bin/pytest -q tests/test_document.py`; Expected: FAIL, brak modułu.
- [ ] **Step 3: Implementacja.** Modeli się nie zmienia w miejscu: zmiana to nowa kopia pliku, a krok cofania to pary (plik, przed, po). Wczytanie wersji z dysku jest zwykłym krokiem cofania. Nazwy zastrzeżone w Windows (`con`, `nul`, `aux`, `prn`, `com1`–`com9`, `lpt1`–`lpt9`) są odrzucane.
- [ ] **Step 4: Uruchom.** jw.; Expected: PASS.
- [ ] **Step 5: Commit.** `feat: editable project with undo`

### Task 3: Obraz lokacji

**Files:** Create: `src/adventure_studio/picture.py`; Test: `tests/test_picture.py`

**Interfaces:**
- Produces: `ROOM_WIDTH, ROOM_HEIGHT = 160, 144`; `PALETTE: tuple[int, ...]` (256 × `0xRRGGBB`, PAL); `room_picture(project, name: str, states: dict[str, int]) -> bytes` (numery kolorów, `states`: id obiektu → numer stanu, brak → ostatni); `draw_sprite(picture: bytearray, animation: Animation, frame: int, at: Cell, mirrored: bool = False) -> None`; `prefab_picture(prefab, charset: bytes, colors: list[int]) -> bytes`.

- [ ] **Step 1: Testy.**
  - `test_room_looks_like_in_the_emulator` dla 3 lokacji przykładu: obraz z `draw_sprite` bohatera i NPC równa się klatce emulatora od punktu (32, 24), poza prostokątem kursora 10 × 14 pikseli ekranu.
  - `test_inverse_character_uses_the_fifth_colour`.
  - `test_palette_matches_the_emulator`: `PALETTE == Emulator(...).palette`.
  - `test_a_room_with_problems_is_still_drawn`: brakujący prefab, prefab poza ekranem i zestaw z innej strefy nie rzucają wyjątku; rysuje się to, co się da.
- [ ] **Step 2: Uruchom.** `.venv/bin/pytest -q tests/test_picture.py`; Expected: FAIL.
- [ ] **Step 3: Implementacja.** Piksel ekranu Atari w ANTIC 4 ma tu szerokość 1; kolor z rejestru to wartość `& 254`. Sprite: lewa krawędź `x = kolumna * 4 - 2`, dolny wiersz `y = wiersz * 8 + 7`, piksel 3 to `color | color2`.
- [ ] **Step 4: Uruchom.** jw.; Expected: PASS.
- [ ] **Step 5: Commit.** `feat: draw rooms without the emulator`

### Task 4: Okno, drzewo projektu i lista problemów

**Files:** Create: `src/adventure_studio/editor/{window,canvas}.py`; Modify: `src/adventure_studio/cli.py`; Test: `tests/test_editor.py`

**Interfaces:**
- Consumes: `Document`, `room_picture`, `draw_sprite`, `PALETTE`.
- Produces: `EditorWindow(document: Document)` z `open_room(name)`, `refresh()`; `RoomCanvas` z `layer: str` (`"map" | "objects" | "hotspots" | "walk" | "actors"`), `selection: int | None`, sygnały `selected()` i `changed(str, Room, str)` (opis, nowa lokacja, klucz scalania); `aas edit KATALOG`.

- [ ] **Step 1: Testy** (Qt `offscreen`).
  - `test_the_tree_lists_the_project`.
  - `test_opening_a_room_shows_its_picture`: piksel tła w płótnie ma kolor z `PALETTE`.
  - `test_problems_are_listed_and_open_their_room`: podwójne kliknięcie otwiera lokację.
  - `test_undo_and_save_actions_follow_the_document`: gwiazdka w tytule, wyłączone „Cofnij”.
  - `test_new_duplicate_rename_delete_room`: przez menu „Lokacja”; nowa ma jedną strefę `[2, 14, 37, 17]` i pierwszy zestaw znaków.
  - `test_opening_a_broken_project_names_the_file`: kod wyjścia 1 i nazwa pliku.
- [ ] **Step 2: Uruchom.** `.venv/bin/pytest -q -n auto tests/test_editor.py`; Expected: FAIL.
- [ ] **Step 3: Implementacja** według szkicu: drzewo po lewej, obraz w środku (powiększenie całkowite, siatka 40 × 18, linia między zestawami A i B), właściwości po prawej, problemy na dole. W wierszu stanu kolumna, wiersz i zestaw pod kursorem. Lista problemów odświeża się 300 ms po ostatniej zmianie.
- [ ] **Step 4: Uruchom.** jw.; Expected: PASS.
- [ ] **Step 5: Commit.** `feat: editor window`

### Task 5: Tło i obiekty

**Files:** Create: `src/adventure_studio/editor/{geometry,forms}.py`; Modify: `editor/{canvas,window}.py`; Test: `tests/test_geometry.py`, `tests/test_editor.py`

**Interfaces:**
- Produces: `geometry.clamp_cell(cell, width=1, height=1) -> Cell`; `geometry.rect_from(a: Cell, b: Cell) -> Rect`; `geometry.resize(rect, handle: str, cell) -> Rect`; `forms.ConditionList(document)` z `value: list[Condition]` i sygnałem `edited`.

- [ ] **Step 1: Testy.**
  - `test_geometry_stays_on_the_screen`: przeciągnięcie poza każdy z 4 brzegów, prostokąt od prawej do lewej, uchwyt przeciągnięty za przeciwny brzeg.
  - `test_place_move_and_delete_a_prefab`; `test_dragging_is_one_undo_step`; `test_arrow_keys_move_the_selection`; `test_change_the_order`.
  - `test_only_prefabs_of_the_zone_charset_are_offered`: kliknięcie w wierszu 3 i 12 daje inne listy.
  - `test_object_with_two_states_and_a_condition`: odtwarza `drzwi_wiezy` z przykładu; zmiana pokazywanego stanu nie zmienia pliku.
  - `test_conditions_form`: wszystkie 6 rodzajów warunku zapisuje się i wczytuje.
  - `test_disk_conflict_asks`: „Zachowaj moje” i „Wczytaj z dysku” działają; bez zmian w edytorze pytania nie ma.
  - `test_failed_save_is_shown`.
- [ ] **Step 2: Uruchom.** `.venv/bin/pytest -q -n auto tests/test_geometry.py tests/test_editor.py`; Expected: FAIL.
- [ ] **Step 3: Implementacja.** Warunek wybiera się z listy: flaga, bez flagi, zmienna równa, zmienna większa, przedmiot w ekwipunku, przedmiot w lokacji; nazwy tylko z projektu. Zmiany na dysku wykrywa `preview.watcher.Watcher`.
- [ ] **Step 4: Uruchom.** jw.; Expected: PASS.
- [ ] **Step 5: Commit.** `feat: edit backgrounds and objects`

### Task 6: Hotspoty, strefy, postacie i kolory

**Files:** Modify: `editor/{canvas,forms,window}.py`; Test: `tests/test_editor.py`

- [ ] **Step 1: Testy.**
  - `test_draw_and_resize_a_hotspot`; `test_move_the_stand_point`: punkt dojścia przeciąga się osobno.
  - `test_editing_a_hotspot_keeps_its_rules`: `studnia` po zmianie nazwy i obszaru ma te same 5 reguł.
  - `test_draw_a_walk_area_up_to_the_limit`: dziewiąta strefa jest odmówiona z komunikatem; ostatniej strefy nie da się usunąć.
  - `test_npc_and_hero_start`: NPC z pliku i animacji, przeciągnięcie; start bohatera zapisuje się w `project.json`.
  - `test_third_npc_is_refused`; `test_a_wide_colour_npc_must_be_alone`: komunikat na liście problemów.
  - `test_room_colours_and_charsets`: zmiana koloru zmienia obraz; kolor kursora jest podpisany.
- [ ] **Step 2: Uruchom.** `.venv/bin/pytest -q -n auto tests/test_editor.py`; Expected: FAIL.
- [ ] **Step 3: Implementacja.** Kolor wybiera się z siatki 16 barw × 8 jasności. Hotspot dostaje domyślny punkt dojścia: najbliższa komórka strefy ruchu pod jego środkiem.
- [ ] **Step 4: Uruchom.** jw.; Expected: PASS.
- [ ] **Step 5: Commit.** `feat: edit hotspots, walk areas, actors and colours`

### Task 7: Prefaby, zestawy znaków i sprite'y

**Files:** Create: `editor/{prefab_editor,sprite_view}.py`; Modify: `editor/window.py`; Test: `tests/test_prefab_editor.py`

- [ ] **Step 1: Testy.**
  - `test_paint_tiles`: wybór znaku z tabeli 16 × 8, malowanie przeciąganiem to jeden krok cofania; pobranie znaku prawym przyciskiem.
  - `test_fifth_colour_sets_the_high_bit`: przełącznik zapisuje kafel + 128.
  - `test_resize_keeps_tiles`: powiększenie dodaje kafle 0, zmniejszenie ucina.
  - `test_prefab_from_a_selection`: zaznaczony fragment tła lokacji staje się nowym prefabem.
  - `test_import_charset`: plik 1024 B wchodzi; plik 1023 B jest odmówiony z podanym rozmiarem.
  - `test_import_sprites_unchanged`: `*.sprite.json` skopiowany co do bajtu; błędny plik jest odmówiony, a projekt bez zmian.
  - `test_choose_the_hero_animation`.
- [ ] **Step 2: Uruchom.** `.venv/bin/pytest -q -n auto tests/test_prefab_editor.py`; Expected: FAIL.
- [ ] **Step 3: Implementacja.** Prefab nie ma własnych kolorów, więc podgląd używa kolorów wybranej lokacji. Animacja odtwarza się w tempie `frame_duration` przy 50 klatkach na sekundę.
- [ ] **Step 4: Uruchom.** jw.; Expected: PASS.
- [ ] **Step 5: Commit.** `feat: prefab editor, charset and sprite import`

### Task 8 (opcja): Tło z obrazka PNG

**Files:** Create: `src/adventure_studio/picture_import.py`; Modify: `editor/window.py`; Test: `tests/test_picture_import.py`

**Interfaces:**
- Produces: `import_picture(path: Path, colors: list[int], charset: bytes | None, charset_name: str) -> tuple[bytes, Prefab]`; `charset` podany → nowe znaki trafiają na wolne miejsca po ostatnim niezerowym znaku; `suggest_colors(path: Path) -> list[int]` (5 najczęstszych, najbliższe z `PALETTE`).

- [ ] **Step 1: Testy.**
  - `test_round_trip`: `prefab_picture` tła karczmy zapisany do PNG i zaimportowany daje te same piksele, w obu szerokościach (160 i 320).
  - `test_repeated_characters_are_stored_once`; `test_adding_to_a_charset_keeps_its_characters`.
  - `test_too_many_characters`: komunikat podaje liczbę znaków i limit 128.
  - `test_colours_3_and_4_in_one_character`: komunikat podaje kolumnę i wiersz.
  - `test_size_must_fit_characters`: 161 × 72 jest odmówione; największy obraz to 160 × 144 dzielony na dwie strefy i dwa zestawy.
- [ ] **Step 2: Uruchom.** `.venv/bin/pytest -q tests/test_picture_import.py`; Expected: FAIL.
- [ ] **Step 3: Implementacja.** Piksel dostaje najbliższy z 5 kolorów lokacji (odległość RGB), bez rastrowania. Okno pokazuje wynik i liczbę znaków przed zatwierdzeniem; całość to jeden krok cofania. Import nie ma wpływu na projekt, gdy się nie powiedzie.
- [ ] **Step 4: Uruchom.** jw.; Expected: PASS.
- [ ] **Step 5: Commit.** `feat: import backgrounds from PNG`

### Task 9: Podgląd z edytora, nowa gra i paczka

**Files:** Create: `templates/nowa_gra/`, `tests/test_rebuild.py`; Modify: `editor/window.py`, `cli.py`, `tools/package_windows.sh`, `README.md`; Test: `tests/test_editor.py`

- [ ] **Step 1: Testy.**
  - `test_run_saves_and_opens_the_preview_in_this_room`; `test_saving_reloads_the_running_game`.
  - `test_closing_with_changes_asks`: „Zapisz”, „Odrzuć”, „Anuluj”; po zamknięciu nie ma procesu emulatora.
  - `test_new_game_builds`: szablon skopiowany do katalogu „Moja gra ąę” przechodzi `load_project` i `build`; niepusty katalog jest odmówiony.
  - `test_rebuild_the_example_rooms` (warunek ukończenia etapu): kopia przykładu, w której każda lokacja jest pusta, jest odtwarzana wyłącznie zdarzeniami myszy, klawiatury i formularzy; wynik równa się oryginałowi bez `rules`, `on_enter` i `on_exit`.
- [ ] **Step 2: Uruchom.** `.venv/bin/pytest -q -n auto tests/test_editor.py tests/test_rebuild.py`; Expected: FAIL.
- [ ] **Step 3: Implementacja.** `aas edit` bez katalogu pokazuje „Nowa gra”, „Otwórz” i ostatnie projekty (`QSettings`). F5 zapisuje i uruchamia podgląd od bieżącej lokacji. Paczka dostaje `Edytor.bat`.
- [ ] **Step 4: Uruchom całość.** `.venv/bin/pytest -q -n auto`; Expected: PASS.
- [ ] **Step 5: Paczka.** `tools/package_windows.sh`; Expected: `Edytor.bat` w Wine otwiera okno, zapisuje zmianę i uruchamia podgląd z katalogu ze spacją i polskimi znakami.
- [ ] **Step 6: Commit.** `feat: run from the editor, new game, Windows package`
