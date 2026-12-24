# Atari Adventure Studio

Generator przygodówek point-and-click dla 8-bitowych komputerów Atari (65XE/800XL, 64 KB, PAL i NTSC).

Gotowy jest etap 1: z gry zapisanej w plikach JSON powstaje plik `.xex`. Edytora graficznego jeszcze nie ma.

![Przykładowa gra „Wieża”](docs/images/wieza.png)

- [Specyfikacja](docs/superpowers/specs/2026-12-24-atari-adventure-studio-design.md)
- [Plan etapu 1](docs/superpowers/plans/2026-12-24-etap-1-grywalny-wycinek.md)

## Instalacja

Potrzebne są Linux (także WSL), Python 3.11 lub nowszy, `git`, `gcc`, `make`, `autoconf`, `automake` i Free Pascal (`fp-compiler`).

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

## Sterowanie

Joystick w pierwszym porcie przesuwa kursor. Krótkie wychylenie przeskakuje do najbliższego celu w tym kierunku. Przycisk wybiera czasownik, przedmiot lub cel, a w rozmowie zatwierdza odpowiedź wskazaną joystickiem.

## Testy

```bash
.venv/bin/pytest -n auto
```

Testy uruchamiają grę w emulatorze i sterują nią joystickiem. `tests/test_wieza.py` przechodzi całą przykładową grę w PAL i NTSC.

## Katalogi

| Katalog | Zawartość |
| --- | --- |
| `src/adventure_studio/` | Wczytywanie projektu, kompilator, builder i sterowanie emulatorem |
| `engine/` | Silnik gry w asemblerze 6502 |
| `examples/wieza/` | Przykładowa gra; jej grafikę rysuje `tools/draw_wieza.py` |
| `tools/` | Budowanie narzędzi i czcionki |
