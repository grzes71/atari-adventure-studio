; Joystick, cursor and finding what the cursor points at.

HOLD_FRAMES = 8                 ; shorter pushes make the cursor jump
CURSOR_STEP = 2
PANEL_TOP   = 144               ; first cursor line of the panel
SCREEN_LEFT = 48
SCREEN_TOP  = 32
FIRST_SLOT  = VERB_COUNT        ; panel_hover: verbs, then inventory slots

UP = 1
DOWN = 2
LEFT = 4
RIGHT = 8

clicked     dta 0               ; set when the button goes down
trigger_old dta 1
held_frames dta 0
direction   dta 0
panel_hover dta NONE
cursor_old  dta SCREEN_TOP

cursor_shape
        dta %10000000,%11000000,%11000000,%11100000,%11100000
        dta %11110000,%11110000,%11111000,%11111000,%11100000
        dta %10110000,%00110000,%00011000,%00011000
CURSOR_HEIGHT = *-cursor_shape

; One frame: everything that has to happen while the game waits.
.proc tick
        jsr wait_vbl
        lda #0
        sta ATRACT
        jsr draw_cursor
        jsr draw_actors
        jsr read_trigger
        lda MODE
        cmp #MODE_IDLE
        beq @+
        cmp #MODE_WALKING
        bne done
@       jsr move_cursor
        jsr find_hover
        jmp update_status
done    lda #0                  ; a push begun before a text is not a tap
        sta held_frames
        rts
.endp

.proc read_trigger
        lda STRIG0
        cmp trigger_old
        beq done
        sta trigger_old
        cmp #0
        bne done
        lda #1
        sta clicked
done    rts
.endp

.proc draw_cursor
        ldx cursor_old
        ldy #CURSOR_HEIGHT
        lda #0
@       sta MISSILES,x
        inx
        dey
        bne @-
        lda CUR_X               ; missile 3 is the leftmost pair of pixels
        clc
        adc #SCREEN_LEFT
        ldx #3
@       sta HPOSM0,x
        clc
        adc #2
        dex
        bpl @-
        lda CUR_Y
        clc
        adc #SCREEN_TOP
        sta cursor_old
        tax
@       lda cursor_shape,y
        sta MISSILES,x
        inx
        iny
        cpy #CURSOR_HEIGHT
        bne @-
        rts
.endp

.proc move_cursor
        lda STICK0
        eor #$0f
        and #$0f
        beq released
        sta direction
        lda held_frames
        cmp #HOLD_FRAMES
        bcs @+
        inc held_frames
        rts
@       lda #HOLD_FRAMES+1      ; it moves now, so releasing is not a tap
        sta held_frames
        lsr direction
        bcc @+
        lda CUR_Y
        sbc #CURSOR_STEP
        scs:lda #0
        sta CUR_Y
@       lsr direction
        bcc @+
        lda CUR_Y
        adc #CURSOR_STEP-1
        cmp #192
        scc:lda #191
        sta CUR_Y
@       lsr direction
        bcc @+
        lda CUR_X
        sbc #CURSOR_STEP
        scs:lda #0
        sta CUR_X
@       lsr direction
        bcc @+
        lda CUR_X
        adc #CURSOR_STEP-1
        cmp #160
        scc:lda #159
        sta CUR_X
@       rts

released
        ldx held_frames
        beq done
        lda #0
        sta held_frames
        cpx #HOLD_FRAMES+1
        beq done
        jmp jump_cursor
done    rts
.endp

; Moves the cursor to the closest target in `direction`: the distance along
; the axis plus twice the distance across it. Sideways jumps do not cross
; between the scene and the panel.
.proc jump_cursor
        lda #$ff
        sta best
        sta best+1
        lda #0
        sta index
spots   lda index
        jsr hotspot_ptr
        bcs verbs
        jsr hotspot_visible
        bcc @+
        ldy #0                  ; centre = (x1 + x2 + 1) * 2, (y1 + y2 + 1) * 4
        lda (ptr),y
        ldy #2
        sec
        adc (ptr),y
        asl
        sta target_x
        ldy #1
        lda (ptr),y
        ldy #3
        sec
        adc (ptr),y
        asl
        asl
        sta target_y
        jsr consider
@       inc index
        bne spots

verbs   lda slot_count
        clc
        adc #FIRST_SLOT
        sta index
fields  dec index
        bmi finish
        ldx index
        cpx #FIRST_SLOT
        bcs slot
        lda VERB_X,x
        sta target_x
        lda VERB_ROW,x
        jmp @+
slot    lda slots-FIRST_SLOT,x
        cmp #NONE
        beq fields
        txa                     ; centre = column * 40 + 20
        sec
        sbc #FIRST_SLOT
        pha
        and #3
        tax
        lda field_x,x
        sta target_x
        pla
        lsr
        lsr
        clc
        adc #2                  ; below the verbs
