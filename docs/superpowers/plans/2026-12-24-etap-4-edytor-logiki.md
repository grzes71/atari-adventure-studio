# Etap 4: edytor logiki — plan wdrożenia

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Całą grę „Wieża” da się zrobić w edytorze, bez ręcznej edycji JSON, a program sam sprawdza, czy grę da się ukończyć.

**Architecture:** Analizator to osobny moduł bez Qt: wykonuje reguły gry na stanie (lokacja, flagi, zmienne, miejsca przedmiotów) i przeszukuje wszystkie możliwe ruchy gracza. Edytor uruchamia go w osobnym procesie. Reguły, dialogi, przedmioty i teksty edytują formularze na tym samym `Document` co w etapie 3, więc cofanie, zapis i zmiany z dysku działają bez zmian. Format plików i silnik się nie zmieniają.

**Tech Stack:** Python 3.11+, Pydantic 2, PySide6-Essentials 6.12, pytest 9. Nowych bibliotek nie ma.

**Spec:** `docs/superpowers/specs/2026-12-24-atari-adventure-studio-design.md`

## Wynik próby z 24 grudnia 2026

- Analizator napisany na próbę znalazł przejście „Wieży” w 7 krokach. Gra ma 13 różnych stanów, a sprawdzenie trwało 1 ms. Prawdziwy silnik w emulatorze po tych samych 7 krokach doszedł do końca gry.
- 345 losowych ruchów wykonanych równolegle w analizatorze i w emulatorze dało za każdym razem ten sam stan przedmiotów, lokacji i flag, od których zależą reguły.
- Gdy w kopii gry lina przepada przy studni przed rozmową z karczmarzem, analizator wskazuje ten ślepy zaułek po 3 ruchach.
- Sztuczne gry na 20–21 lokacji, 30–48 kroków zagadek i bez dialogów, sprawdzają się w całości w 0,1–3,4 s (3–123 tys. stanów, około 35 tys. na sekundę).
- Gdy 8 zagadek po 3 kroki można robić w dowolnej kolejności, stanów jest za dużo: po 20 s było ich 650 tys. i 500 MB pamięci, bez wyniku. Przeszukiwanie w głąb znajduje w tej samej grze przejście w 0,01 s. Dlatego analizator najpierw szuka jakiegokolwiek przejścia w głąb, a dopiero potem przegląda wszystko.

## Zakres

Wchodzi:

- reguły hotspotów oraz skrypty wejścia i wyjścia, z akcjami „jeśli” o dowolnym zagnieżdżeniu;
- dialogi: graf rozmowy i formularz węzła;
- przedmioty, flagi, zmienne, teksty wspólne, domyślne odpowiedzi, czasowniki, tytuł gry;
- zmiana nazwy i usuwanie flag, zmiennych, przedmiotów, tekstów i dialogów razem z odwołaniami;
- analizator, ostrzeżenia ze specyfikacji i polecenie `aas check`.

Nie wchodzi: ekwipunek większy niż 12 przedmiotów, więcej niż jeden rodzaj zakończenia (raport wymienia wszystkie teksty `end_game`, do których da się dojść), ręczne układanie węzłów grafu, dźwięki i lokacje pod ROM-em (etap 5).

## Global Constraints

- Format plików projektu bez zmian; `version` zostaje 1. Pliki z etapów 1–3 wczytują się i zapisują bez różnic w treści.
- Limity: 256 flag, 64 zmienne, 12 przedmiotów, 8 czasowników, 4 odpowiedzi w węźle, wartości 0–255, `add_var` od −128 do 127.
- Ostatni czasownik to zawsze „patrz”: nie wymaga podejścia i nie pasuje do reguły „każdy czasownik”.
- Analizator nie importuje Qt, emulatora ani `picture`. Pomija ruch bohatera i zakłada, że do każdego hotspotu da się dojść; rozłączne strefy ruchu zgłasza osobne ostrzeżenie.
- Sprawdzanie w tle ma limit 10 s i 300 000 stanów; po przekroczeniu wynik ma dopisek „wynik niepełny”. Ostrzeżenia nie blokują budowania ani F5.
- Komunikaty, etykiety i opisy cofania po polsku. Nazwy w plikach: `[a-z0-9_]{1,40}`.
- Edytor nie blokuje się w czasie sprawdzania; po zamknięciu okna nie zostaje żaden proces.
- Repozytorium jest publiczne: bez danych osobowych.

