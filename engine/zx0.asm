; ZX0 v1 decompressor: src -> dst.

.proc unzx0
        lda #$80
        sta bits
        lda #1
        sta offset
        lda #0
        sta offset+1

literals
        jsr read_number
@       jsr read_byte
        ldy #0
        sta (dst),y
        jsr next_dst
        bne @-
        jsr read_bit
        bcs new_offset
        jsr read_number         ; copy from the last offset
        jsr copy
        jsr read_bit
        bcc literals

new_offset
        jsr read_number
        lda length+1
        bne done                ; 256 marks the end
        lda length              ; offset = high * 128 - (byte >> 1)
        lsr
        sta offset+1
        lda #0
        ror
        sta offset
        jsr read_byte
        lsr                     ; C = first bit of the length
        sta copyptr
        php
        sec
        lda offset
        sbc copyptr
        sta offset
        scs:dec offset+1
        lda #1
        sta length
        lda #0
        sta length+1
        plp
        jsr read_number.enter
        inw length
        jsr copy
        jsr read_bit
        bcs new_offset
        jmp literals
done    rts

copy    sec
        lda dst
        sbc offset
        sta copyptr
        lda dst+1
        sbc offset+1
        sta copyptr+1
@       ldy #0
        lda (copyptr),y
        sta (dst),y
        inw copyptr
        jsr next_dst
        bne @-
        rts

; Advances dst and counts length down; Z = finished.
next_dst
        inw dst
        lda length
        bne @+
        dec length+1
@       dec length
        lda length
        ora length+1
        rts
.endp

; Interlaced Elias gamma number -> length.
.proc read_number
        lda #1
        sta length
        lda #0
        sta length+1
next    jsr read_bit
enter   bcs done
        jsr read_bit
        rol length
        rol length+1
        jmp next
done    rts
.endp

.proc read_bit                  ; -> C
        asl bits
        bne done
        jsr read_byte           ; keeps C, the end marker
        rol
        sta bits
done    rts
.endp

.proc read_byte                 ; -> A, keeps C
        ldy #0
        lda (src),y
        inw src
        rts
.endp
