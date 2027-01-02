; The title screen: 24 lines of ANTIC 2 in the font of the panel, which init_screen unpacks.
; Assembled only when the game has one. While it is shown, the memory of rooms, character sets
; and sprites holds the title screen, the player of its music and the song.

        .if TITLE_PACKED > 0

TITLE_DLIST = TITLE_SCREEN+960
TITLE_ROWS  = 24

title_list
        dta $70,$70,$70
        dta $42,a(TITLE_SCREEN)
        :TITLE_ROWS-1 dta $02
        dta $41,a(TITLE_DLIST)
title_list_size = *-title_list

; Shows the screen until the button goes down; leaves the display off and needs init_screen after it.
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
        mwa #TITLE_SCREEN dst
        jsr unzx0
        .if SONG_PACKED > 0
        mwa #PLAYER_PACKED src
        mwa #MUSIC_PLAYER dst
        jsr unzx0
        mwa #SONG_PACKED src
        mwa #MUSIC_SONG dst
        jsr unzx0
        .endif
        lda #$c0
        jsr rom_on
        ldx #title_list_size-1
@       lda title_list,x
        sta TITLE_DLIST,x
        dex
        bpl @-
        mwa #TITLE_DLIST SDLSTL
        lda #>PANEL_FONT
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
        .if SONG_PACKED > 0
        jsr start_music
        .endif
@       jsr wait_vbl
        .if SONG_PACKED > 0
        jsr play_music
        .endif
        lda #0
        sta ATRACT
        jsr read_trigger
        lda clicked
        beq @-
        .if SONG_PACKED > 0
        jsr MUSIC_STOP
        .endif
        lda #MODE_LOADING
        sta MODE
        sta SDMCTL
        sta COLOR4              ; black until the first room is ready
        jsr wait_vbl
        lda #NONE               ; the character sets are gone
        sta loaded              ; the slots that share memory with the title screen
        sta loaded+1
        rts
.endp

        .if SONG_PACKED > 0
NTSC_FRAMES = 6                 ; there every sixth frame is left out, for the same tempo

ntsc_left   dta 0
before_loop dta 0               ; the part of the song that is played once

.proc start_music
        lda #0
        sta sound_left          ; a sound from the end of the game
        lda #NTSC_FRAMES
        sta ntsc_left
        sta before_loop
        ldx #<MUSIC_SONG
        ldy #>MUSIC_SONG
        jsr MUSIC_INIT
        jmp MUSIC_START
.endp

; Once a frame.
.proc play_music
        lda PAL
        and #%1110
        beq play
        dec ntsc_left
        bne play
        lda #NTSC_FRAMES
        sta ntsc_left
        rts
play    jsr MUSIC_UPDATE
        .if SONG_LOOP > 0       ; the player goes back to the beginning of the list of patterns:
        lda before_loop         ; once past the introduction, the list begins after it
        beq done
        lda MUSIC_STEP
        cmp #SONG_LOOP
        bcc done
        sbc #SONG_LOOP
        sta MUSIC_STEP
        lda MUSIC_LIST
        clc
        adc #SONG_LOOP
        sta MUSIC_LIST
        scc:inc MUSIC_LIST+1
        lda #0
        sta before_loop
done
        .endif
        rts
.endp
        .endif

        .endif