## Review Focus

1. Gracz trzyma przedmiot, a hotspot ma tylko regułę bez przedmiotu: silnik daje domyślną odpowiedź, więc analizator nie może uznać tej reguły za możliwą (zadanie 1).
2. Rozmowa bez wyjścia: każda odpowiedź prowadzi z powrotem. Analizator kończy pracę i zgłasza stan bez wyjścia (zadanie 1).
3. Dwie lokacje, których skrypty wejścia odsyłają do siebie nawzajem: analizator nie wpada w pętlę (zadanie 1).
4. Zmiana nazwy flagi, gdy tekst `say` lub nazwa przedmiotu brzmi tak samo jak ona: zmienia się tylko flaga (zadanie 3).
5. Usunięcie zaznaczonej reguły, akcji albo węzła przez „Cofnij” lub inny program: formularz się zamyka, a następne kliknięcie nie zmienia innego elementu (zadania 5 i 6).

## Struktura plików

| Plik | Odpowiedzialność |
| --- | --- |
| `src/adventure_studio/rules.py` | Stan gry i wykonywanie reguł, skryptów i dialogów w Pythonie |
| `src/adventure_studio/analysis.py` | Przeszukiwanie ruchów, przejście gry, ślepe zaułki, ostrzeżenia |
| `src/adventure_studio/editor/analyst.py` | Uruchamia analizę w osobnym procesie i przerywa ją |
| `src/adventure_studio/editor/actions.py` | Lista akcji (drzewo) i formularz jednej akcji |
| `src/adventure_studio/editor/rules_view.py` | Widok „Reguły” lokacji |
| `src/adventure_studio/editor/dialog_view.py` | Graf rozmowy i formularz węzła |
| `src/adventure_studio/editor/game_view.py` | Ustawienia, przedmioty, flagi i zmienne, teksty, sprawdzenie gry |
| `editor/{document,widgets,forms,window}.py`, `cli.py` | Rozszerzone |

## Wygląd okna

Szkice: `docs/images/szkic-reguly.png` i `docs/images/szkic-dialog.png`.

- Lokacja ma nad obrazem zakładki „Ekran” i „Reguły”. W „Regułach” po lewej są hotspoty oraz „Po wejściu do lokacji” i „Przy wyjściu z lokacji”, w środku tabela reguł, po prawej formularz zaznaczonej reguły.
- Drzewo projektu dostaje gałęzie „Gra” i „Dialogi”.
- Węzły grafu układa program: w kolumnach według liczby odpowiedzi od początku rozmowy. ◆ oznacza odpowiedź z warunkiem, ⚙ odpowiedź z akcjami.

---

### Task 1: Reguły gry w Pythonie

**Files:** Create: `src/adventure_studio/rules.py`; Test: `tests/test_game_rules.py`

**Interfaces:**
- Produces: `State(NamedTuple)`: `room: str, flags: frozenset[str], vars: tuple[int, ...], items: tuple[str | None, ...]` (`INVENTORY = "*"` oznacza ekwipunek, `None` nigdzie; kolejność jak w `Project`).
- Produces: `Move(NamedTuple)`: `room: str, hotspot: str, verb: str, item: str | None, options: tuple[int, ...]` (numery wśród widocznych odpowiedzi, po kolei).
- Produces: `Step(NamedTuple)`: `move: Move, rule: int, state: State | None, ending: str | None`; oba `None` znaczą, że gra utknęła w pętli.
- Produces: `class Game(project)` z `start() -> list[Step]` (wynik skryptu wejścia do lokacji startowej; `move=None`), `moves(state) -> Iterator[Step]`, `holds(conditions, state) -> bool`.

