# Specyfikacja 2.0: Atari Adventure Studio

24 grudnia 2026

Atari Adventure Studio to edytor w Pythonie, w którym powstaje przygodówka point-and-click dla Atari 65XE/800XL. Wynikiem jest jeden plik `.xex` z grą na 10–22 lokacje.

## Zakres wersji 1.0

- **Komputer docelowy:** Atari z 64 KB pamięci, PAL i NTSC, sterowanie joystickiem.
- **Gra:** do 22 lokacji, bohater chodzący w lewo i prawo, przedmioty, reguły i dialogi po polsku.
- **Podgląd:** prawdziwy `.xex` w emulatorze wbudowanym w edytor. Nie ma osobnego silnika w Pythonie.
- **Poza wersją 1.0:** 130XE (128 KB), kartridż, dyskietka `.atr`, przewijanie ekranu, mysz.

Obsługa 130XE i kartridża jest możliwa później bez przebudowy silnika. Lokacje są niezależnymi blokami, a silnik pobiera je przez jedną procedurę `load_room`. Projekt ma pole `target`, na razie z jedną wartością `xl64`.

## Architektura

Edytor i narzędzia wiersza poleceń korzystają z tego samego modelu danych i tego samego buildera. Każdą grę można więc zbudować i przetestować bez okna edytora.

| Część | Technologia | Zadanie |
| --- | --- | --- |
| Model danych | Python, Pydantic | Wczytuje projekt, sprawdza format i odwołania między plikami |
| Builder | Python i MADS | Pakuje dane, wywołuje asembler, tworzy `.xex` i raport pamięci |
| Silnik gry | MADS, 6502 | Stały program, do którego builder dołącza dane |
| Podgląd | libatari800 | Uruchamia `.xex`, przekazuje joystick, odczytuje pamięć gry |
| Edytor | PySide6 | Ekrany, obiekty, sprite’y, reguły i dialogi |
| Analizator | Python | Sprawdza, czy grę da się ukończyć |

Analizator zna tylko reguły gry, bez grafiki i ruchu. Testy porównują go z prawdziwym silnikiem na tych samych przejściach gry.

Zasoby są pakowane w formacie ZX0 v1. Builder po spakowaniu od razu rozpakowuje dane i porównuje je z oryginałem.

**Licencja:** libatari800 jest na GPL v2, więc narzędzie publikowane razem z nią powinno mieć zgodną licencję.

## Ekran

| Strefa | Tryb | Rozmiar | Zestaw znaków |
| --- | --- | --- | --- |
| Gra, od 1 do 4 pasów | ANTIC 4 | 40 × 18 razem | Po jednym na pas, 128 znaków |
| Panel | ANTIC 2 | 40 × 6 | Czcionka z polskimi literami |

Przerwania DLI zmieniają zestaw znaków, kolor tła i kolory 1–3 na granicach pasów (od wersji 1.12; wcześniej były dwie połowy po 9 wierszy i wspólne kolory). `COLPF3` jest wspólny dla lokacji, bo to także kolor kursora. Pas ma co najmniej 2 wiersze. Prefab można położyć tylko na pasach, które używają jego zestawu. ANTIC 5 i panel w ANTIC 4 nie wchodzą do wersji 1.0.

Panel ma wiersz statusu, dwa wiersze z dziesięcioma czasownikami i trzy wiersze ekwipunku. Pięć kolumn czasowników ma szerokość dopasowaną do nazw, które razem z odstępami muszą się zmieścić w 38 znakach. Podczas rozmowy całe sześć wierszy zajmują wypowiedź i odpowiedzi: najwyżej 2 wiersze wypowiedzi i 4 odpowiedzi po 38 znaków. Dłuższa wypowiedź jest dzielona na strony.

## Sprite’y

| Element | Sprzęt | Kolory |
| --- | --- | --- |
| Bohater | Gracze P0 i P1 nałożeni na siebie | 3 |
| NPC | P2 i P3: dwie postacie po 1 kolorze albo jedna z 3 kolorami | 1 lub 3 |
| Kursor | Cztery pociski jako piąty gracz | 1, wspólny z `COLPF3` |

Edytor ostrzega, gdy lokacja używa `COLPF3` w tle, bo to także kolor kursora. W wersji 1.0 postacie są zawsze przed tłem. Nieruchomych NPC można zbudować z kafli i nie zużywają wtedy sprite’ów.

## Import ze Sprite Editora

Przykładowy `project.sprite.json` (wersja 1, 10 animacji, 31 klatek po 8 × 24 piksele) wczytuje się bez zmian. Animacja `walk-right` została zaimportowana do programu testowego i działa jako bohater w emulatorze.

*Image: Bohater ze Sprite Editora w testowej lokacji, po lewej stronie, w emulatorze Atari 800XL*

