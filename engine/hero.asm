; The hero and NPC sprites, and walking.
; Actor 0 is the hero (players 0 and 1). An NPC uses player 2 or 3, or both
; when its animation has a second plane.

ACTORS = 3
SPRITE_CENTRE = 4

actor_on     :ACTORS dta 0
actor_dirty  :ACTORS dta 0
actor_moving :ACTORS dta 0      ; animation runs
actor_anim   :ACTORS dta 0
actor_frame  :ACTORS dta 0
actor_timer  :ACTORS dta 0
actor_x      :ACTORS dta 0      ; the hero's copy of HERO_X and HERO_Y
actor_y      :ACTORS dta 0
actor_loops  :ACTORS dta 0      ; counts finished cycles
hero_turn    dta NONE           ; the walk to show from the next frame on

        .align $100
mirror  :256 dta [[#&1]<<7]|[[#&2]<<5]|[[#&4]<<3]|[[#&8]<<1]|[[#&16]>>1]|[[#&32]>>3]|[[#&64]>>5]|[[#&128]>>7]

; Sets up all actors for the room in ROOM_BLOCK.
.proc init_actors
        ldx #0
        txa
@       sta PLAYER0,x
        sta PLAYER1,x
        sta PLAYER2,x
        sta PLAYER3,x
        inx
        bne @-
        ldx #3
@       sta HPOSP0,x
        dex
        bpl @-
        ldx #ACTORS-1
@       sta actor_on,x
        dex
        bpl @-
        lda HERO_X
        sta actor_x
        lda HERO_Y
        sta actor_y
        lda #0
        tax
        jsr set_animation
        lda #0                  ; the hero stands still
        sta actor_moving
        lda #NONE
        sta hero_turn

        ldy #ROOM_NPCS
        jsr room_ptr
        ldy #0
        lda (ptr),y
        sta count
        iny
next    dec count
        bmi done
        lda (ptr),y             ; actor, animation, column, row
        sta index
        iny
        lda (ptr),y
        sta tmp
        iny
        lda (ptr),y
        sta column
        iny
        lda (ptr),y
        iny
        tax
        lda column
        jsr cell_to_pixels
        stx row
        ldx index
        sta actor_x,x
        lda row
        sta actor_y,x
        lda tmp
        jsr set_animation
        jmp next
done    rts
.endp

; Starts animation A for actor X. Keeps Y.
.proc set_animation
        sty keep
        sta actor_anim,x
        tay
        lda #0
        sta actor_frame,x
        sta actor_timer,x
        sta actor_loops,x
        lda #1
        sta actor_on,x
        sta actor_dirty,x
        sta actor_moving,x
        lda ANIM_COLOR2,y       ; a second plane also sets the next colour
        pha
        lda ANIM_PLANES,y
        sta planes
        lda ANIM_COLOR1,y
        pha
        jsr first_player
        pla
        sta PCOLR0,y
        pla
        lsr planes
        bcs @+                  ; one plane
        sta PCOLR0+1,y
@       ldy keep
        rts
keep    dta 0
planes  dta 0
.endp

; Like set_animation, but first wipes the old picture if the new one may not
; cover it.
.proc change_animation
        sta new
        ldy actor_anim,x
        lda ANIM_HEIGHT,y
        ldy new
        cmp ANIM_HEIGHT,y
        bne wipe
        ldy actor_anim,x
        lda ANIM_PLANES,y
        ldy new
        cmp ANIM_PLANES,y
        beq set
wipe    jsr first_player
        tya
        clc
        adc #>PLAYER0
        sta dst+1
        stx tmp
        ldy actor_anim,x
        ldx ANIM_PLANES,y
        ldy #0
        sty dst
        tya
@       sta (dst),y
        iny
        bne @-
        inc dst+1
        dex
        bne @-
        ldx tmp
set     lda new
        jmp set_animation
new     dta 0
.endp

; X = actor, planes known from its animation -> Y = its first player.
.proc first_player
        ldy actor_anim,x
        lda ANIM_PLANES,y
        cmp #2
        beq two
        ldy one_plane,x
        rts
two     ldy two_planes,x
        rts
one_plane  dta 0,2,3
two_planes dta 0,2,2
.endp

; Advances and draws the actors; called once a frame.
.proc draw_actors
        jsr turn
        lda HERO_X
        cmp actor_x
        bne moved
        lda HERO_Y
        cmp actor_y
        beq @+
moved   lda HERO_X
        sta actor_x
        lda HERO_Y
        sta actor_y
        lda #1
        sta actor_dirty
@       ldx #ACTORS-1
next    lda actor_on,x
        beq skip
        jsr animate
        lda actor_dirty,x
        beq skip
        lda #0
        sta actor_dirty,x
        jsr draw_actor
skip    dex
        bpl next
        rts

animate lda actor_moving,x
        beq done
        ldy actor_anim,x
        inc actor_timer,x
        lda actor_timer,x
        cmp ANIM_DURATION,y
        bcc done
        lda #0
        sta actor_timer,x
        inc actor_dirty,x
        inc actor_frame,x
        lda actor_frame,x
        cmp ANIM_COUNT,y
        bcc done
        lda #0
        sta actor_frame,x
        inc actor_loops,x
done    rts
.endp

.proc draw_actor                ; X = actor, kept
        stx actor
        ldy actor_anim,x
        lda ANIM_HEIGHT,y
        sta height
        lda ANIM_LO,y
        sta ptr2
        lda ANIM_HI,y
        sta ptr2+1
        lda actor_frame,x       ; skip 2 * height bytes a frame
        asl
        tay
        beq @+1
@       lda ptr2
        clc
        adc height
        sta ptr2
        scc:inc ptr2+1
        dey
        bne @-
@       ldy #0
        cpx #0
        bne @+
        lda FACING
        bne @+
        lda actor_anim          ; walks up and down have no other side
        beq mirrors
        cmp #HERO_UP
        beq @+
        cmp #HERO_DOWN
        beq @+
mirrors iny
@       sty mirrored
        lda actor_y,x
        sec
        sbc height
        clc
        adc #SCREEN_TOP
        sta dst                 ; one line above the sprite
        jsr first_player
        jsr plane
        ldx actor
        ldy actor_anim,x
        lda ANIM_PLANES,y
        cmp #2
        bcc done
        lda ptr2
        clc
        adc height
        sta ptr2
        scc:inc ptr2+1
        jsr first_player
        iny
        jsr plane
        ldx actor
done    rts

plane   lda actor_x,x           ; Y = player
        clc
        adc #SCREEN_LEFT-SPRITE_CENTRE
        sta HPOSP0,y
        tya
        clc
        adc #>PLAYER0
        sta dst+1
        ldy height              ; clear the lines above and below
        iny
        lda #0
        sta (dst),y
        tay
        sta (dst),y
        lda mirrored
        beq plain
@       lda (ptr2),y
        tax
        lda mirror,x
        iny
        sta (dst),y
        cpy height
        bne @-
        rts
plain
@       lda (ptr2),y
        iny
        sta (dst),y
        cpy height
        bne @-
        rts
actor    dta 0
mirrored dta 0
.endp

WALK_DONE = 0
WALK_CANCELLED = 1
WALK_NO_ROUTE = 2

walk_cancel  dta 0              ; nonzero: a click interrupts walking
walk_result  dta 0
goal_column  dta 0
goal_row     dta 0

; Walks to column X, row Y -> A and walk_result = WALK_*.
.proc walk_to
        stx goal_column
        sty goal_row
        lda MODE
        pha
        lda #MODE_WALKING
        sta MODE
        jsr route
        sta walk_result
        lda #0                  ; stand still
        sta actor_moving
        sta actor_frame
        lda #1
        sta actor_dirty
        pla
        sta MODE
        lda walk_result
        rts

route   lda HERO_Y
        lsr
        lsr
        lsr
        tay
        lda HERO_X
        lsr
        lsr
        tax
        jsr find_area
        bcs no_route
        sta area
next    ldx goal_column
        ldy goal_row
        lda area
        jsr in_area
        bcc direct
        jsr find_area
        bcs no_route
        sta goal_area
        lda area                ; next = hops [area][goal_area]
        jsr matrix_index
        clc
        adc goal_area
        tay
        lda (ptr),y
        cmp #NONE
        beq no_route
        sta next_area
        lda area
        ldx next_area
        jsr walk_to_gate
        bne stop
        lda next_area
        ldx area
        jsr walk_to_gate
        bne stop
        lda next_area
        sta area
        jmp next
direct  ldx goal_row
        lda goal_column
        jmp go
no_route
        lda #WALK_NO_ROUTE
stop    rts

; A = area i -> A = offset of row i of the hop matrix, ptr = walk table.
matrix_index
        sta tmp
        ldy #ROOM_WALK
        jsr room_ptr
        ldy #0
        lda (ptr),y
        sta count
        asl                     ; 1 + 4 * n + n * i
        asl
        adc #1
        ldx tmp
        beq @+1
        clc
@       adc count
        dex
        bne @-
@       rts

; Walks to gate [A][X].
walk_to_gate
        stx index
        jsr matrix_index        ; gates start n * n bytes further, 2 bytes each
        sec
        sbc #1
        sta tmp                 ; 4n + ni
        lda count
        asl
        asl
        sta column              ; 4n
        lda tmp
        sec
        sbc column              ; ni
        clc
        adc index
        asl
        sta tmp                 ; 2 * (ni + j)
        lda column
        ldx count
        clc
@       adc count
        dex
        bne @-
        adc tmp                 ; 4n + n * n + 2 * (ni + j)
        tay
        iny
        lda (ptr),y
        pha
        iny
        lda (ptr),y
        tax
        pla

; Straight walk to cell A = column, X = row -> A = WALK_*, Z.
go      jsr cell_to_pixels
        sta to_x
        stx to_y
        cmp HERO_X
        beq step
        lda #0
        rol                     ; right when the target is greater
        sta FACING
step    ldy #0
        sty way                 ; to the side as long as X changes
        lda to_x
        cmp HERO_X
        beq straight
        iny
        bcs right
        dec HERO_X
        jmp vertical
right   inc HERO_X
        jmp vertical
straight
        lda to_y
        cmp HERO_Y
        lda #HERO_UP
        scc:lda #HERO_DOWN
        cmp #NONE
        beq vertical
        sta way
vertical
        lda to_y
        cmp HERO_Y
        beq @+
        iny
        bcs down
        dec HERO_Y
        jmp @+
down    inc HERO_Y
@       tya
        beq arrived
        lda way
        sta hero_turn
        lda #1
        sta actor_moving
        jsr tick
        lda walk_cancel
        and clicked
        beq step
        rts                     ; WALK_CANCELLED = 1
arrived lda #WALK_DONE
        rts

area      dta 0
goal_area dta 0
next_area dta 0
to_x      dta 0
to_y      dta 0
way       dta 0                 ; the walk to show
.endp

; Shows the walk chosen by walk_to or face, from its first frame when it is
; another one. draw_actors does it before the beam reaches the hero, so that he
; does not vanish for a frame.
.proc turn
        lda hero_turn
        ldx #NONE
        stx hero_turn
        cmp #NONE
        beq done
        cmp actor_anim
        beq done
        ldx actor_moving
        stx moving
        ldx #0
        jsr change_animation
        lda moving
        sta actor_moving
done    rts
moving  dta 0
.endp

; The hero stands and looks: A = 0 left, 1 right, 2 up, 3 down.
.proc face
        cmp #2
        bcs away
        sta FACING
        lda #0
        beq set
away    beq up
        lda #HERO_DOWN
        jmp @+
up      lda #HERO_UP
@       cmp #NONE
        beq done                ; he has no such walk
set     sta hero_turn
        lda #0
        sta actor_moving
        sta actor_frame
        lda #1
        sta actor_dirty
done    rts
.endp

; X = column, Y = row -> A = the first area with this cell, C = none.
; Keeps X and Y.
.proc find_area
        lda #0
        sta area
@       lda area
        jsr in_area
        bcc found
        inc area
        lda area
        cmp count
        bcc @-
        rts
found   lda area
        rts
area    dta 0
.endp

; A = area, X = column, Y = row -> C clear when the cell is inside.
; Keeps X and Y, leaves the number of areas in count.
.proc in_area
        stx column
        sty row
        asl
        asl
        pha
        ldy #ROOM_WALK
        jsr room_ptr
        ldy #0
        lda (ptr),y
        sta count
        pla
        tay
        iny
        lda column
        cmp (ptr),y             ; x1
        bcc outside
        iny
        lda row
        cmp (ptr),y             ; y1
        bcc outside
        iny
        lda (ptr),y             ; x2
        cmp column
        bcc outside
        iny
        lda (ptr),y             ; y2
        cmp row
        bcc outside
        clc
        bcc done
outside sec
done    ldy row
        rts
.endp