- [ ] **Step 1: Testy** (projekt z `tests/fixtures`, zmieniany przez `edit_json`).
  - `test_conditions`: 6 rodzajów, każdy spełniony i niespełniony; `var_gt` przy równości jest fałszem.
  - `test_actions_change_the_state`: parametry te same co w `test_rules.py`, z `add_var` 250 + 10 = 255 i 3 − 5 = 0.
  - `test_first_matching_rule_wins`; `test_look_is_not_any_verb`.
  - `test_a_held_item_needs_a_rule_with_it`: reguła „Użyj” bez przedmiotu nie działa z trzymaną liną, reguła „każdy czasownik” działa.
  - `test_hotspot_with_false_condition_is_skipped`; `test_covered_hotspot_cannot_be_clicked`: hotspot w całości zasłonięty wcześniejszym, aktywnym.
  - `test_goto_room_ends_the_script`: akcje po `goto_room` nie działają; kolejność `on_exit` starej, `on_enter` nowej lokacji.
  - `test_dialog_paths`: „Wieża”, karczmarz daje stany z flagą `wie_o_studni` i bez niej; numery liczą tylko widoczne odpowiedzi.
  - `test_dialog_without_exit_ends_the_search`; `test_rooms_that_send_back_and_forth`: oba przeszukania kończą się poniżej 1 s i dają krok bez stanu i zakończenia.
- [ ] **Step 2: Uruchom.** `.venv/bin/pytest -q tests/test_game_rules.py`; Expected: FAIL.
- [ ] **Step 3: Implementacja.** Skrypt daje zbiór możliwych wyników, bo w dialogu wybiera gracz; dialog to przeszukiwanie par (węzeł, stan) z pamięcią odwiedzonych. Wzorem są `engine/script.asm` i `engine/dialog.asm`.
- [ ] **Step 4: Uruchom.** jw.; Expected: PASS.
- [ ] **Step 5: Test zgodności z silnikiem.** `test_random_moves_match_the_engine` w `tests/test_game_rules.py`: 5 ziaren po 25 losowych ruchów w „Wieży”, po każdym porównanie lokacji, flag, zmiennych i przedmiotów z `Player`; osobny projekt z fixtures ćwiczy zmienne, zagnieżdżone „jeśli” i dialog uruchamiany z dialogu. Expected: PASS.
- [ ] **Step 6: Commit.** `feat: game rules in Python, checked against the engine`

### Task 2: Analizator i ostrzeżenia

**Files:** Create: `src/adventure_studio/analysis.py`; Modify: `cli.py`; Test: `tests/test_analysis.py`

**Interfaces:**
- Consumes: `Game`, `State`, `Move`, `Step`.
- Produces: `analyse(project, seconds=10.0, max_states=300_000) -> Analysis`; `Analysis`: `endings: dict[str, list[Move]]` (tekst zakończenia → najkrótsze znane przejście), `dead_ends: list[list[Move]]` (najwyżej 5, najkrótsze, po jednym na lokację), `complete: bool`, `states: int`, `rooms: set[str]`, `rules_run: set[tuple[str, str, int]]`.
- Produces: `warnings(project, analysis: Analysis | None) -> list[ProjectError]`; `describe_move(move, project) -> str`, np. „Podwórze: Użyj Lina na Studnia”.

- [ ] **Step 1: Testy.**
  - `test_the_example_can_be_finished`: 1 zakończenie, 7 ruchów, `complete`, brak ślepych zaułków.
  - `test_the_walkthrough_works_in_the_engine`: `Player` po ruchach z raportu dochodzi do `ENDED`.
  - `test_lost_rope_is_a_dead_end`: zmiana z próby; 3 ruchy, ostatni to studnia.
  - `test_unfinished_game`: bez `end_game` jest jedno ostrzeżenie „gry nie da się ukończyć”, a nie lista ślepych zaułków.
  - `test_state_limit`: `max_states=5` daje `complete=False`; ostrzeżeń opartych na całości przeszukania („lokacja nieosiągalna”, „reguła nigdy nie działa”) wtedy nie ma.
  - `test_many_parallel_puzzles`: 8 zagadek po 3 kroki, limit 2 s: zakończenie znalezione, `complete=False`.
  - `test_flags_nobody_reads_do_not_multiply_states`: 20 flag ustawianych, a nieczytanych, daje tyle stanów, co bez nich.
  - `test_warnings`: po jednym przypadku na kolor kursora w tle (kafel ≥ 128 w mapie), przedmiot bez zastosowania, lokację nieosiągalną, regułę, która nigdy nie działa, hotspot bez reguł z punktem dojścia poza strefą rozłączne strefy ruchu i ruch, po którym gra utknie w pętli. „Wieża” nie daje żadnego.
  - `test_check_command`: `aas check` wypisuje przejście i ostrzeżenia; kod 0 dla ukończalnej gry, 1 dla błędów projektu i gry nie do ukończenia.
