# Próba na prawdziwym Atari

Emulator sprawdza prawie wszystko, ale nie zastąpi sprzętu. Próba trwa około pół godziny.

## Pliki

| Plik | Co sprawdza |
| --- | --- |
| `zamek.xex` | zwykłą grę: wszystkie lokacje leżą w zwykłej pamięci |
| `zamek-pod-rom.xex` | tę samą grę, ale z lokacjami także w pamięci pod ROM-em, z której korzystają duże gry |

Oba pliki powstają z przykładowej gry `examples/zamek`: pierwszy poleceniem `aas build`, drugi poleceniem `aas build --under-rom`.

Potrzebne jest Atari z serii XL lub XE z co najmniej 64 KB pamięci, joystick w pierwszym porcie i urządzenie, które wczyta plik `.xex`, na przykład SIDE, SDrive albo FujiNet. BASIC trzeba wyłączyć (przytrzymaj OPTION przy włączaniu), jeśli nie robi tego sam loader. Plik `zamek-pod-rom.xex` może się nie wczytać spod SpartaDOS X, bo ten system sam mieszka pod ROM-em.

## Do odhaczenia

Najpierw `zamek.xex`:

- [ ] Gra się wczytuje i pokazuje wstęp.
- [ ] Obraz stoi nieruchomo, a panel z czasownikami nie miga i nie wchodzi na obraz lokacji.
- [ ] Kursor porusza się płynnie, a krótkie wychylenie joysticka przeskakuje do najbliższego celu.
- [ ] Bohater chodzi w obie strony, a postacie (strażnik na moście, kucharka, koza) są całe i mają dobre kolory.
- [ ] Podniesienie listu na pierwszym ekranie daje krótki dźwięk, a sznur w kaplicy bije jak dzwon. Dźwięk nie zostaje po zmianie lokacji.
- [ ] Zmiana lokacji trwa ułamek sekundy, a ekran w tym czasie jest tylko czarny.
- [ ] Polskie litery w tekstach są czytelne.
- [ ] Grę da się przejść do końca, a po zakończeniu przycisk zaczyna ją od nowa.
- [ ] Klawisz Reset zaczyna grę od nowa albo ponownie uruchamia komputer, a nie zostawia śmieci na ekranie.

Potem `zamek-pod-rom.xex`:

- [ ] Gra się wczytuje.
- [ ] Wszystkie lokacje po drodze wyglądają dobrze (najwięcej ryzyka jest właśnie tu).
- [ ] Grę da się przejść do końca.

## Najkrótsza droga przez grę

1. `droga`: Podnieś – List; Użyj – Do zamku
2. `most`: Użyj List – Strażnik; Użyj – Brama
3. `dziedziniec`: Użyj – Drzwi wieży
4. `sala`: Użyj – Biblioteka
5. `biblioteka`: Pociągnij – Regał; Użyj – Regał
6. `pracownia`: Użyj – Alchemik (odpowiedzi: 1, 1); Użyj – Biblioteka
7. `biblioteka`: Użyj – Sala
8. `sala`: Użyj – Dziedziniec
9. `dziedziniec`: Użyj – Kuchnia
10. `kuchnia`: Użyj – Kucharka (odpowiedzi: 1, 1); Użyj Kluczyk – Spiżarnia; Użyj – Spiżarnia
11. `spizarnia`: Podnieś – Ser; Podnieś – Świeca; Użyj – Kuchnia
12. `kuchnia`: Użyj – Dziedziniec
13. `dziedziniec`: Użyj – Stajnia
14. `stajnia`: Użyj Ser – Koza; Podnieś – Hak; Użyj – Dziedziniec
15. `dziedziniec`: Użyj Hak – Studnia; Użyj – Drzwi wieży
16. `sala`: Użyj – Kaplica
17. `kaplica`: Pociągnij – Sznur; Pociągnij – Sznur; Pociągnij – Sznur; Użyj Świeca – Ołtarz; Użyj – Posąg; Użyj – Sala
18. `sala`: Użyj – Biblioteka
19. `biblioteka`: Użyj – Regał
20. `pracownia`: Użyj Pierścień – Alchemik; Użyj – Biblioteka
21. `biblioteka`: Użyj – Sala
22. `sala`: Użyj Klucz – Loch; Użyj – Loch
23. `lochy`: Użyj – Cela
24. `cela`: Użyj Mikstura – Duch; Użyj – Duch (odpowiedzi: 1, 1); Użyj – Lochy
25. `lochy`: Użyj – Wrota (odpowiedzi: 3); Użyj – Wrota
26. `skarbiec`: Podnieś – Korona; Użyj – Lochy
27. `lochy`: Użyj – Sala
28. `sala`: Użyj – Komnata
29. `sypialnia`: Popchnij – Szafa; Użyj – Szafa
30. `wieza`: Użyj Korona – Królowa

## Gdy coś nie działa

Przydadzą się: model komputera i ilość pamięci, PAL czy NTSC, sposób wczytania, lokacja i ostatni ruch oraz zdjęcie ekranu.
