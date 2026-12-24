# Etap 1: grywalny wycinek — plan wdrożenia

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Z gry zapisanej ręcznie w JSON powstaje `.xex` na Atari 800XL z 3 lokacjami, 2 przedmiotami, 1 dialogiem i zagadką, a test przechodzi ją w emulatorze od startu do końca.

**Architecture:** Python wczytuje i sprawdza projekt, kompiluje go do binarnych bloków, a MADS dołącza je do stałego silnika 6502. Testy uruchamiają gotowy `.xex` w libatari800, sterują joystickiem i czytają stan gry z pamięci.

**Tech Stack:** Python 3.11+, Pydantic 2, `zx0` 2.2.0, pytest 9, MADS 2.1.9, libatari800 z atari800 5.2.0.

**Spec:** `docs/superpowers/specs/2026-12-24-atari-adventure-studio-design.md`

## Global Constraints

- Cel: Atari z 64 KB, PAL i NTSC; `target` ma jedyną wartość `xl64`.
- Mapa pamięci dokładnie jak w specyfikacji: silnik `$2000–$3FFF`, dane `$4000–$9FFF`, bufory `$A000–$BFFF`. Lokacje pod ROM-em nie wchodzą do etapu 1.
- Silnik 6502 bez nielegalnych rozkazów; strona zerowa tylko `$80–$FF`.
- ZX0 zawsze w formacie v1 (`classic=True`). Tryb domyślny pakietu z PyPI dał w próbie dane nieczytelne dla dekodera v2.
- Limity: 256 flag, 64 zmienne, 64 przedmioty w formacie, 8 stref ruchu, 4 odpowiedzi, blok logiki lokacji do 2048 B.
- Tylko w etapie 1: najwyżej 12 przedmiotów w projekcie, bo ekwipunek ma 3 × 4 pola bez przewijania.
- Skrypty z `tools/` w etapie 1 działają w systemie Linux (także WSL). Windows sprawdza etap 2.
- Pliki projektu odwołują się nazwami; numery nadaje builder.
- Każdy błąd projektu to `ProjectError` z nazwą pliku i elementu, po polsku.
- Kody poleceń i adresy stanu są zapisane raz, w `src/adventure_studio/abi.py`; plik `.inc` dla MADS jest z niego generowany.

## Review Focus

1. Kliknięcie hotspotu, gdy bohater stoi już w punkcie dojścia: reguła uruchamia się od razu (zadanie 8).
2. Kliknięcie innego celu w trakcie marszu: bohater zmienia cel, a stara reguła się nie uruchamia (zadanie 8).
3. Powrót do lokacji po zmianie obiektu: obiekt zachowuje stan (zadanie 8).
4. Węzeł dialogu, w którym warunki ukryły wszystkie odpowiedzi: przycisk kończy rozmowę, gra się nie zawiesza (zadanie 9).
5. Dodawanie do zmiennej poza zakres 0–255: wartość zatrzymuje się na granicy (zadanie 8).

## Struktura plików

| Plik | Odpowiedzialność |
| --- | --- |
| `tools/build_mads.sh`, `tools/build_libatari800.sh` | Budują narzędzia do `.tools/` (poza Gitem) |
| `src/adventure_studio/abi.py` | Adresy stanu, kody poleceń, generowanie `abi.inc` |
| `src/adventure_studio/model.py` | Modele Pydantic i `load_project` |
| `src/adventure_studio/assets.py` | ZX0, sprite'y, prefaby, czcionka i teksty |
| `src/adventure_studio/logic.py` | Warunki, skrypty, strefy ruchu i blok logiki lokacji |
| `src/adventure_studio/builder.py` | Składanie danych, wywołanie MADS, raport pamięci |
| `src/adventure_studio/emulator.py` | Obsługa libatari800 przez ctypes |
| `src/adventure_studio/player.py` | Sterowanie grą w testach |
| `src/adventure_studio/cli.py` | Polecenie `aas build` |
| `engine/main.asm` | Mapa pamięci, start i pętla główna |
| `engine/{zx0,screen,input,hero,script,dialog,text}.asm` | Po jednym podsystemie |
| `examples/wieza/` | Gra testowa |

## Formaty wspólne

### Stan gry

