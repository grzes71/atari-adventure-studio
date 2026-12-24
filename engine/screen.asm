; Display list, colours, room loading and room objects.

MAX_OBJECTS = 32

row_lo  :25 dta l(SCREEN+#*40)
row_hi  :25 dta h(SCREEN+#*40)

display_list
        dta $70,$70,$70
        dta $44,a(SCREEN)
        :7 dta $04
        dta $84                 ; row 9: switch to charset B
        :8 dta $04
        dta $84                 ; row 18: switch to the panel
        :7 dta $02              ; one line more than usual: 200 in all
        dta $41,a(DLIST)
display_list_size = *-display_list

loaded_a    dta $ff             ; charset numbers now in memory
loaded_b    dta $ff
object_state :MAX_OBJECTS dta $ff

PANEL_BACK = $92
PANEL_TEXT = $0c

.proc init_screen
        lda #0
        sta SDMCTL
        jsr wait_vbl
        ldx #7
@       sta SIZEP0,x            ; SIZEP0-3, SIZEM, GRAFP0-2
        dex
        bpl @-
        inx                     ; no garbage in the cursor's sprite
        txa
@       sta MISSILES,x
        inx
        bne @-
        ldx #display_list_size-1
@       lda display_list,x
        sta DLIST,x
        dex
        bpl @-
        lda #>PMG
        sta PMBASE
        lda #3
        sta GRACTL
        lda #$31                ; players in front, fifth player, mixed colours
        sta GPRIOR
        mwa #DLIST SDLSTL
        mwa #dli VDSLST
        lda #$c0
        sta NMIEN
        mwa #FONT_PACKED src
        mwa #PANEL_FONT dst
        jmp unzx0
.endp

.proc wait_vbl
        pha
        lda RTCLOK
@       cmp RTCLOK
        beq @-
        pla
        rts
.endp

.proc dli
        pha
        lda VCOUNT
        cmp #70
        bcs panel
        lda #>CHARSET_B
        sta WSYNC
        sta CHBASE
        pla
        rti
panel   lda #>PANEL_FONT
        sta WSYNC
        sta CHBASE
        lda #PANEL_BACK
        sta COLPF2
        sta COLBK
        lda #PANEL_TEXT
        sta COLPF1
        pla
        rti
.endp

; Loads room A: the only place that knows where rooms are stored.
.proc load_room
        pha
        jsr finish_sound
        pla
        sta ROOM
        lda #MODE_LOADING
        sta MODE
        sta SDMCTL
        jsr wait_vbl
        jsr rom_off             ; the room may be there
        ldx ROOM
        lda ROOM_LOGIC_LO,x
        sta src
        lda ROOM_LOGIC_HI,x
        sta src+1
        mwa #ROOM_BLOCK dst
        jsr unzx0
        ldx ROOM
        lda ROOM_MAP_LO,x
        sta src
        lda ROOM_MAP_HI,x
        sta src+1
        mwa #SCREEN dst
        jsr unzx0

        ldx ROOM_BLOCK+ROOM_CHARSET_A
        cpx loaded_a
        beq @+
        stx loaded_a
        lda #>CHARSET_A
        jsr load_charset
@       ldx ROOM_BLOCK+ROOM_CHARSET_B
        cpx loaded_b
        beq @+
        stx loaded_b
        lda #>CHARSET_B
        jsr load_charset
@       lda #$c0
        jsr rom_on
        lda #>CHARSET_A
        sta CHBAS
        lda ROOM_BLOCK
        sta COLOR4
        ldx #3
@       lda ROOM_BLOCK+1,x
        sta COLOR0,x
        dex
        bpl @-

        ldx #MAX_OBJECTS-1
        lda #$ff
@       sta object_state,x
        dex
        bpl @-
        jsr refresh_objects
        jsr init_actors
        lda #$3e                ; normal width, players and missiles, one line
        sta SDMCTL
        rts
.endp

.proc load_charset              ; X = charset, A = page
        sta dst+1
        lda #0
        sta dst
        lda CHARSET_LO,x
        sta src
        lda CHARSET_HI,x
        sta src+1
        jmp unzx0
.endp

; Y = header offset -> ptr; Z = there is nothing.
.proc room_ptr
        lda ROOM_BLOCK,y
        sta ptr
        lda ROOM_BLOCK+1,y
        ora ptr
        beq done
        lda ROOM_BLOCK+1,y
        clc
        adc #>ROOM_BLOCK
        sta ptr+1
done    rts
.endp

; Redraws every object whose state changed. Objects placed later may overlap
; a redrawn one, so they are redrawn too.
.proc refresh_objects
        ldy #ROOM_OBJECTS
        jsr room_ptr
        ldy #0
        sty index
        sty force
        lda (ptr),y
        sta count
        inw ptr
next    lda index
        cmp count
        bne @+
        rts
@       ldy #5                  ; find the first state whose condition holds
        ldx #0
find    stx tmp
        lda (ptr),y
        pha
        iny
        lda (ptr),y
        tax
        iny
        sty column
        pla
        jsr eval_cond
        ldy column
        ldx tmp
        bcs found
        iny
        iny
        inx
        bne find
found   txa
        ldx index
        cmp object_state,x
        bne draw
        bit force
        bpl skip
draw    sta object_state,x
        lda #$ff
        sta force
        lda (ptr),y             ; ptr2 = tiles
        sta ptr2
        iny
        lda (ptr),y
        clc
        adc #>ROOM_BLOCK
        sta ptr2+1
        jsr draw_object
skip    ldy #4                  ; ptr += 5 + 4 * states
        lda (ptr),y
        asl
        asl
        adc #5
        adc ptr
        sta ptr
        scc:inc ptr+1
        inc index
        bne next

draw_object
        ldy #0
        lda (ptr),y
        sta column
        iny
        lda (ptr),y
        sta row
        iny
        lda (ptr),y
        sta width
        iny
        lda (ptr),y
        sta height
line    ldx row
        lda row_lo,x
        clc
        adc column
        sta dst
        lda row_hi,x
        adc #0
        sta dst+1
        ldy #0
@       lda (ptr2),y
        sta (dst),y
        iny
        cpy width
        bne @-
        lda ptr2
        clc
        adc width
        sta ptr2
        scc:inc ptr2+1
        inc row
        dec height
        bne line
        rts
.endp