- [ ] **Step 2: Uruchom.** `.venv/bin/pytest -q tests/test_analysis.py`; Expected: FAIL.
- [ ] **Step 3: Implementacja.** Najpierw w głąb do pierwszego zakończenia (najwyżej 20% czasu), potem wszerz. Flagi, zmienne i przedmioty, których nie czyta żaden warunek ani reguła, nie różnicują stanów. Ślepy zaułek to stan w całości przejrzany, z którego nie prowadzi droga ani do zakończenia, ani do stanu jeszcze nieprzejrzanego; jest więc pewny także przy wyniku niepełnym.
- [ ] **Step 4: Uruchom.** jw.; Expected: PASS.
- [ ] **Step 5: Commit.** `feat: check whether a game can be finished`

### Task 3: Nazwy w regułach

**Files:** Modify: `editor/document.py`; Test: `tests/test_document.py`

**Interfaces:**
- Produces: `Document.names/uses/create/rename/delete` przyjmują też `"dialogs"` (plik) oraz `"flags"`, `"vars"`, `"items"`, `"texts"` (wpisy); `Document.rename_verb(old, new)`; `Document.rename_node(dialog, old, new)`. `create(kind, name, content)`: `content` to `None` dla flagi, `int` dla zmiennej, `Item`, `str` dla tekstu.

- [ ] **Step 1: Testy.**
  - `test_renaming_a_flag_updates_conditions_and_actions`: `flag`, `not_flag`, `set_flag`, `clear_flag`, także w stanie obiektu, w odpowiedzi dialogu i w zagnieżdżonym „jeśli”.
  - `test_renaming_a_variable`; `test_renaming_an_item`: `item` reguły, `has_item`, `item_here`, `take`, `drop`, `remove_item`.
  - `test_renaming_a_shared_text`: `@nazwa` w `say`, `end_game`, `look` i tekstach dialogu.
  - `test_renaming_a_dialog_and_a_node`: `dialog`; `start` i `next`.
  - `test_renaming_a_verb`: `project.json`, domyślna odpowiedź i reguły, w jednym kroku cofania.
  - `test_a_text_that_looks_like_a_flag_stays`.
  - `test_a_used_flag_cannot_be_deleted`: komunikat wymienia lokację i element.
  - `test_the_order_of_flags_is_kept`; `test_limits_are_checked`: trzynasty przedmiot i 65. zmienna są odmówione.
- [ ] **Step 2: Uruchom.** `.venv/bin/pytest -q tests/test_document.py`; Expected: FAIL.
- [ ] **Step 3: Implementacja.** Pola z nazwami dopisuje się do `NAME_FIELDS`; pary `[nazwa, liczba]` obsługuje osobna gałąź.
- [ ] **Step 4: Uruchom.** jw.; Expected: PASS.
- [ ] **Step 5: Commit.** `feat: rename and delete flags, items, texts and dialogs`

### Task 4: Dane gry

**Files:** Create: `editor/game_view.py`; Modify: `editor/{window,widgets}.py`; Test: `tests/test_game_view.py`

**Interfaces:**
- Produces: `GameView` z widokami `"settings" | "items" | "names" | "texts" | "check"`, sygnałem `edited(str, object, str)`; `TextField(lines: int)` z `value: str`, sygnałem `edited` i licznikiem wierszy, używany w zadaniach 5 i 6.

- [ ] **Step 1: Testy.**
  - `test_the_tree_has_the_game_branch`.
  - `test_settings`: tytuł, animacja chodu bohatera, 8 czasowników; ostatni jest podpisany „patrz”.
  - `test_items`: dodanie, nazwa, opis, miejsce startowe (lokacja albo „nigdzie”), usunięcie.
  - `test_flags_and_variables`: dodanie, zmiana nazwy, wartość początkowa, liczba użyć; użytej nie da się usunąć.
  - `test_texts`: domyślne odpowiedzi i teksty wspólne.
  - `test_text_field_counts_lines_and_shows_unknown_characters`: znak spoza czcionki daje czerwoną ramkę z podanym znakiem; tekst dialogu ma 2 wiersze na stronę.
  - `test_typing_is_one_undo_step`.