| Adres | Nazwa | Zawartość |
| --- | --- | --- |
| `$A000` | `FLAGS` | 32 B, flaga n = bit `n & 7` bajtu `n >> 3` |
| `$A020` | `VARS` | 64 B |
| `$A060` | `ITEMS` | 64 B: numer lokacji, `$FE` nigdzie, `$FF` ekwipunek |
| `$A0A0` | `ROOM` | Numer lokacji |
| `$A0A1`, `$A0A2` | `HERO_X`, `HERO_Y` | Piksele 0–159 i 0–143, środek stóp |
| `$A0A3` | `FACING` | 0 lewo, 1 prawo |
| `$A0B0` | `MODE` | 0 ładowanie, 1 czekanie, 2 marsz, 3 tekst, 4 dialog, 5 koniec |
| `$A0B1`, `$A0B2` | `CUR_X`, `CUR_Y` | Kursor: piksele 0–159 i 0–191 |
| `$A0B3` | `HOVER` | Numer hotspotu lub `$FF` |
| `$A0B4` | `VERB` | Wybrany czasownik 0–7 |
| `$A0B5` | `HELD` | Wybrany przedmiot lub `$FF` |
| `$A0B6` | `TEXT_ID` | Ostatnio pokazany tekst |

Bajty od `$A000` do `$A0A3` to przyszły zapis gry.

### Warunki

Lista warunków połączonych przez „i”, zakończona `$00`: `$01` FLAG n, `$02` NOT_FLAG n, `$03` VAR_EQ n v, `$04` VAR_GT n v, `$05` HAS_ITEM n, `$06` ITEM_HERE n (przedmiot leży w bieżącej lokacji). Pusta lista jest prawdziwa.

### Polecenia

| Kod | Nazwa | Argumenty |
| --- | --- | --- |
| `$00` | END | |
| `$01` | IF | warunek (2 B), cel, gdy fałsz (2 B) |
| `$02` | JUMP | cel (2 B) |
| `$03`, `$04` | SET_FLAG, CLEAR_FLAG | flaga |
| `$05`, `$06` | SET_VAR, ADD_VAR | zmienna, wartość (w ADD_VAR ze znakiem) |
| `$07` | MOVE_ITEM | przedmiot, miejsce |
| `$08` | SAY | tekst |
| `$09` | WALK | kolumna, wiersz |
| `$0A` | ANIM | aktor (0 bohater, 1–2 NPC), animacja |
| `$0B` | WAIT | ramki |
| `$0C` | DIALOG | numer dialogu |
| `$0D` | GOTO_ROOM | lokacja, kolumna, wiersz |
| `$0E` | END_GAME | tekst |

### Blok logiki lokacji

Rozpakowany pod `$B800`. Wskaźniki to 16-bitowe przesunięcia od początku bloku, młodszy bajt pierwszy; 0 oznacza brak.

| Przesunięcie | Zawartość |
| --- | --- |
| 0 | 5 kolorów: `COLBAK`, `COLPF0`, `COLPF1`, `COLPF2`, `COLPF3` |
| 5, 6 | Numer zestawu znaków A i B |
| 7 | Zarezerwowane, 0 |
| 8, 10, 12, 14 | Obiekty, hotspoty, strefy ruchu, NPC |
| 16, 18 | Skrypt wejścia, skrypt wyjścia |
| 20, 22 | Tabela dialogów, tabela tekstów |

- **Obiekty:** liczba, potem na obiekt `x y w h n` i `n` razy `warunek(2) kafle(2)`. Builder wyrównuje wszystkie stany do wspólnego prostokąta i wypełnia je tłem. Ostatni stan ma pusty warunek.
- **Hotspoty:** liczba, potem po 12 B: `x1 y1 x2 y2 wx wy facing name warunek(2) reguły(2)`.
- **Reguły:** po 6 B: `czasownik przedmiot warunek(2) skrypt(2)`, przedmiot `$FF` = żaden; lista kończy się `$FF`.
- **Strefy:** `n`, `n` prostokątów po 4 B, tablica następnej strefy `n × n` (`$FF` brak drogi), tablica przejść `n × n` par kolumna, wiersz.
- **NPC:** liczba, potem `aktor animacja x y`.
- **Dialog:** liczba węzłów i wskaźniki. Węzeł: `tekst n`, potem `n` razy `tekst warunek(2) skrypt(2) następny`, gdzie `$FF` kończy rozmowę.
- **Teksty:** wskaźniki; numery 0–127 z lokacji, 128–255 wspólne. Kody ekranowe, `$FD` nowa strona, `$FE` nowy wiersz, `$FF` koniec.

