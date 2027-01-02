; Sound effects: one at a time, on POKEY's first channel.

FINISH_FRAMES = 50              ; how long a change of rooms waits for a sound

.zpvar sound_ptr .word

sound_left dta 0                ; frames left of this step; 0 = nothing plays

; Loading from a disk or a tape leaves POKEY set up for the transfer.
.proc init_sound
        lda #0
        sta AUDCTL
        ldx #7
@       sta AUDF1,x
        dex
        bpl @-
        lda #3
        sta SKCTL
        mwa #sound_vbi VVBLKD
        rts
.endp

.proc sound_vbi
        jsr first_band
        lda sound_left
        beq done
        dec sound_left
        bne done
        ldy #2
        lda (sound_ptr),y
        sta sound_left          ; 0 after the last step, which is silent
        dey
        lda (sound_ptr),y
        sta AUDC1
        dey
        lda (sound_ptr),y
        sta AUDF1
        lda sound_ptr
        clc
        adc #3
        sta sound_ptr
        scc:inc sound_ptr+1
done    jmp XITVBV
.endp

.proc play_sound                ; X = sound
        lda #0
        sta sound_left          ; the interrupt keeps off the pointer
        lda SOUND_LO,x
        sta sound_ptr
        lda SOUND_HI,x
        sta sound_ptr+1
        lda #1
        sta sound_left
        rts
.endp

; Waits for the end of the sound, but not long, and leaves silence.
.proc finish_sound
        lda #FINISH_FRAMES
        sta left
@       lda sound_left
        beq silence
        jsr tick
        dec left
        bne @-
silence lda #0
        sta sound_left
        sta AUDC1
        rts
left    dta 0
.endp
