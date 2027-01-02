# Atari Adventure Studio

[![CI](https://github.com/grzes71/atari-adventure-studio/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/grzes71/atari-adventure-studio/actions/workflows/ci.yml)
[![Wydanie](https://img.shields.io/github/v/release/grzes71/atari-adventure-studio?label=wydanie)](https://github.com/grzes71/atari-adventure-studio/releases/latest)

Program do tworzenia przygodówek point-and-click dla 8-bitowych komputerów Atari XL/XE (64 KB, PAL i NTSC). Lokacje, postacie, reguły, dialogi i dźwięki układa się w edytorze, od razu próbuje w emulatorze, a gotowa gra jest jednym plikiem `.xex`, który działa na prawdziwym Atari.

![Przykładowa gra „Wieża”](docs/images/wieza.png)

## Instalacja

**Z Pythonem.** Potrzebny jest 64-bitowy Python 3.11 lub nowszy. Na stronie [najnowszego wydania](https://github.com/grzes71/atari-adventure-studio/releases/latest) jest gotowe polecenie dla każdego systemu, na przykład dla Windows:

```
pip install https://github.com/grzes71/atari-adventure-studio/releases/download/v1.12.1/atari_adventure_studio-1.12.1-py3-none-win_amd64.whl
```

Pakiet dla Linuksa kończy się na `linux_x86_64.whl`. Aktualizuje się tak samo, adresem nowszego wydania. Program uruchamia polecenie:

```
atari-adventure-studio
```

**Windows bez Pythona.** Pobierz z wydania `atari-adventure-studio-win64.zip`, rozpakuj całość i uruchom `Atari Adventure Studio.exe`. Działa w Windows 10 (od wersji 1903) i 11.

Asembler, emulator i przykładowe gry są w środku. W systemie Linux dźwięk wymaga jeszcze biblioteki PortAudio (`libportaudio2`); bez niej działa wszystko poza dźwiękiem.

## Pierwsze kroki

1. Po uruchomieniu wybierz z listy `wieza` (3 lokacje) albo `zamek` (15 lokacji). Przykład kopiuje się do katalogu „Atari Adventure Studio” w Dokumentach, więc można go dowolnie zmieniać. „Nowa gra…” zakłada własną, najmniejszą grę, która działa.
2. Naciśnij F5, żeby zagrać od otwartej lokacji. Podgląd odświeża się po każdym zapisie.
3. Zmień coś w lokacji, regule albo dialogu i zapisz.
4. „Gra” → „Eksportuj .xex…” zapisuje gotową grę.

Plik `.xex` uruchomisz na Atari z 64 KB pamięci (przez SIDE, SDrive, FujiNet i podobne) albo w emulatorze, na przykład Altirra. [Próba na prawdziwym Atari](docs/proba-na-atari.md) mówi, co warto sprawdzić, i zawiera całe przejście „Zamku”.

## Jak się gra

Joystick w pierwszym porcie przesuwa kursor, a krótkie wychylenie przeskakuje do najbliższego celu w tym kierunku. Przycisk wybiera polecenie, przedmiot lub cel, a w rozmowie odpowiedź.

```
Idź  Mów  Użyj   Popchnij   Otwórz
Daj  Weź  Patrz  Pociągnij  Zamknij
```

„Idź” jest wybrane samo na początku i po każdym poleceniu: prowadzi bohatera i przenosi do innych lokacji. „Mów” zaczyna rozmowy. Kliknięcie przedmiotu z ekwipunku przy „Idź” wybiera „Użyj”. Gra może mieć 64 przedmioty (z własnymi opisami trochę mniej, bo nazwy, opisy i teksty wspólne mają razem limit 127). Gdy bohater niesie ich więcej niż 12, ostatnie pole ekwipunku („Dalej >”) pokazuje następne.

## Edytor

![Edytor ekranów](docs/images/edytor.png)

- Warstwy (Tło, Obiekty, Hotspoty, Strefy ruchu, Postacie) wybiera się na pasku. Zaznaczony element przesuwa się myszą lub strzałkami, a Delete go usuwa.
- Hotspoty i strefy rysuje się, przeciągając myszą po pustym miejscu.
- Panel „Pasy i kolory” układa pasy lokacji (patrz niżej) i zmienia ich kolory. Pas przesuwa się razem z prefabami i obiektami, które na nim leżą. Nowy pas dodaje „Projekt” → „Nowy pas…”.
- Prefab i pas składają się ze znaków zestawu: lewy przycisk maluje, prawy pobiera znak. Zaznaczenie „Pas z własnymi kolorami” zmienia prefab w pas.
- Postacie rysuje się w programie: „Projekt” → „Nowy sprite…”. Mają 8 pikseli szerokości, do 32 wysokości i jeden lub dwa kolory; piksel w obu naraz daje trzeci. Postać z drugim kolorem musi być w lokacji sama z bohaterem. Animacja może mieć jedną klatkę albo więcej. „Importuj z pliku…” dodaje do sprite'a wybrane animacje z pliku Sprite Editora.
- Bohater potrzebuje chodu w prawo (w lewo gra go odbija). Chód w górę i w dół można dodać osobno; bez nich idzie bokiem.
- Znaki (`.fnt`, 1024 B) rysuje się w osobnym programie, na przykład w Atari FontMaker. Dodaje je menu „Projekt”, tak jak gotowe pliki ze Sprite Editora. Gdy inny program zapisze plik gry, edytor od razu go wczyta.
- Ekran tytułowy to strona „Gra” → „Ekran tytułowy”: 40 × 24 znaki w trybie ANTIC 2. Pisze się na nim z klawiatury albo rysuje znakami z tabeli, także w negatywie. Na początku jest czarny z białymi literami; można zmienić kolor tła i ramki oraz jasność liter (ich odcień jest w tym trybie zawsze taki jak tła). Znaki, także polskie litery, są z czcionki gry (strona „Czcionka”). Strzałki „Przesuń ekran” (albo Ctrl i strzałka na klawiaturze) przesuwają całą zawartość o jeden znak; to, co wyjdzie z jednej strony, wraca z drugiej. W pliku `.xex` ekran jest spakowany. Gra czeka na nim na przycisk joysticka i wraca do niego po zakończeniu.
- Na ekranie tytułowym może grać muzyka. Przycisk „Wybierz plik DSL…” na tej samej stronie wczytuje plik Music DSL z programu [atari-music-composer](https://github.com/grzes71/atari-music-composer) ([opis formatu](https://github.com/grzes71/atari-music-composer/blob/main/docs/reference/music-dsl.md)). Melodia gra w kółko, a przycisk joysticka, który zaczyna grę, ją kończy. Dane melodii mogą mieć do 3072 bajtów. Instrumentów z katalogu (`catalog=`) program jeszcze nie obsługuje, wystarczą te z `character=`.
- Polecenia, ekwipunek i teksty gra pisze czcionką z pliku `font.fnt` w swoim folderze. Na stronie „Gra” → „Czcionka” wczytuje się inną i wskazuje, którym znakiem pisać każdą polską literę, bo czcionki mają je w różnych miejscach.
- Reguły hotspotów oraz skrypty wejścia i wyjścia są w lokacji, w zakładce „Reguły”. Działa pierwsza reguła od góry, która pasuje. Z przedmiotem z ekwipunku łączą się tylko czasowniki trzeci i dziewiąty („Użyj” i „Daj”). Przejście do innej lokacji daje się czasownikowi „Idź”, a rozmowę czasownikowi „Mów”. Na listach flag, zmiennych, przedmiotów i dialogów jest też pozycja, która dodaje nową nazwę.
- Dialog to graf: przeciągnięcie od odpowiedzi do węzła łączy je, a na puste miejsce dodaje nowy węzeł.
- Przedmioty, flagi, zmienne, teksty i czasowniki są w gałęzi „Gra”.
- Dźwięk to lista kroków w gałęzi „Dźwięki”: barwa, wysokość, głośność i długość. Przycisk „Posłuchaj” odgrywa go tak, jak zagra Atari, a w grze robi to akcja „Zagraj dźwięk”.
- Strona „Gra” → „Pamięć” pokazuje, ile zajmuje każda lokacja, zestaw znaków i dźwięk, ile zostało wolnego, a gdy gra się nie mieści, ile brakuje.
- „Gra” → „Zapisz jako…” (Ctrl+Shift+S) zapisuje całą grę, czyli `project.yaml` i wszystkie zasoby z jego listy, w wybranym folderze. Dalej pracuje się na tej kopii, a poprzedni folder zostaje w stanie z ostatniego zapisu.
- „Gra” → „Eksportuj .xex…” zapisuje gotową grę we wskazanym miejscu.
- F5 zapisuje grę i uruchamia ją od otwartej lokacji, a ze strony „Ekran tytułowy” od tego ekranu. Każdy następny zapis odświeża podgląd.

![Ekran tytułowy](docs/images/tytul.png)

![Edytor reguł](docs/images/reguly.png)

![Edytor dialogów](docs/images/dialog.png)

![Strona „Pamięć”](docs/images/pamiec.png)

### Zasady obrazu lokacji

Obraz lokacji ma 40 znaków szerokości i 18 wierszy wysokości. Składa się z pasów ułożonych od góry do dołu: od jednego do czterech, każdy na całą szerokość i co najmniej 2 wiersze wysoki, razem dokładnie 18 wierszy. Na przykład niebo może mieć 7 wierszy, las 7, a droga 4.

![Lokacja z trzech pasów](docs/images/pasy.png)

Każdy pas ma jeden zestaw 128 znaków i własne cztery kolory: tło i kolory od 1 do 3. Kolor 4 jest wspólny dla całej lokacji, bo ma go też kursor. Kolor tła pasa widać również na ramce po bokach ekranu.

Na pasach leżą mniejsze prefaby, czyli prostokąty ze znaków jednego zestawu. Nie mają własnych kolorów, tylko biorą je z pasa. Prefab może leżeć na każdym pasie, który używa jego zestawu, a także na kilku sąsiednich, jeśli wszystkie go używają.

Ten sam pas może być w wielu lokacjach; zmiana jego znaków albo kolorów zmienia je wszystkie. Nowa lokacja dostaje własne, puste pasy, o takich wysokościach i kolorach jak w otwartej lokacji. Trzeci i czwarty zestaw znaków w jednej lokacji zajmują po 1 KB pamięci gry.

Gry z wersji 1.11 i starszych otwierają się bez zmian w wyglądzie. Przy pierwszym zapisie program zamienia ich dwie połowy obrazu na pasy. Starsze wersje programu takiej gry już nie otworzą, więc jeśli są potrzebne, zrób wcześniej kopię folderu gry.

### Czy grę da się ukończyć?

Edytor sam przegląda wszystko, co może zrobić gracz, i pokazuje wynik na liście problemów oraz na stronie „Gra” → „Sprawdzenie gry”: przejście gry krok po kroku i ruchy, po których jest już za późno. To samo robi polecenie `aas check`.

Sprawdzanie zna reguły gry i wie, że bohater nie przejdzie między strefami ruchu, które się nie łączą. Gdy wiele zagadek można rozwiązywać w dowolnej kolejności, wynik bywa niepełny i program to pisze.

### Gdzie co jest

Wszystko o grze jest w pliku `project.yaml` w jej folderze; ścieżkę folderu pokazuje strona „Gra” → „Ustawienia”. Są tam ustawienia, przedmioty, teksty i lista zasobów ze ścieżkami względem tego folderu:

```yaml
resources:
  font: font.fnt
  title_screen: title_screen.json
  title_music: title_music.dsl
  charsets:
    wieza_dol: charsets/wieza_dol.fnt
  rooms:
    wieza: rooms/wieza.json
```

- Gra składa się tylko z plików z tej listy. Edytor dopisuje do niej to, co się w nim dodaje. Plik skopiowany do folderu ręcznie trzeba dodać w menu „Projekt” albo dopisać do listy.
- Plik można przenieść w inne miejsce folderu gry i poprawić jego ścieżkę. Ścieżki mają znaki `/` i nie mogą wychodzić poza folder.
- Edytor zapisuje `project.yaml` od nowa, więc własne komentarze w tym pliku znikną.
- Gra z wersji 1.4 lub starszej otwiera się tak jak dotąd. Przy najbliższym zapisie w edytorze `project.json`, `items.json` i `texts.json` zamieniają się w `project.yaml`. Starszy program już takiej gry nie otworzy.

Ustawienia programu, w tym lista ostatnich gier, są w `~/.atari_adventure_studio`; w Windows to folder użytkownika, na przykład `C:\Users\Ala\.atari_adventure_studio`.

## Podgląd

![Okno podglądu](docs/images/podglad.png)

- Strzałki lub WSAD to joystick, a spacja lub Enter to przycisk.
- Można też grać myszą: wskazuje się i klika wprost na obrazie, także odpowiedzi w rozmowie. To ułatwienie samego podglądu; na Atari gra się joystickiem.
- Przycisk „Dźwięk” (M) wycisza grę.
- Po zapisaniu pliku projektu gra wczytuje się od nowa w tej samej lokacji, z tymi samymi flagami, zmiennymi i przedmiotami. Błąd w pliku nie przerywa gry.
- Panel „Stan gry” pokazuje stan i pozwala go zmienić. Obiekty w lokacji i ekwipunek na ekranie gry uwzględnią zmianę po „Wczytaj ze stanem” (F6).

## Polecenia w terminalu

Pakiet instaluje też polecenie `aas`, przydatne w skryptach:

| Polecenie | Co robi |
| --- | --- |
| `aas build GRA` | tworzy `GRA/build/GRA.xex` i wypisuje raport pamięci |
| `aas check GRA` | sprawdza, czy grę da się ukończyć, i wypisuje przejście |
| `aas preview GRA` | otwiera sam podgląd; `--room LOKACJA` zaczyna w podanej lokacji |
| `aas edit GRA` | otwiera edytor; bez katalogu pokazuje listę gier |

`GRA` to katalog gry. Lokacje, które nie mieszczą się w zwykłej pamięci, trafiają pod ROM systemu ($C000–$CFFF i $D800–$FFF9). Loader, który sam tam mieszka, na przykład SpartaDOS X, może nie wczytać tak dużej gry. Mniejsze gry tej pamięci nie używają.

## Praca nad programem

Potrzebne są Linux (także WSL), Python 3.11 lub nowszy, `git`, `gcc`, `make`, `autoconf`, `automake` i Free Pascal (`fp-compiler`).

```bash
tools/build_mads.sh             # asembler MADS, trafia do .tools/
tools/build_libatari800.sh      # emulator, trafia do .tools/
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/atari-adventure-studio
.venv/bin/pytest -n auto
```

Testy uruchamiają grę w emulatorze i sterują nią joystickiem. `tests/test_wieza.py` i `tests/test_zamek.py` przechodzą całe przykładowe gry w PAL i NTSC.

GitHub Actions ([ci.yml](.github/workflows/ci.yml)) przy każdym pull requeście buduje pakiety i uruchamia testy na Linuksie i Windows. **Nowe wydanie** robi się przez zmianę numeru `version` w `pyproject.toml`: gdy trafi na `main` i testy przejdą, pakiety same pojawią się w wydaniach. Pliki dla Windows składają na Linuksie `tools/build_windows_tools.sh` i `tools/package_windows.sh`.

| Katalog | Zawartość |
| --- | --- |
| `src/adventure_studio/` | Model gry, kompilator, analiza, edytor i podgląd |
| `engine/` | Silnik gry w asemblerze 6502 |
| `examples/wieza/` | Przykład z 3 lokacjami; grafikę rysuje `tools/draw_wieza.py` |
| `examples/zamek/` | Przykład z 15 lokacjami, dialogami i dźwiękami; grafikę rysuje `tools/draw_zamek.py` |
| `templates/nowa_gra/` | Wzór nowej gry; tworzy go `tools/draw_template.py` |
| `tools/` | Budowanie narzędzi, pakietów i czcionki |

Budowę programu i silnika opisuje [specyfikacja](docs/superpowers/specs/2026-12-24-atari-adventure-studio-design.md), a kolejne etapy prac [plany](docs/superpowers/plans/).

## Licencja

GNU GPL v3, zobacz [LICENSE](LICENSE). Podgląd korzysta z emulatora [Atari800](https://github.com/atari800/atari800) (GPL v2 lub nowsza), a grę składa [MADS](https://github.com/tebe6502/mad-assembler) (MIT).