Mapa lokacji (720 B) i zestawy znaków (po 1024 B) są osobnymi strumieniami ZX0. Lokacje mogą dzięki temu współdzielić zestaw.

---

### Task 1: Narzędzia i emulator sterowany z Pythona

**Files:** Create: `pyproject.toml`, `.gitignore`, `README.md`, `tools/build_mads.sh`, `tools/build_libatari800.sh`, `src/adventure_studio/__init__.py`, `src/adventure_studio/emulator.py`, `tests/conftest.py`, `tests/fixtures/hello.asm`; Test: `tests/test_emulator.py`

**Interfaces — Produces:**
- `Emulator(xex: Path, pal: bool = True)` z metodami `frame(n: int = 1) -> None`, `joystick(dx: int, dy: int, fire: bool) -> None`, `peek(addr: int, n: int = 1) -> bytes`, `screenshot(path: Path) -> None`, `close() -> None`. Biblioteka ma stan globalny, więc każda instancja działa w osobnym procesie (`multiprocessing`, metoda `spawn`).
- `find_mads() -> Path` w `emulator.py`: zmienna `AAS_MADS`, potem `.tools/mads`, potem `PATH`.
- Fixture `assemble(source: Path) -> Path` w `conftest.py`.

- [ ] **Step 1:** `tools/build_mads.sh` klonuje `https://github.com/tebe6502/mad-assembler`, przechodzi na commit `b54b2f504b6c77962ea7cb2fc65ca291347500e3` i buduje przez `fpc -Mdelphi -O3 mads.pas` do `.tools/mads`.
- [ ] **Step 2:** `tools/build_libatari800.sh` klonuje `https://github.com/atari800/atari800` z tagiem `ATARI800_5_2_0`, uruchamia `./autogen.sh`, `CFLAGS="-O2 -fPIC" ./configure --target=libatari800` i `make`. Linkuje do `.tools/libatari800.so` z `-Wl,-z,muldefs -Wl,--whole-archive`; bez `muldefs` symbole z `sound.o` się powtarzają.
- [ ] **Step 3:** Uruchom oba skrypty. Oczekiwane: `.tools/mads` wypisuje `mads 2.1.9`, istnieje `.tools/libatari800.so`.
- [ ] **Step 4: Test, który nie przechodzi.** `hello.asm` zapisuje `$2A` pod `$0600`, a potem w pętli kopiuje `STICK0` (`$0278`) do `$0601` i `STRIG0` (`$0284`) do `$0602`.

```python
def test_program_runs_and_reads_joystick(assemble):
    emu = Emulator(assemble(FIXTURES / "hello.asm"))
    emu.frame(120)
    assert emu.peek(0x0600) == b"\x2a"
    emu.joystick(1, 0, True); emu.frame(3)
    assert emu.peek(0x0601, 2) == bytes([7, 0])
    emu.joystick(0, 0, False); emu.frame(3)
    assert emu.peek(0x0601, 2) == bytes([15, 1])

def test_two_emulators_are_independent(assemble):
    xex = assemble(FIXTURES / "hello.asm")
    a, b = Emulator(xex), Emulator(xex)
    a.frame(120)
    assert a.peek(0x0600) == b"\x2a" and b.peek(0x0600) != b"\x2a"
```

- [ ] **Step 5:** `pytest tests/test_emulator.py -v` → FAIL, brak modułu.
- [ ] **Step 6:** Napisz `emulator.py`. Argumenty startowe: `-xl -nobasic` oraz `-pal` lub `-ntsc`. `input_template_t` ma `joy0` pod indeksem 8 i `trig0` pod 9; bity `joy0`: 1 góra, 2 dół, 4 lewo, 8 prawo, wciśnięty = 1. Paletę zrzutu daje symbol `Colours_table`, a obraz ma 384 × 240.
- [ ] **Step 7:** Ten sam test → PASS. Commit: `feat: emulator control and tool builds`.

### Task 2: Model projektu i wczytywanie

**Files:** Create: `src/adventure_studio/model.py`; Test: `tests/test_model.py`, `tests/fixtures/mini/` (1 lokacja, 1 przedmiot)

