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

- [ ] Gra się wczytuje i pokazuje ekran tytułowy: białe litery na czarnym tle. Przycisk zaczyna wstęp.
- [ ] Na ekranie tytułowym gra muzyka i po końcu melodii zaczyna się od nowa. Przycisk ją ucisza, a po powrocie do ekranu tytułowego gra znowu.
- [ ] Obraz stoi nieruchomo, a panel z czasownikami nie miga i nie wchodzi na obraz lokacji.
- [ ] Kursor porusza się płynnie, a krótkie wychylenie joysticka przeskakuje do najbliższego celu.
- [ ] Bohater chodzi w obie strony, a postacie (strażnik na moście, kucharka, koza) są całe i mają dobre kolory.
- [ ] Podniesienie listu na pierwszym ekranie daje krótki dźwięk, a sznur w kaplicy bije jak dzwon. Dźwięk nie zostaje po zmianie lokacji.
- [ ] Zmiana lokacji trwa ułamek sekundy, a ekran w tym czasie jest tylko czarny.
- [ ] Polskie litery w tekstach są czytelne.
- [ ] Grę da się przejść do końca, a po zakończeniu przycisk wraca do ekranu tytułowego.
- [ ] Klawisz Reset zaczyna grę od nowa albo ponownie uruchamia komputer, a nie zostawia śmieci na ekranie.

Potem `zamek-pod-rom.xex`:

- [ ] Gra się wczytuje.
- [ ] Wszystkie lokacje po drodze wyglądają dobrze (najwięcej ryzyka jest właśnie tu).
- [ ] Grę da się przejść do końca.

## Najkrótsza droga przez grę

1. `droga`: Podnieś – List; Idź – Do zamku
2. `most`: Użyj List – Strażnik; Idź – Brama
3. `dziedziniec`: Idź – Drzwi wieży
4. `sala`: Idź – Biblioteka
5. `biblioteka`: Pociągnij – Regał; Idź – Regał
6. `pracownia`: Mów – Alchemik (odpowiedzi: 1, 1); Idź – Biblioteka
7. `biblioteka`: Idź – Sala
8. `sala`: Idź – Dziedziniec
9. `dziedziniec`: Idź – Kuchnia
10. `kuchnia`: Mów – Kucharka (odpowiedzi: 1, 1); Użyj Kluczyk – Spiżarnia; Idź – Spiżarnia
11. `spizarnia`: Podnieś – Ser; Podnieś – Świeca; Idź – Kuchnia
12. `kuchnia`: Idź – Dziedziniec
13. `dziedziniec`: Idź – Stajnia
14. `stajnia`: Użyj Ser – Koza; Podnieś – Hak; Idź – Dziedziniec
15. `dziedziniec`: Użyj Hak – Studnia; Idź – Drzwi wieży
16. `sala`: Idź – Kaplica
17. `kaplica`: Pociągnij – Sznur; Pociągnij – Sznur; Pociągnij – Sznur; Użyj Świeca – Ołtarz; Użyj – Posąg; Idź – Sala
18. `sala`: Idź – Biblioteka
19. `biblioteka`: Idź – Regał
20. `pracownia`: Użyj Pierścień – Alchemik; Idź – Biblioteka
21. `biblioteka`: Idź – Sala
22. `sala`: Użyj Klucz – Loch; Idź – Loch
23. `lochy`: Idź – Cela
24. `cela`: Użyj Mikstura – Duch; Mów – Duch (odpowiedzi: 1, 1); Idź – Lochy
25. `lochy`: Mów – Wrota (odpowiedzi: 3); Idź – Wrota
26. `skarbiec`: Podnieś – Korona; Idź – Lochy
27. `lochy`: Idź – Sala
28. `sala`: Idź – Komnata
29. `sypialnia`: Popchnij – Szafa; Idź – Szafa
30. `wieza`: Użyj Korona – Królowa

## Gdy coś nie działa

Przydadzą się: model komputera i ilość pamięci, PAL czy NTSC, sposób wczytania, lokacja i ostatni ruch oraz zdjęcie ekranu.
