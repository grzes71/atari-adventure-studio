; The title screen: 24 lines of ANTIC 2 with the characters of the system ROM.
; Assembled only when the game has one.

        .if TITLE_PACKED > 0

ROM_FONT    = $E000
TITLE_DLIST = DLIST+display_list_size   ; both lists fit in what is left of the kilobyte
TITLE_ROWS  = 24

title_list
        dta $70,$70,$70
        dta $42,a(SCREEN)
        :TITLE_ROWS-1 dta $02
        dta $41,a(TITLE_DLIST)
title_list_size = *-title_list
        .if display_list_size+title_list_size > 64
        .error 'both display lists do not fit after the screen'
        .endif

; Shows the screen until the button goes down; leaves the display off.
.proc show_title
        lda #0
        sta SDMCTL
        jsr wait_vbl
        ldx #7                  ; players and missiles off the screen
@       sta HPOSP0,x
        dex
        bpl @-
        jsr rom_off             ; the data may be under it
        mwa #TITLE_PACKED src
        mwa #SCREEN dst
        jsr unzx0
        lda #$c0
        jsr rom_on
        ldx #title_list_size-1
@       lda title_list,x
        sta TITLE_DLIST,x
        dex
        bpl @-
        mwa #TITLE_DLIST SDLSTL
        lda #>ROM_FONT
        sta CHBAS
        lda #TITLE_TEXT
        sta COLOR0+1
        lda #TITLE_BACK
        sta COLOR0+2
        lda #TITLE_BORDER
        sta COLOR4
        lda #$22                ; normal width, no players
        sta SDMCTL
        lda #MODE_TITLE
        sta MODE
        lda #0
        sta clicked
@       jsr wait_vbl
        lda #0
        sta ATRACT
        jsr read_trigger
        lda clicked
        beq @-
        lda #MODE_LOADING
        sta MODE
        sta SDMCTL
        sta COLOR4              ; black until the first room is ready
        jsr wait_vbl
        mwa #DLIST SDLSTL
        rts
.endp

        .endif