**Interfaces — Produces:** `load_project(root: Path) -> Project`, `ProjectError(file: str, item: str, message: str)`. `Project` ma `config, items, texts, charsets, prefabs, sprites, rooms, dialogs`; każdy poza `config` to `dict[str, …]` w kolejności alfabetycznej, a pozycja w nim jest numerem.

Pola JSON:

```json
// project.json
{"version": 1, "target": "xl64", "title": "Wieża", "start": {"room": "karczma", "at": [20, 16]},
 "hero": {"sprite": "bohater", "walk": "walk-right"},
 "flags": ["wie_o_studni"], "vars": {"monety": 0},
 "verbs": ["Użyj", "Podnieś", "Otwórz", "Zamknij", "Popchnij", "Pociągnij", "Daj", "Patrz"]}
// rooms/karczma.json
{"colors": [0, 18, 22, 42, 14], "charset_a": "wnetrze", "charset_b": "wnetrze",
 "map": [{"prefab": "sciana", "at": [0, 0]}],
 "objects": [{"id": "lina", "at": [30, 14], "states": [{"if": [{"item_here": "lina"}], "prefab": "lina"}, {"prefab": null}]}],
 "npcs": [{"actor": 1, "sprite": "karczmarz", "anim": "stoi", "at": [28, 14]}],
 "walk": [[2, 14, 37, 17]],
 "hotspots": [{"id": "lina", "name": "Lina", "rect": [30, 14, 32, 15], "stand": [29, 16], "facing": "right",
   "if": [{"item_here": "lina"}],
   "rules": [{"verb": "Podnieś", "do": [{"take": "lina"}, {"say": "Przyda się."}]}]}],
 "on_enter": [], "on_exit": []}
// dialogs/karczmarz.json
{"room": "karczma", "start": "powitanie", "nodes": {"powitanie": {"text": "Czego tu?",
 "options": [{"text": "Gdzie jest klucz?", "if": [{"not_flag": "wie_o_studni"}], "do": [{"set_flag": "wie_o_studni"}], "next": "studnia"}]}}}
```

Warunki: `flag`, `not_flag`, `var_eq: [n, v]`, `var_gt: [n, v]`, `has_item`, `item_here`. Akcje: `set_flag`, `clear_flag`, `set_var`, `add_var`, `take`, `drop`, `remove_item`, `say`, `walk`, `anim`, `wait`, `dialog`, `goto_room: {room, at}`, `end_game` oraz `{"if": […], "then": […], "else": […]}`. `items.json` podaje dla przedmiotu `name` i `start` (lokacja lub `null`), a `texts.json` klucze `defaults` (czasownik → tekst) i `shared`.

- [ ] **Step 1: Testy.** Parametryzowany test psuje kopię `mini` i sprawdza `ProjectError.file` oraz `ProjectError.item`:

| Zmiana | `file` | `item` |
| --- | --- | --- |
| Reguła używa nieznanej flagi `duch` | `rooms/pokoj.json` | `duch` |
| `target` = `xe128` | `project.json` | `target` |
| 13 przedmiotów | `items.json` | `items` |
| Hotspot z regułami i `stand` poza strefami ruchu | `rooms/pokoj.json` | id hotspotu |
| 9 stref ruchu | `rooms/pokoj.json` | `walk` |
| Węzeł z 5 odpowiedziami | `dialogs/x.json` | nazwa węzła |
| Czasownik bez odpowiedzi domyślnej | `texts.json` | czasownik |

- [ ] **Step 2:** `pytest tests/test_model.py -v` → FAIL.
- [ ] **Step 3:** Napisz modele z `extra="forbid"` i sprawdzanie odwołań. Błędy Pydantic zamieniaj na `ProjectError`.
- [ ] **Step 4:** Testy → PASS. Commit: `feat: project model and validation`.

### Task 3: Grafika, sprite'y i teksty

**Files:** Create: `src/adventure_studio/assets.py`, `tests/fixtures/project.sprite.json` (przykład ze Sprite Editora bez zmian); Test: `tests/test_assets.py`

