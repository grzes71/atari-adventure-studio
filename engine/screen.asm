; Display list, colours, room loading and room objects.

MAX_OBJECTS = 32

row_lo  :24 dta l(SCREEN+#*40)
row_hi  :24 dta h(SCREEN+#*40)

display_list
        dta $70,$70,$70
        dta $44,a(SCREEN)
        :16 dta $04             ; load_room marks where the bands end
        dta $84                 ; row 17: switch to the panel
        :6 dta $02
        dta $41,a(DLIST)
display_list_size = *-display_list

DL_ROWS = DLIST+6               ; the row 1; the row 0 has an address after it
DL_ROW_0 = DLIST+3

charset_pages dta h(CHARSET_0),h(CHARSET_1),h(CHARSET_2),h(CHARSET_3)
loaded      :4 dta $ff          ; charset numbers now in memory
band        dta 0               ; the one that the beam is in
object_state :MAX_OBJECTS dta $ff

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
        mwa #panel_dli VDSLST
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

; The interrupts are chained, one for the end of every band. Starting from the top once
; a frame means that a lost one spoils that frame only.
.proc first_band
        lda #0
        sta band
        lda ROOM_BLOCK+ROOM_BAND_COUNT
        cmp #2
        bcs next_is_band
.endp                           ; falls through

.proc next_is_panel
        mwa #panel_dli VDSLST
        rts
.endp

.proc next_is_band
        mwa #band_dli VDSLST
        rts
.endp

; Called in the last line of a band's last row but one. There is no time for a charset and four
; colours between two lines after an ordinary WSYNC, so it waits for the last line but one
; of the band and counts cycles from there. Meanwhile it writes the values into its own code.
BAND_DELAY = 50                 ; the picture is clean from 47 to 53, PAL and NTSC
.proc band_dli
        pha
        txa
        pha
        sta WSYNC               ; the first line of the last row leaves the least time
        inc band
        ldx band
        sta WSYNC
        tya
        pha
        lda ROOM_BLOCK+ROOM_BAND_PAGES,x
        sta page+1
        inx
        cpx ROOM_BLOCK+ROOM_BAND_COUNT
        sta WSYNC
        bcs last
        jsr next_is_band
        jmp @+
last    jsr next_is_panel
@       lda band
        asl
        asl
        tax
        sta WSYNC
        lda ROOM_BLOCK+ROOM_BAND_COLORS,x
        sta back+1
        lda ROOM_BLOCK+ROOM_BAND_COLORS+1,x
        sta color1+1
        sta WSYNC
        lda ROOM_BLOCK+ROOM_BAND_COLORS+2,x
        sta color2+1
        lda ROOM_BLOCK+ROOM_BAND_COLORS+3,x
        sta color3+1
        sta WSYNC
        sta WSYNC
        sta WSYNC
        :BAND_DELAY/2 nop
page    lda #0
color1  ldx #0
color2  ldy #0
        sta CHBASE
        stx COLPF0
        sty COLPF1
back    lda #0                  ; after the right border, before the left one
        sta COLBK
color3  lda #0
        sta COLPF2
        pla
        tay
        pla
        tax
        pla
        rti
.endp

.proc panel_dli
        pha
        lda #>PANEL_FONT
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

        ldy #3
slot    ldx ROOM_BLOCK+ROOM_CHARSETS,y
        cpx #NONE
        beq @+
        txa
        cmp loaded,y
        beq @+
        sta loaded,y
        sty index
        lda charset_pages,y
        jsr load_charset
        ldy index
@       dey
        bpl slot
        lda #$c0
        jsr rom_on

        lda #$44                ; an interrupt in the last row but one of every band except the last
        sta DL_ROW_0
        ldx #15
        lda #$04
@       sta DL_ROWS,x
        dex
        bpl @-
        ldy ROOM_BLOCK+ROOM_BAND_COUNT
        dey
        beq whole
mark    ldx ROOM_BLOCK+ROOM_BAND_ENDS-1,y
        dex
        bne @+
        lda #$c4
        sta DL_ROW_0
        bne marked
@       lda #$84
        sta DL_ROWS-1,x
marked  dey
        bne mark
whole   lda ROOM_BLOCK+ROOM_BAND_PAGES
        sta CHBAS
        lda ROOM_BLOCK+ROOM_BAND_COLORS
        sta COLOR4
        lda ROOM_BLOCK+ROOM_SHARED_COLOR
        sta COLOR0+3
        ldx #2
@       lda ROOM_BLOCK+ROOM_BAND_COLORS+1,x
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
