# Atari Adventure Studio

Generator przygodówek point-and-click dla 8-bitowych komputerów Atari (65XE/800XL, 64 KB, PAL i NTSC).

Z gry zapisanej w plikach JSON powstaje plik `.xex`, a okno podglądu uruchamia go w emulatorze. Całą grę, od lokacji po reguły i dialogi, robi się w edytorze, który sprawdza też, czy da się ją ukończyć.

![Przykładowa gra „Wieża”](docs/images/wieza.png)

- [Specyfikacja](docs/superpowers/specs/2026-12-24-atari-adventure-studio-design.md)
- Plany: [etap 1](docs/superpowers/plans/2026-12-24-etap-1-grywalny-wycinek.md), [etap 2](docs/superpowers/plans/2026-12-24-etap-2-podglad.md), [etap 3](docs/superpowers/plans/2026-12-24-etap-3-edytor-ekranow.md), [etap 4](docs/superpowers/plans/2026-12-24-etap-4-edytor-logiki.md), [etap 5](docs/superpowers/plans/2026-12-24-etap-5-wersja-1-0.md)
- [Próba na prawdziwym Atari](docs/proba-na-atari.md)

## Windows

Paczka [`atari-adventure-studio-win64.zip`](https://github.com/grzes71/atari-adventure-studio/releases/latest) działa bez instalacji w Windows 10 (od wersji 1903) i 11. Rozpakuj ją w całości, zanim coś uruchomisz.

- `Edytor.bat` pokazuje listę gier i pozwala założyć nową. Katalog gry można też na niego przeciągnąć.
- `Podglad.bat` otwiera przykładową grę. Przeciągnij na niego katalog innej gry, żeby otworzyć właśnie ją.
- `Zbuduj.bat` tworzy plik `.xex` w podkatalogu `build` gry. Przeciąganie działa tak samo.

Paczkę składają w systemie Linux `tools/build_windows_tools.sh` i `tools/package_windows.sh`.

## Edytor

![Edytor ekranów](docs/images/edytor.png)

```bash
.venv/bin/aas edit examples/wieza               # bez katalogu: lista gier i „Nowa gra”
```

- Warstwy (Tło, Obiekty, Hotspoty, Strefy ruchu, Postacie) wybiera się na pasku. Zaznaczony element przesuwa się myszą lub strzałkami, a Delete go usuwa.
- Hotspoty i strefy rysuje się, przeciągając myszą po pustym miejscu.
- Prefab składa się ze znaków zestawu: lewy przycisk maluje, prawy pobiera znak.
- Znaki (`.fnt`, 1024 B) rysuje się w osobnym programie, na przykład w Atari FontMaker, a postacie w Sprite Editorze. Dodaje je menu „Projekt”. Gdy inny program zapisze plik gry, edytor od razu go wczyta.
- Reguły hotspotów oraz skrypty wejścia i wyjścia są w lokacji, w zakładce „Reguły”. Działa pierwsza reguła od góry, która pasuje. Z przedmiotem z ekwipunku łączą się tylko czasowniki trzeci i dziewiąty („Użyj” i „Daj”). Przejście do innej lokacji daje się czasownikowi „Idź”, a rozmowę czasownikowi „Mów”. Na listach flag, zmiennych, przedmiotów i dialogów jest też pozycja, która dodaje nową nazwę.
- Dialog to graf: przeciągnięcie od odpowiedzi do węzła łączy je, a na puste miejsce dodaje nowy węzeł.
- Przedmioty, flagi, zmienne, teksty i czasowniki są w gałęzi „Gra”.
- Dźwięk to lista kroków w gałęzi „Dźwięki”: barwa, wysokość, głośność i długość. Przycisk „Posłuchaj” odgrywa go tak, jak zagra Atari, a w grze robi to akcja „Zagraj dźwięk”.
- Strona „Gra” → „Pamięć” pokazuje, ile zajmuje każda lokacja, zestaw znaków i dźwięk, ile zostało wolnego, a gdy gra się nie mieści, ile brakuje.
- „Gra” → „Eksportuj .xex…” zapisuje gotową grę we wskazanym miejscu.
- F5 zapisuje grę i uruchamia ją od otwartej lokacji. Każdy następny zapis odświeża podgląd.

![Edytor reguł](docs/images/reguly.png)

![Edytor dialogów](docs/images/dialog.png)

![Strona „Pamięć”](docs/images/pamiec.png)

### Czy grę da się ukończyć?

Edytor sam przegląda wszystko, co może zrobić gracz, i pokazuje wynik na liście problemów oraz na stronie „Gra” → „Sprawdzenie gry”: przejście gry krok po kroku i ruchy, po których jest już za późno. To samo robi polecenie:

```bash
.venv/bin/aas check examples/wieza
```

Sprawdzanie zna tylko reguły gry i zakłada, że bohater dojdzie do każdego hotspotu. Gdy wiele zagadek można rozwiązywać w dowolnej kolejności, wynik bywa niepełny i program to pisze.

## Podgląd

![Okno podglądu](docs/images/podglad.png)

```bash
.venv/bin/aas preview examples/wieza            # albo z opcją --room podworze
```

- Strzałki lub WSAD to joystick, a spacja lub Enter to przycisk.
- Przycisk „Dźwięk” (M) wycisza grę.
- Po zapisaniu pliku projektu gra wczytuje się od nowa w tej samej lokacji, z tymi samymi flagami, zmiennymi i przedmiotami. Błąd w pliku nie przerywa gry.
- Panel „Stan gry” pokazuje stan i pozwala go zmienić. Obiekty w lokacji i ekwipunek na ekranie gry uwzględnią zmianę po „Wczytaj ze stanem” (F6).

## Instalacja w systemie Linux

Potrzebne są (także w WSL) Python 3.11 lub nowszy, `git`, `gcc`, `make`, `autoconf`, `automake` i Free Pascal (`fp-compiler`). Dźwięk w podglądzie wymaga biblioteki PortAudio (`libportaudio2`); bez niej wszystko inne działa.

```bash
tools/build_mads.sh             # asembler MADS, trafia do .tools/
tools/build_libatari800.sh      # emulator do testów, trafia do .tools/
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
```

## Budowanie gry

```bash
.venv/bin/aas build examples/wieza
```

Plik `examples/wieza/build/wieza.xex` działa na Atari z 64 KB i w emulatorze, na przykład Altirra lub atari800. Polecenie wypisuje też raport pamięci.

Lokacje, które nie mieszczą się w zwykłej pamięci, trafiają pod ROM systemu ($C000–$CFFF i $D800–$FFF9). Loader, który sam tam mieszka, na przykład SpartaDOS X, może nie wczytać tak dużej gry. Mniejsze gry tej pamięci nie używają.

## Sterowanie

Joystick w pierwszym porcie przesuwa kursor. Krótkie wychylenie przeskakuje do najbliższego celu w tym kierunku. Przycisk wybiera czasownik, przedmiot lub cel, a „Idź” jest wybrane samo na początku i po każdym poleceniu. W rozmowie przycisk zatwierdza odpowiedź wskazaną joystickiem.

## Testy

```bash
.venv/bin/pytest -n auto
```

Testy uruchamiają grę w emulatorze i sterują nią joystickiem. `tests/test_wieza.py` i `tests/test_zamek.py` przechodzą całe przykładowe gry w PAL i NTSC.

## Katalogi

| Katalog | Zawartość |
| --- | --- |
| `src/adventure_studio/` | Wczytywanie projektu, kompilator, builder i sterowanie emulatorem |
| `engine/` | Silnik gry w asemblerze 6502 |
| `examples/wieza/` | Przykładowa gra z 3 lokacjami; jej grafikę rysuje `tools/draw_wieza.py` |
| `examples/zamek/` | Większy przykład: 15 lokacji, dialogi, dźwięki; grafikę rysuje `tools/draw_zamek.py` |
| `templates/nowa_gra/` | Wzór dla nowej gry; tworzy go `tools/draw_template.py` |
| `tools/` | Budowanie narzędzi i czcionki |

## Licencja

GNU GPL v3, zobacz [LICENSE](LICENSE). Podgląd korzysta z emulatora [Atari800](https://github.com/atari800/atari800) (GPL v2 lub nowsza), a grę składa [MADS](https://github.com/tebe6502/mad-assembler) (MIT).