- [ ] **Step 2: Uruchom.** `.venv/bin/pytest -q -n auto tests/test_game_view.py`; Expected: FAIL.
- [ ] **Step 3: Implementacja.** Licznik używa `assets.encode_text`, więc zgadza się z grą.
- [ ] **Step 4: Uruchom.** jw.; Expected: PASS.
- [ ] **Step 5: Commit.** `feat: edit items, flags, variables and texts`

### Task 5: Reguły i skrypty

**Files:** Create: `editor/{actions,rules_view}.py`; Modify: `editor/{forms,window}.py`; Test: `tests/test_rules_view.py`

**Interfaces:**
- Consumes: `ConditionList`, `Choice`, `TextField`.
- Produces: `ActionList` z `value: list[Action]`, `show_value(actions, project, room)`, sygnałem `edited`; `ACTIONS: dict[str, str]` (rodzaj → etykieta); `describe_action(action) -> str`; `RulesView` z `load(project, room)`, `select(place: str, rule: int | None)`, gdzie `place` to id hotspotu, `"on_enter"` albo `"on_exit"`.

- [ ] **Step 1: Testy.**
  - `test_rules_of_a_hotspot_are_listed`: „Studnia” ma 5 wierszy, trzeci jak w szkicu.
  - `test_add_duplicate_move_and_delete_a_rule`; `test_the_verb_any_and_the_item`.
  - `test_every_kind_of_action`: 15 rodzajów, dodanie z listy, zmiana każdego pola, zapis i ponowne wczytanie bez różnic.
  - `test_nested_if`: „jeśli” w „jeśli”, akcja przeniesiona strzałkami między „wtedy” i „w przeciwnym razie”.
  - `test_new_names_from_the_list`: „Nowa flaga…” na liście flag dodaje ją i od razu wybiera, jako jeden krok cofania; tak samo zmienna i przedmiot.
  - `test_pick_a_cell_on_the_room_picture`: cel `walk` i `goto_room` wskazuje się myszą; kliknięcie poza strefą ruchu jest odmówione.
  - `test_exit_script_cannot_change_the_room`: akcji „Zmień lokację” nie ma na liście.
  - `test_undo_that_removes_the_selected_rule_closes_the_form`; `test_two_hotspots_keep_their_own_rules`: szybkie przełączanie nie przenosi zmian.
  - `test_the_hotspot_form_opens_its_rules`; `test_a_problem_opens_the_rule`.
- [ ] **Step 2: Uruchom.** `.venv/bin/pytest -q -n auto tests/test_rules_view.py`; Expected: FAIL.
- [ ] **Step 3: Implementacja** według szkicu `szkic-reguly.png`. Lista akcji to drzewo; „jeśli” ma gałęzie „wtedy” i „w przeciwnym razie”, a puste „w przeciwnym razie” nie trafia do pliku.
- [ ] **Step 4: Uruchom.** jw.; Expected: PASS.
- [ ] **Step 5: Commit.** `feat: rule and script editor`

### Task 6: Dialogi

**Files:** Create: `editor/dialog_view.py`; Modify: `editor/window.py`; Test: `tests/test_dialog_view.py`

**Interfaces:**
- Consumes: `ActionList`, `ConditionList`, `TextField`, `Document.rename_node`.
- Produces: `layout(dialog: Dialog) -> dict[str, tuple[int, int]]` (kolumna i wiersz węzła); `DialogView` z `load(project, name)`, `select(node: str)`.

- [ ] **Step 1: Testy.**
  - `test_layout`: karczmarz ma `powitanie` w kolumnie 0, `klucz` i `latarnia` w 1; węzeł, do którego nic nie prowadzi, stoi w ostatniej kolumnie; żadne dwa nie leżą w tym samym miejscu.
  - `test_clicking_a_node_opens_its_form`.
  - `test_new_dialog`: z drzewa, z lokacją i jednym węzłem `start`.
  - `test_add_connect_and_delete_a_node`: przeciągnięcie od odpowiedzi do węzła ustawia `next`, na puste miejsce tworzy nowy węzeł; usunięcie węzła zmienia odpowiedzi, które do niego prowadziły, na „koniec rozmowy”; początku nie da się usunąć.
  - `test_options`: dodanie do limitu 4, kolejność, warunek, akcje, „Potem”.
  - `test_rename_a_node`; `test_undo_that_removes_the_selected_node_closes_the_form`.