**Interfaces — Produces:**
- `zx0_pack(data: bytes) -> bytes`, `zx0_unpack(data: bytes) -> bytes`; `zx0_pack` zawsze sprawdza wynik rozpakowaniem.
- `load_sprites(path: Path) -> dict[str, Animation]`; `Animation(name, frame_duration, loop, color, color2, frames: list[tuple[bytes, bytes]])`, gdzie para to wiersze gracza parzystego i nieparzystego.
- `render_map(room: Room, project: Project) -> bytes` (720 B) i `object_tiles(obj, room, project) -> tuple[Rect, list[bytes]]`.
- `encode_text(text: str, width: int = 38, lines: int = 6) -> bytes`.

- [ ] **Step 1: Testy.**

```python
def test_walk_right_planes(sprite_file):
    walk = load_sprites(sprite_file)["walk-right"]
    assert (len(walk.frames), walk.frame_duration, walk.color, walk.color2) == (5, 4, 246, 250)
    even, odd = walk.frames[0]
    assert (even[0], odd[0]) == (0b00010000, 0b00001000)   # "00012000"
    assert (even[1], odd[1]) == (0b00011000, 0b00111000)   # "00233000"

@pytest.mark.parametrize("data", [b"\0" * 720, bytes(range(256)) * 4, b"a"])
def test_zx0_roundtrip(data):
    assert zx0_unpack(zx0_pack(data)) == data

def test_polish_text_wraps_and_ends():
    out = encode_text("Zażółć gęślą jaźń " * 4)
    assert out[-1] == 0xFF and out.count(0xFE) == 1 and max(len(l) for l in out[:-1].split(b"\xfe")) <= 38

def test_unknown_character_is_reported():
    with pytest.raises(ProjectError, match="€"):
        encode_text("5 €")
```

Dodaj test: niewidoczny stan obiektu daje dokładnie kafle tła spod prostokąta, a prefab z zestawu `b` w wierszu 3 zgłasza `ProjectError`.

- [ ] **Step 2:** `pytest tests/test_assets.py -v` → FAIL.
- [ ] **Step 3:** Napisz `assets.py`. Prefab w `prefabs/*.json` ma `charset`, `width`, `height`, `tiles`. Polskie litery `ąćęłńóśźżĄĆĘŁŃÓŚŹŻ` zajmują kody ekranowe 64–81 (w miejscu znaków graficznych Atari) czcionki panelu `engine/font.bin`; resztę znaków narysuj od nowa, bez kopiowania ROM-u Atari.
- [ ] **Step 4:** Testy → PASS. Commit: `feat: asset compilation`.

### Task 4: Kompilator logiki

**Files:** Create: `src/adventure_studio/abi.py`, `src/adventure_studio/logic.py`; Test: `tests/test_logic.py`

**Interfaces:**
- Consumes: `Project` (zadanie 2), `encode_text`, `object_tiles` (zadanie 3).
- Produces: `abi.write_inc(path: Path) -> None`; `compile_conditions(conds, ctx) -> bytes`; `compile_script(actions, ctx) -> bytes`; `walk_table(rects: list[Rect]) -> bytes`; `compile_room(name: str, project: Project) -> bytes`.

- [ ] **Step 1: Testy.** Oczekiwane bajty: `[{"set_flag": f0}]` → `03 00 00`; `[{"add_var": [v0, -1]}]` → `06 00 FF 00`; `[{"take": i0}]` → `07 00 FF 00`; warunki `[flag f0, var_gt [v0, 3]]` → `01 00 04 00 03 00`. Dla `if/then/else` sprawdź, że po `then` jest JUMP za `else`. Dla stref `[[0,14,10,17],[11,14,20,17],[21,14,30,17]]` następną strefą z 0 do 2 jest 1, a przejście leży w obu sąsiednich strefach lub na ich styku. Strefy rozłączne dają `$FF`. Blok ponad 2048 B zgłasza `ProjectError` z nazwą lokacji i rozmiarem.
- [ ] **Step 2:** `pytest tests/test_logic.py -v` → FAIL.
- [ ] **Step 3:** Napisz `abi.py` i `logic.py` według rozdziału „Formaty wspólne”. Trasy licz przeszukiwaniem wszerz.
- [ ] **Step 4:** Testy → PASS. Commit: `feat: logic compiler`.

### Task 5: Builder i pierwsza lokacja na ekranie

**Files:** Create: `src/adventure_studio/builder.py`, `src/adventure_studio/cli.py`, `engine/main.asm`, `engine/zx0.asm`, `engine/screen.asm`; Test: `tests/test_build.py`

