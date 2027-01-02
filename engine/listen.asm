; A program that only plays sounds, for listening to them in the editor.
; The editor writes a sound at LISTEN_SOUND and then 1 at LISTEN_GO.

        icl 'abi.inc'
        icl 'hardware.inc'

LISTEN_GO    = $3000
LISTEN_SOUND = $3001

        org $2000
start   lda #0
        sta LISTEN_GO
        sta SDMCTL
        jsr init_sound
        lda #1
        sta LISTEN_READY
@       lda LISTEN_GO
        beq @-
        lda #0
        sta LISTEN_GO
        tax
        jsr play_sound
        jmp @-

LISTEN_READY dta 0
SOUND_LO dta l(LISTEN_SOUND)
SOUND_HI dta h(LISTEN_SOUND)

tick                            ; only the game needs these two
first_band rts

        icl 'sound.asm'
        run start