| Pole w pliku | Znaczenie na Atari |
| --- | --- |
| Piksel `0` | Przezroczysty |
| Piksel `1` | Pierwszy gracz, kolor `color` |
| Piksel `2` | Drugi gracz, kolor `color2` |
| Piksel `3` | Obaj gracze, kolor `color` OR `color2` (w przykładzie 246 i 250 dają 254) |
| `frame_duration` | Czas klatki w ramkach obrazu |
| `loop` | Czy animacja się powtarza |
| `description` | Nazwa, po której projekt odwołuje się do animacji |

Bohater wymaga animacji `walk-right`. Animacja `walk-left` jest opcjonalna: silnik może odbić klatki sam, a w przykładowym pliku lewe klatki są dokładnym odbiciem prawych. Postać stojąca używa pierwszej klatki chodu, jeśli nie wskazano innej.

Klatka w 3 kolorach zajmuje 48 bajtów, a cały chód 240 bajtów. Do gry trafiają tylko animacje, których projekt używa.

## Pamięć

Na spakowane lokacje zostaje około 36 KB: 22 KB w zwykłej pamięci i 14 KB pod ROM-em systemu. Przy 22 lokacjach daje to średnio 1,6 KB na lokację, a przy 15 lokacjach 2,4 KB.

| Adresy (hex) | Rozmiar | Zawartość |
| --- | --- | --- |
| `2000–3FFF` | 8 KB | Silnik |
| `4000–9FFF` | 24 KB | Czcionka, animacje i wspólne teksty (ok. 2 KB) oraz lokacje; gdy jakaś lokacja ma trzy lub cztery zestawy znaków, trzeci jest w `9C00–9FFF`, a czwarty w `9800–9BFF` |
| `A000–A7FF` | 2 KB | Pamięć sprite’ów, w wolnym początku stan gry |
| `A800–AFFF` | 2 KB | Pierwszy i drugi zestaw znaków lokacji |
| `B000–B3FF` | 1 KB | Czcionka panelu |
| `B400–B7FF` | 1 KB | Ekran i Display List |
| `B800–BFFF` | 2 KB | Rozpakowane teksty i skrypty bieżącej lokacji |
| `C000–CFFF`, `D800–FFFF` | 14 KB | Lokacje pod ROM-em |

Podczas zmiany lokacji ekran jest wygaszony, więc silnik może na chwilę wyłączyć ROM i przerwania. W próbie rozpakowanie samej grafiki trwało 6–9 ramek.

Każda lokacja to dwa bloki: grafika oraz teksty ze skryptami. Drugi blok po rozpakowaniu nie może przekroczyć 2 KB. Builder przerywa pracę i wskazuje lokację, gdy limit jest przekroczony.

## Stan gry

Stan gry zajmuje mniej niż 200 bajtów i w całości określa wygląd lokacji.

| Element | Limit | Rozmiar |
| --- | --- | --- |
| Flagi | 256 | 32 B |
| Zmienne liczbowe 0–255 | 64 | 64 B |
| Położenie przedmiotów (lokacja, ekwipunek, nigdzie) | 64 | 64 B |
| Bieżąca lokacja i pozycja bohatera |  | 4 B |

## Obiekty ze stanami

Obiekt ma listę stanów, a każdy stan ma warunek i prefab. Silnik rysuje pierwszy stan, którego warunek jest spełniony, przy wejściu do lokacji i po każdej zmianie stanu gry. Otwarte drzwi pozostają więc otwarte po powrocie.

Stan „niewidoczny” odtwarza tło pod obiektem. Potrzebne kafle przygotowuje builder.

## Ruch bohatera

- Lokacja ma do 8 prostokątnych stref ruchu. Bohater przechodzi między strefami, które się stykają.
- Trasy między strefami oblicza builder, a silnik tylko odczytuje gotową tabelę.
- Każdy hotspot ma punkt dojścia i kierunek, w którym bohater ma się ustawić.
- Kliknięcie prowadzi bohatera do punktu dojścia, a potem uruchamia regułę. „Patrz” działa bez podchodzenia.

## Sterowanie

Joystick płynnie przesuwa kursor. Krótkie wychylenie przenosi go do najbliższego hotspotu lub polecenia w tym kierunku. Przycisk wybiera, a nazwa wskazanego obiektu pojawia się w wierszu statusu.

## Reguły

Reguła ma postać: czasownik, opcjonalny przedmiot, warunki i lista akcji. Silnik sprawdza reguły od góry i wykonuje pierwszą pasującą. Gdy żadna nie pasuje, wyświetla domyślną odpowiedź dla tego czasownika.

Czasownik „Idź” jest wybrany na początku i po każdym wykonanym poleceniu. Gdy żadna jego reguła nie pasuje, bohater tylko podchodzi. Do przejść między lokacjami służy „Idź”, a do rozmów „Mów”. Kliknięcie przedmiotu z ekwipunku przy „Idź” wybiera „Użyj”. Gra z ośmioma czasownikami, zapisana przez starszą wersję, dostaje „Idź” i „Mów” przy wczytaniu.

Lokacja może też mieć skrypty wejścia i wyjścia.

