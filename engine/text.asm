; Texts and the control panel.

TEXT_PAGE    = $fd
TEXT_NEWLINE = $fe              ; codes from TEXT_PAGE up end a line
FIELD_WIDTH  = 10
LINE_END     = 39               ; column 39 stays empty

.zpvar text_src .word

slot_count  dta 0
slots       :12 dta 0           ; item shown in each inventory slot
shown       :4 dta $80          ; what the status line was drawn for

; A = text number -> text_src.
.proc find_text
        asl
        bcc local
        lsr
        tax
        lda SHARED_LO,x
        sta text_src
        lda SHARED_HI,x
        sta text_src+1
        rts
local   pha
        lda ROOM_BLOCK+ROOM_TEXTS
        sta text_src
        lda ROOM_BLOCK+ROOM_TEXTS+1
        clc
        adc #>ROOM_BLOCK
        sta text_src+1
        pla
        tay
        lda (text_src),y
        pha
        iny
        lda (text_src),y
        clc
        adc #>ROOM_BLOCK
        sta text_src+1
        pla
        sta text_src
        rts
.endp

; Clears panel rows from X (0-6) to the end.
.proc clear_panel
        lda row_lo+18,x
        sta dst
        lda row_hi+18,x
        sta dst+1
        lda #0
        ldy #39
@       sta (dst),y
        dey
        bpl @-
        inx
        cpx #7
        bne clear_panel
        rts
.endp

; Prints a line of text_src in panel row X from column Y; stops at a control
; code or at the right edge. -> Y = next column, A = the code that ended it.
.proc print_line
        lda row_lo+18,x
        sta dst
        lda row_hi+18,x
        sta dst+1
        sty column
next    ldy #0
        lda (text_src),y
        cmp #TEXT_PAGE
        bcs done
        ldy column
        cpy #LINE_END
        bcs done
        sta (dst),y
        inc column
        inw text_src
        jmp next
done    ldy column
        rts
.endp

; Verbs, inventory and the status line.
.proc draw_panel
        ldx #0
        jsr clear_panel
        ldx #[VERB_COUNT-1]*FIELD_WIDTH ; verb labels
        ldy #VERB_COUNT-1
verbs   stx tmp
        sty index
        lda verb_lo,y
        sta dst
        lda verb_hi,y
        sta dst+1
        lda #0
        cpy VERB
        sne:lda #$80
        sta force
        ldy #0
@       lda VERB_LABELS,x
        ora force
        sta (dst),y
        inx
        iny
        cpy #FIELD_WIDTH-1
        bne @-
        lda tmp
        sec
        sbc #FIELD_WIDTH
        tax
        ldy index
        dey
        bpl verbs

        ldx #0                  ; carried items, in item order
        stx slot_count
        stx index
items   ldx index
        cpx #ITEM_COUNT
        beq status
        lda ITEMS,x
        cmp #INVENTORY
        bne skip
        txa
        ldy slot_count
        sta slots,y
        txa
        clc
        adc #ITEM_NAMES
        jsr find_text
        lda slot_count
        and #3
        tax
        ldy field_column,x
        lda slot_count
        lsr
        lsr
        clc
        adc #4
        tax
        jsr print_line
        inc slot_count
skip    inc index
        bne items

status  lda #$80                ; no state looks like this: force a redraw
        sta shown+2
        rts

field_column dta 1,11,21,31
verb_lo      :VERB_COUNT dta l(SCREEN+(19+#/4)*40+1+(#&3)*FIELD_WIDTH)
verb_hi      :VERB_COUNT dta h(SCREEN+(19+#/4)*40+1+(#&3)*FIELD_WIDTH)
.endp

; "verb held-item thing-under-the-cursor", redrawn only when it changes.
.proc update_status
        lda HOVER
        cmp shown
        bne redraw
        lda panel_hover
        cmp shown+1
        bne redraw
        lda VERB
        cmp shown+2
        bne redraw
        lda HELD
        cmp shown+3
        bne redraw
        rts
redraw  lda HOVER
        sta shown
        lda panel_hover
        sta shown+1
        lda VERB
        sta shown+2
        lda HELD
        sta shown+3
        ldy #39
        lda #0
@       sta PANEL,y
        dey
        bpl @-

        lda VERB                ; labels are padded with spaces to the field
        asl
        asl
        adc VERB
        asl
        tax
        ldy #0
        sty column
@       lda VERB_LABELS,x
        beq @+
        sty column              ; last character that is not a space
        sta PANEL+1,y
@       inx
        iny
        cpy #FIELD_WIDTH
        bne @-1
        lda column
        clc
        adc #3                  ; margin, the character itself and a space
        tay

        lda HELD
        cmp #NONE
        beq @+
        jsr item_name
@       lda HOVER
        cmp #NONE
        beq panel
        sty column
        jsr hotspot_ptr
        ldy #7
        lda (ptr),y
        jsr find_text
        ldy column
        ldx #0
        jmp print_line
panel   ldx panel_hover
        cpx #NONE
        beq done
        cpx #FIRST_SLOT
        bcc done
        lda slots-FIRST_SLOT,x
        cmp HELD
        beq done
item_name                       ; A = item, Y = column -> Y after a space
        sty column
        clc
        adc #ITEM_NAMES
        jsr find_text
        ldy column
        ldx #0
        jsr print_line
        iny
done    rts
.endp

; Shows text A page by page and waits for the button after each page.
.proc say
        ldx #MODE_TEXT
        jsr say_in_mode
        jmp draw_panel
.endp

.proc say_in_mode               ; X = MODE while the text is shown
        sta TEXT_ID
        lda MODE
        pha
        txa
        pha
        lda TEXT_ID
        jsr find_text
page    ldx #0
        jsr clear_panel
        ldx #0
        jsr print_page
        sta last
        pla
        sta MODE
        pha
        jsr wait_click
        lda last
        cmp #TEXT_PAGE
        beq page
        pla
        pla
        sta MODE
        rts
last    dta 0
.endp

; Prints a page of text_src from panel row X -> A = TEXT_PAGE when more follows.
.proc print_page
        stx line
@       ldx line
        ldy #1
        jsr print_line
        inw text_src
        inc line
        cmp #TEXT_NEWLINE
        beq @-
        rts
line    dta 0
.endp

.proc wait_click
        lda #0
        sta clicked
@       jsr tick
        lda clicked
        beq @-
        lda #0
        sta clicked
        rts
.endp