- [ ] **Step 2: Uruchom.** `.venv/bin/pytest -q -n auto tests/test_dialog_view.py`; Expected: FAIL.
- [ ] **Step 3: Implementacja** według szkicu `szkic-dialog.png`, na `QGraphicsView`. Układ liczy program i nie zapisuje go w pliku.
- [ ] **Step 4: Uruchom.** jw.; Expected: PASS.
- [ ] **Step 5: Commit.** `feat: dialog editor with a graph`

### Task 7: Sprawdzanie gry w edytorze

**Files:** Create: `editor/analyst.py`; Modify: `editor/{game_view,window}.py`; Test: `tests/test_analyst.py`

**Interfaces:**
- Consumes: `analyse`, `warnings`, `describe_move`.
- Produces: `Analyst(QObject)` z `start(project, seconds: float)`, `stop()`, sygnałem `finished(Analysis)`.

- [ ] **Step 1: Testy.**
  - `test_result_arrives_without_blocking_the_window`; `test_a_change_restarts_the_check`: wynik starszej wersji gry nie jest pokazywany.
  - `test_closing_the_window_ends_the_process`.
  - `test_warnings_follow_errors_on_the_list`: ostrzeżenia mają żółty znak i dopisek „Ostrzeżenie”; przy błędach projektu analizy nie ma.
  - `test_check_page`: „Grę da się ukończyć (7 kroków)”, lista kroków, ślepe zaułki; podwójne kliknięcie kroku otwiera hotspot i jego reguły.
  - `test_incomplete_result_offers_a_longer_check`: przycisk „Sprawdzaj dłużej” daje 60 s i 1 500 000 stanów.
- [ ] **Step 2: Uruchom.** `.venv/bin/pytest -q -n auto tests/test_analyst.py`; Expected: FAIL.
- [ ] **Step 3: Implementacja.** Proces `multiprocessing` w trybie `spawn`, jak w `emulator.py`; start 1,5 s po ostatniej zmianie.
- [ ] **Step 4: Uruchom.** jw.; Expected: PASS.
- [ ] **Step 5: Commit.** `feat: background game check in the editor`

### Task 8: Cała gra w edytorze i paczka

**Files:** Modify: `tests/test_rebuild.py`, `README.md`, `tools/package_windows.sh`

- [ ] **Step 1: Test** `test_make_the_whole_example_game` (warunek ukończenia etapu): zaczyna od „Nowej gry” i plików `.fnt` oraz `.sprite.json` przykładu; prefaby, lokacje, przedmioty, flagi, teksty, dialog i reguły powstają wyłącznie przez zdarzenia myszy, klawiatury i formularzy. Wynik równa się `examples/wieza` co do treści plików, a zbudowaną grę przechodzi `Player`. `test_rebuild_the_example_rooms` porównuje teraz także reguły.
- [ ] **Step 2: Uruchom.** `.venv/bin/pytest -q -n auto tests/test_rebuild.py`; Expected: PASS. Każda czynność, której nie da się wykonać w oknie, to brak do uzupełnienia w kodzie edytora, nie w teście.
- [ ] **Step 3: README.** Rozdział „Edytor” opisuje reguły, dialogi i sprawdzanie gry, z nowym zrzutem ekranu; znika zdanie o regułach w plikach JSON.
- [ ] **Step 4: Uruchom całość.** `.venv/bin/pytest -q -n auto`; Expected: PASS.
- [ ] **Step 5: Paczka.** `tools/package_windows.sh`; Expected: w Wine `Edytor.bat` otwiera okno, dodaje regułę, zapisuje ją i pokazuje wynik sprawdzenia gry, z katalogu ze spacją i polskimi znakami.
- [ ] **Step 6: Commit.** `feat: whole game made in the editor, Windows package`