| Grupa | Polecenia |
| --- | --- |
| Warunki | flaga ustawiona lub nie, zmienna równa lub większa, przedmiot w ekwipunku |
| Stan | ustaw flagę, wyczyść flagę, ustaw zmienną, dodaj do zmiennej, przenieś przedmiot |
| Pokazanie | powiedz tekst, idź do punktu, odtwórz animację, czekaj |
| Przebieg | skocz, zacznij dialog, zmień lokację, zakończ skrypt, zakończ grę |

Każde polecenie ma jednobajtowy kod i argumenty o stałej długości. Tabela kodów jest w jednym pliku, z którego powstają stałe dla MADS i dla Pythona.

## Dialogi

Dialog to graf węzłów należący do lokacji. Węzeł ma wypowiedź i do 4 widocznych odpowiedzi. Odpowiedź może mieć warunki, akcje i następny węzeł. Dialogi używają tych samych poleceń co reguły.

## Pliki projektu

```text
moja_gra/
├── project.json      # wersja formatu, target, czasowniki, flagi, zmienne, lokacja startowa
├── items.json        # przedmioty
├── texts.json        # wspólne teksty i odpowiedzi domyślne
├── charsets/         # zestawy znaków, 1 KB każdy
├── prefabs/          # obiekty z kafli
├── sprites/          # pliki *.sprite.json bez zmian
├── rooms/            # po jednym pliku na lokację: mapa, obiekty, hotspoty, strefy, reguły
├── dialogs/          # po jednym pliku na dialog
└── build/            # wynik, poza Gitem
```

Pliki odwołują się do siebie nazwami, na przykład `klucz_wieza`. Numery nadaje dopiero builder.

## Edytor

1. **Ekrany:** układanie prefabów, kolory, hotspoty, strefy ruchu i punkty dojścia.
2. **Prefaby:** składanie obiektów ze znaków.
3. **Sprite’y:** import, podgląd animacji i przypisanie do postaci.
4. **Reguły i dialogi:** formularze oraz graf rozmowy.
5. **Podgląd:** uruchomienie od początku lub od wybranej lokacji, z podglądem flag, zmiennych i ekwipunku.
6. **Eksport:** `.xex` i raport pamięci z podziałem na lokacje.

## Walidator

| Błąd, który blokuje eksport | Ostrzeżenie |
| --- | --- |
| Ponad 128 znaków w zestawie | Lokacja używa koloru kursora w tle |
| Zbyt wiele sprite’ów w lokacji | Przedmiot bez zastosowania |
| Lokacja lub cała gra nie mieści się w pamięci | Lokacja, do której nie da się dojść |
| Odwołanie do nieistniejącej nazwy | Stan gry, z którego nie da się jej ukończyć |
| Tekst zawiera znak spoza czcionki | Hotspot bez punktu dojścia w strefie ruchu |

Sprawdzanie ukończenia gry ma limit czasu. Po jego przekroczeniu raport mówi, że wynik jest niepełny.

## Etapy

1. **Grywalny wycinek.** Format plików, builder i silnik. Gotowe, gdy gra zapisana ręcznie w JSON ma 3 lokacje, 2 przedmioty, 1 dialog i zagadkę, a automatyczny test przechodzi ją w emulatorze od startu do końca.
2. **Podgląd.** Okno z emulatorem, joystick z klawiatury i podgląd stanu. Gotowe, gdy działa w systemach Windows i Linux.
3. **Edytor ekranów.** Prefaby, lokacje, hotspoty, strefy i import sprite’ów. Gotowe, gdy lokacje z etapu 1 da się odtworzyć bez ręcznej edycji JSON.
4. **Edytor logiki.** Reguły, dialogi, przedmioty i analizator. Gotowe, gdy całą grę z etapu 1 da się zrobić w edytorze.
5. **Wersja 1.0.** Lokacje pod ROM-em, dźwięki i gra testowa na co najmniej 15 lokacji, sprawdzona na prawdziwym Atari.

Po wersji 1.0: muzyka, zapis gry, `.atr`, 130XE i kartridż.

## Rozważone podejścia do podglądu

| Podejście | Zaleta | Wada | Decyzja |
| --- | --- | --- | --- |
| Emulator wbudowany w edytor | Zgodny z Atari, jeden silnik | Biblioteka na GPL, osobna kompilacja dla każdego systemu | Wybrane 24 grudnia 2026 |
| Osobny silnik w Pythonie | Bez emulatora | Podwójna praca i ryzyko różnic | Odrzucone |

## Do potwierdzenia

- **Kolory sprite’ów:** przypisanie pikseli `1`, `2` i `3` do `color`, `color2` i ich połączenia to odczyt z przykładu, podobnie jak znaczenie `color_mode: 4`. Do potwierdzenia ze Sprite Editorem.
- **libatari800 w systemie Windows:** próba była tylko w systemie Linux. Kompilację dla Windows trzeba sprawdzić na początku etapu 2.
- **MADS:** próba używała asemblera ca65. Etap 1 zaczyna się od przeniesienia jej do MADS.