**Interfaces — Produces:** `build(root: Path) -> BuildResult(xex: Path, labels: dict[str, int], report: MemoryReport)`; polecenie `aas build KATALOG`; procedura 6502 `load_room` (A = numer lokacji) jako jedyne miejsce, które zna położenie lokacji.

- [ ] **Step 1: Testy.** Zbuduj `mini`, uruchom 120 ramek i sprawdź: `MODE == 1`; 720 B pod `$B400` równe `render_map`; początek `$A800` równy zestawowi A; `ROOM` równy lokacji startowej. Powtórz dla NTSC. Projekt z danymi ponad `$9FFF` zgłasza `ProjectError` z listą rozmiarów lokacji.
- [ ] **Step 2:** `pytest tests/test_build.py -v` → FAIL.
- [ ] **Step 3:** Napisz builder: dane i `abi.inc` trafiają do `build/`, potem `mads engine/main.asm -i:build -o:… -t:…`; kod błędu MADS przerywa budowanie i pokazuje jego komunikat.
- [ ] **Step 4:** Napisz ekran: 18 wierszy ANTIC 4, 6 wierszy ANTIC 2, DLI po wierszu 9 (zestaw B) i po wierszu 18 (czcionka i kolory panelu). `PRIOR` = `$31`: gracze przed tłem, piąty gracz, trzeci kolor z nałożenia. Rejestry sprite'ów i kolory zmieniaj tylko w VBI. BASIC wyłącz bitem 1 `PORTB` na starcie.
- [ ] **Step 5:** Testy → PASS. Zapisz zrzut ekranu i obejrzyj go. Commit: `feat: builder and room display`.

### Task 6: Kursor, panel i ekwipunek

**Files:** Create: `engine/input.asm`, `engine/text.asm`, `src/adventure_studio/player.py`; Test: `tests/test_panel.py`

**Interfaces — Produces:** `Player(result: BuildResult, project: Project, pal: bool = True)` z metodami `wait_idle(limit: int = 1500)`, `move_to(x: int, y: int)`, `verb(name)`, `item(name)`, `hotspot(id)`, `click()`, `read_panel() -> list[str]`. Procedura `print_text` (numer tekstu w A).

- [ ] **Step 1: Testy.** Kursor nad hotspotem ustawia `HOVER`, a wiersz 0 panelu zawiera jego nazwę. Kliknięcie w „Otwórz” ustawia `VERB` na 2. Kursor nie wychodzi poza 0–159 i 0–191. Wychylenie na 4 ramki przenosi kursor do środka najbliższego hotspotu po prawej, a trzymanie przez 30 ramek przesuwa go płynnie. Ekwipunek pokazuje tylko przedmioty z miejscem `$FF`.
- [ ] **Step 2:** `pytest tests/test_panel.py -v` → FAIL.
- [ ] **Step 3:** Kursor to cztery pociski jako piąty gracz. Ruch zaczyna się po 8 ramkach trzymania; krótsze wychylenie to skok. Najbliższy cel: najmniejsze `odległość w osi + 2 × odległość w poprzek` w połowie ekranu po stronie wychylenia. Czasowniki są w wierszach 1–2 panelu, po 4 pola szerokości 10; przedmioty w wierszach 3–5.
- [ ] **Step 4:** Testy → PASS. Commit: `feat: cursor, verbs and inventory panel`.

### Task 7: Bohater i NPC

**Files:** Create: `engine/hero.asm`; Test: `tests/test_walk.py`

**Interfaces — Produces:** procedura `walk_to` (X = kolumna, Y = wiersz), po dojściu `MODE` wraca do wartości sprzed marszu.

- [ ] **Step 1: Testy.** W projekcie z 3 strefami w kształcie litery U kliknięcie w odległą strefę doprowadza bohatera do celu, a w każdej ramce jego pozycja leży w jednej ze stref. Marsz w lewo ustawia `FACING` na 0, a bajty gracza P0 są lustrzanym odbiciem klatki. Kliknięcie w miejsce bez drogi nie zmienia pozycji.
- [ ] **Step 2:** `pytest tests/test_walk.py -v` → FAIL.
- [ ] **Step 3:** Bohater to P0 i P1, NPC to P2 i P3. Krok: 1 piksel w poziomie na ramkę i 1 linia w pionie na ramkę. Odbicie przez tablicę 256 B tworzoną na starcie. Animacja zmienia klatkę co `frame_duration` ramek, a stojący bohater używa klatki 0.
- [ ] **Step 4:** Testy → PASS. Commit: `feat: hero walking and NPC sprites`.