@       clc
        asl
        asl
        asl
        adc #PANEL_TOP+12
        sta target_y
        jsr consider
        jmp fields

finish  lda best
        and best+1
        cmp #$ff
        beq done
        lda best_x
        sta CUR_X
        lda best_y
        sta CUR_Y
done    rts

consider
        lda direction
        and #LEFT|RIGHT
        beq vertical
        lda target_y
        cmp #PANEL_TOP
        ror tmp
        lda CUR_Y
        cmp #PANEL_TOP
        ror
        eor tmp
        bmi reject
        lda target_x
        pha
        lda direction           ; Z = right, also when pushed diagonally
        and #RIGHT
        eor #RIGHT
        tay
        pla
        ldx CUR_X
        cpy #0
        jsr along
        bcc reject
        lda target_y
        ldx CUR_Y
        jmp across
vertical
        lda target_y
        ldx CUR_Y
        ldy direction
        cpy #DOWN
        jsr along
        bcc reject
        lda target_x
        ldx CUR_X

across  jsr difference
        bcs @+
        eor #$ff
        adc #1
@       asl                     ; score = axis + 2 * |difference|
        sta score
        lda #0
        rol
        sta score+1
        lda score
        clc
        adc axis
        sta score
        scc:inc score+1
        lda score
        cmp best
        lda score+1
        sbc best+1
        bcs reject
        lda score
        sta best
        lda score+1
        sta best+1
        lda target_x
        sta best_x
        lda target_y
        sta best_y
reject  rts

; A = target, X = cursor, Z = positive direction -> axis; C = it lies ahead.
along   bne backward
        jsr difference
        jmp @+
backward
        jsr difference
        bcs behind_or_zero
        eor #$ff
        adc #1
        sec
@       bcc behind
        sta axis
        cmp #1                  ; zero is not ahead
        rts
behind_or_zero
behind  clc
        rts

difference                      ; A - X -> A, C
        stx tmp
        sec
        sbc tmp
        rts

field_x  dta 20,60,100,140
best     dta a(0)
score    dta a(0)
best_x   dta 0
best_y   dta 0
target_x dta 0
target_y dta 0
axis     dta 0
.endp

; A = hotspot number -> ptr = its record; C = no such hotspot.
.proc hotspot_ptr
        sta tmp
        ldy #ROOM_HOTSPOTS
        jsr room_ptr
        ldy #0
        lda tmp
        cmp (ptr),y
        bcs done
        asl                     ; ptr += 1 + 12 * number
        adc tmp
        asl
        asl
        sec
        adc ptr
        sta ptr
        scc:inc ptr+1
        clc
done    rts
.endp

.proc hotspot_visible           ; ptr = record -> C
        ldy #9
        lda (ptr),y
        tax
        dey
        lda (ptr),y
        jmp eval_cond
.endp

; Sets HOVER and panel_hover from the cursor position.
.proc find_hover
        lda #NONE
        sta HOVER
        sta panel_hover
        lda CUR_Y
        cmp #PANEL_TOP
        bcs panel
        lsr
        lsr
        lsr
        sta row
        lda CUR_X
        lsr
        lsr
        sta column
        lda #0
        sta index
next    lda index
        jsr hotspot_ptr
        bcs done
        ldy #0                  ; x1 <= column <= x2, y1 <= row <= y2
        lda column
        cmp (ptr),y
        bcc skip
        ldy #2
        lda (ptr),y
        cmp column
        bcc skip
        ldy #1
        lda row
        cmp (ptr),y
        bcc skip
        ldy #3
        lda (ptr),y
        cmp row
        bcc skip
        jsr hotspot_visible
        bcc skip
        lda index
        sta HOVER
done    rts
skip    inc index
        bne next

panel   sbc #PANEL_TOP+8        ; skip the status line
        bcc done
        lsr
        lsr
        lsr
        cmp #2
        bcs items
        sta row
        lda CUR_X
        lsr
        lsr
        sta column
        ldx #VERB_COUNT-1
verb    lda VERB_ROW,x
        cmp row
        bne @+
        lda column
        cmp VERB_FROM,x
        bcc @+
        cmp VERB_END,x
        bcs @+
        stx panel_hover
        rts
@       dex
        bpl verb
        rts

items   sbc #2
        asl
        asl
        sta tmp                 ; 4 * row
        lda CUR_X
        ldx #0
@       cmp #40
        bcc @+
        sbc #40
        inx
        bne @-
@       txa
        ora tmp
        cmp slot_count
        bcs @+
        tax
        lda slots,x
        cmp #NONE
        beq @+
        txa
        clc
        adc #FIRST_SLOT
        sta panel_hover
@       rts
.endp
