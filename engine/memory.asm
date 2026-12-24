; The memory under the system ROM: $C000-$CFFF and $D800-$FFF9.
; While the ROM is off nothing may interrupt, because the vectors are missing too.

.proc rom_off
        sei
        lda #0
        sta NMIEN
        lda PORTB
        and #%11111110
        sta PORTB
        rts
.endp

.proc rom_on                    ; A = NMIEN
        pha
        lda PORTB
        ora #%00000001
        sta PORTB
        pla
        sta NMIEN
        cli
        rts
.endp

; These run while the game is being loaded.
.proc hide_high
        mwa #ROM_HIGH_START dst
        mwa #ROM_HIGH_SIZE length
        jmp hide
.endp

.proc hide_low
        mwa #ROM_LOW_START dst
        mwa #ROM_LOW_SIZE length
.endp                           ; falls through

.proc hide
        mwa #DATA src
        jsr rom_off
@       jsr read_byte
        sta (dst),y             ; Y = 0
        jsr unzx0.next_dst
        bne @-
        lda #$40                ; the loader needs the vertical blank only
        jmp rom_on
.endp