### Task 8: Reguły, skrypty i stany obiektów

**Files:** Create: `engine/script.asm`; Test: `tests/test_rules.py`

**Interfaces — Produces:** procedury `run_script` (adres w A/X) i `eval_cond` (adres w A/X, wynik w C). Kliknięcie hotspotu: marsz, obrót, pierwsza pasująca reguła albo odpowiedź domyślna. „Patrz” działa bez marszu.

- [ ] **Step 1: Testy.** Każde polecenie z tabeli ma test przez małą lokację. Dodatkowo:
  - `test_rule_runs_when_already_in_place`: bohater w punkcie dojścia, reguła uruchamia się bez zmiany pozycji.
  - `test_new_click_cancels_pending_rule`: kliknięcie B w trakcie marszu do A ustawia tylko flagę B.
  - `test_object_state_survives_room_change`: otwórz drzwi, wyjdź, wróć; kafle na ekranie to nadal otwarte drzwi.
  - `test_add_var_saturates`: 250 + 10 → 255, 3 − 5 → 0.
  - `test_first_matching_rule_wins` i `test_default_answer` (sprawdza `TEXT_ID`).
- [ ] **Step 2:** `pytest tests/test_rules.py -v` → FAIL.
- [ ] **Step 3:** Napisz interpreter. Obiekty odświeżaj na końcu skryptu oraz przed SAY, WAIT i DIALOG. GOTO_ROOM uruchamia skrypt wyjścia, `load_room`, skrypt wejścia i kończy bieżący skrypt.
- [ ] **Step 4:** Testy → PASS. Commit: `feat: rules, scripts and object states`.

### Task 9: Teksty i dialogi

**Files:** Create: `engine/dialog.asm`; Test: `tests/test_dialog.py`

- [ ] **Step 1: Testy.** SAY z dwiema stronami wymaga dwóch naciśnięć przycisku. Odpowiedź z niespełnionym warunkiem nie jest widoczna. Wybór odpowiedzi wykonuje jej akcje i przechodzi do `next`. Po rozmowie wraca panel z czasownikami. Węzeł bez widocznych odpowiedzi kończy rozmowę po naciśnięciu przycisku. Trzymanie przycisku nie przewija kilku stron.
- [ ] **Step 2:** `pytest tests/test_dialog.py -v` → FAIL.
- [ ] **Step 3:** Napisz dialogi: 2 wiersze wypowiedzi, 4 wiersze odpowiedzi, wskazana odpowiedź w negatywie, wybór joystickiem w górę i w dół.
- [ ] **Step 4:** Testy → PASS. Commit: `feat: dialogs`.

### Task 10: Gra „Wieża” i przejście od startu do końca

**Files:** Create: `examples/wieza/**`; Modify: `README.md`; Test: `tests/test_wieza.py`

Przebieg: w karczmie bohater podnosi linę i pyta karczmarza o klucz (`wie_o_studni`). Na podwórzu używa liny na studni i dostaje klucz. Klucz otwiera drzwi wieży. W wieży „Użyj” na latarni kończy grę. Lina użyta na studni bez rozmowy daje tekst „Po co miałbym tam zaglądać?”.

- [ ] **Step 1: Test.** Dla PAL i NTSC przejdź całą grę wyłącznie joystickiem przez `Player`; na końcu `MODE == 5`. Osobno: próba ze studnią przed rozmową nie daje klucza, a zamknięte drzwi nie wpuszczają do wieży.
- [ ] **Step 2:** `pytest tests/test_wieza.py -v` → FAIL.
- [ ] **Step 3:** Zrób grafikę, lokacje, dialog i teksty. Bohater używa `walk-right` z przykładowego pliku.
- [ ] **Step 4:** Test → PASS. Zapisz zrzuty trzech lokacji i raport pamięci; porównaj średni rozmiar lokacji z szacunkiem 1,65–2,3 KB ze specyfikacji i oceny.
- [ ] **Step 5:** Opisz w `README.md` budowanie narzędzi, `aas build examples/wieza` i `pytest`. Commit: `feat: playable example game`.
