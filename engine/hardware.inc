; OS shadows and vectors
RTCLOK  = $14
ATRACT  = $4D
VDSLST  = $200
VVBLKD  = $224
XITVBV  = $E462
SDMCTL  = $22F
COLDST  = $244
SDLSTL  = $230
GPRIOR  = $26F
STICK0  = $278
STRIG0  = $284
PCOLR0  = $2C0
COLOR0  = $2C4          ; COLPF0..COLPF3, then the background in COLOR4
COLOR4  = $2C8
CHBAS   = $2F4

; GTIA, PIA, ANTIC
HPOSP0  = $D000
HPOSM0  = $D004
SIZEP0  = $D008
SIZEM   = $D00C
COLPF0  = $D016
COLPF1  = $D017
COLPF2  = $D018
COLBK   = $D01A
PAL     = $D014          ; read: bits 1-3 are 0 in PAL
GRACTL  = $D01D
PORTB   = $D301
AUDF1   = $D200
AUDC1   = $D201
AUDCTL  = $D208
SKCTL   = $D20F
PMBASE  = $D407
CHBASE  = $D409
WSYNC   = $D40A
VCOUNT  = $D40B
NMIEN   = $D40E

; Player/missile memory, single-line resolution
PMG      = $A000
MISSILES = PMG+$300
PLAYER0  = PMG+$400
PLAYER1  = PMG+$500
PLAYER2  = PMG+$600
PLAYER3  = PMG+$700

DLIST   = SCREEN+960    ; the 64 bytes left in the screen's kilobyte
