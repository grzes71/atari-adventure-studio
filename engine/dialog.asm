; Dialogs: two rows of text, up to VISIBLE_OPTIONS options below it.

OPTION_ROW  = 2                 ; first panel row of the options
OPTION_SIZE = 6

.zpvar dialog_ptr node_ptr .word

node_options dta 0              ; options in the node
visible      dta 0              ; how many of them are shown
shown_option :VISIBLE_OPTIONS dta 0 ; offset of each shown option in the node
selected     dta 0
choosing     dta 0              ; set while the game waits for an answer; the preview reads it
stick_old    dta 0

; Script command DIALOG. An option's script may start another dialog, so what
; is needed after that script waits on the stack.
.proc do_dialog
        jsr refresh_objects
        jsr fetch
        asl
        tay
        lda ROOM_BLOCK+ROOM_DIALOGS
        sta ptr
        lda ROOM_BLOCK+ROOM_DIALOGS+1
        clc
        adc #>ROOM_BLOCK
        sta ptr+1
        lda (ptr),y
        sta dialog_ptr
        iny
        lda (ptr),y
        clc
        adc #>ROOM_BLOCK
        sta dialog_ptr+1
        lda MODE
        pha
        lda #MODE_DIALOG
        sta MODE
        lda #0                  ; the first node is the start

node    asl
        tay
        iny                     ; skip the number of nodes
        lda (dialog_ptr),y
        sta node_ptr
        iny
        lda (dialog_ptr),y
        clc
        adc #>ROOM_BLOCK
        sta node_ptr+1
        jsr show_node
        jsr choose
        ldx visible
        beq end                 ; nothing to choose from

        ldy selected
        lda shown_option,y
        clc
        adc #5
        tay
        lda (node_ptr),y
        pha                     ; next node
        lda dialog_ptr
        pha
        lda dialog_ptr+1
        pha
        dey
        lda (node_ptr),y
        tax
        dey
        lda (node_ptr),y
        jsr run_script
        pla
        sta dialog_ptr+1
        pla
        sta dialog_ptr
        pla
        ldx pending_room
        cpx #NONE
        bne end                 ; the hero has left
        cmp #NONE
        bne node
end     pla
        sta MODE
        jmp draw_panel
.endp

; Prints the node's text, page by page, and the options that may be chosen.
.proc show_node
        ldy #1
        lda (node_ptr),y
        sta node_options
        dey
        sty visible
        lda (node_ptr),y
        sta TEXT_ID
        jsr find_text
page    ldx #0
        jsr clear_panel
        ldx #0
        jsr print_page
        cmp #TEXT_PAGE
        bne options
        jsr wait_click
        jmp page

options lda #2
        sta option
next    dec node_options
        bmi done
        lda visible
        cmp #VISIBLE_OPTIONS
        beq done
        ldy option
        iny
        lda (node_ptr),y
        pha
        iny
        lda (node_ptr),y
        tax
        pla
        jsr eval_cond
        bcc skip
        ldy option
        ldx visible
        tya
        sta shown_option,x
        inc visible
        lda (node_ptr),y
        jsr find_text
        lda visible
        clc
        adc #OPTION_ROW-1
        tax
        ldy #1
        jsr print_line
skip    lda option
        clc
        adc #OPTION_SIZE
        sta option
        bne next
done    rts
option  dta 0
.endp

; Waits for the button; up and down change `selected`.
.proc choose
        lda #0
        sta selected
        sta clicked
        lda STICK0              ; a stick held since before does nothing
        sta stick_old
        lda visible
        beq loop
        jsr invert
        inc choosing
loop    jsr tick
        lda clicked
        bne done
        lda STICK0
        cmp stick_old
        beq loop
        sta stick_old
        eor #$0f
        ldx selected
        lsr
        bcs up
        lsr
        bcc loop
        inx
        cpx visible
        bcs loop
        bcc move
up      dex
        bmi loop
move    txa
        pha
        jsr invert
        pla
        sta selected
        jsr invert
        jmp loop
done    lda #0
        sta clicked
        sta choosing
        rts

invert  lda selected
        clc
        adc #18+OPTION_ROW
        tax
        lda row_lo,x
        sta dst
        lda row_hi,x
        sta dst+1
        ldy #LINE_END-1
@       lda (dst),y
        eor #$80
        sta (dst),y
        dey
        bne @-
        rts
.endp
