; Marks $0600, then mirrors the joystick shadows to $0601/$0602.
        org $2000
start   lda #$2a
        sta $0600
loop    lda $0278
        sta $0601
        lda $0284
        sta $0602
        jmp loop
        run start
