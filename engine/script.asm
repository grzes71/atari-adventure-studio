; Conditions and the script interpreter.

bit_mask dta 1,2,4,8,16,32,64,128

; A = low, X = high byte of a condition list's offset in the room block;
; 0 means no conditions. -> C = they all hold. Keeps ptr and ptr2.
.proc eval_cond
        sta cptr
        stx cptr+1
        ora cptr+1
        beq yes
        lda cptr+1
        clc
        adc #>ROOM_BLOCK
        sta cptr+1
        ldy #0
next    lda (cptr),y
        beq yes                 ; COND_END
        sta operator
        iny
        lda (cptr),y
        tax
        iny
        lda operator
        cmp #COND_FLAG
        beq flag
        cmp #COND_NOT_FLAG
        beq not_flag
        cmp #COND_VAR_EQ
        beq var_eq
        cmp #COND_VAR_GT
        beq var_gt
        cmp #COND_HAS_ITEM
        beq has_item
        lda ITEMS,x             ; COND_ITEM_HERE
        cmp ROOM
        beq next
no      clc
        rts
yes     sec
        rts
flag    jsr test_flag
        bne next
        beq no
not_flag
        jsr test_flag
        beq next
        bne no
var_eq  lda (cptr),y
        iny
        cmp VARS,x
        beq next
        bne no
var_gt  lda (cptr),y            ; C clear when the variable is greater
        iny
        cmp VARS,x
        bcc next
        bcs no
has_item
        lda ITEMS,x
        cmp #INVENTORY
        beq next
        bne no
operator dta 0
.endp

; X = flag -> X = its byte, A = its mask. Keeps Y.
.proc flag_mask
        txa
        and #7
        sty keep
        tay
        lda bit_mask,y
        ldy keep
        pha
        txa
        lsr
        lsr
        lsr
        tax
        pla
        rts
keep    dta 0
.endp

.proc test_flag                 ; X = flag -> Z = clear
        jsr flag_mask
        and FLAGS,x
        rts
.endp

.zpvar pc .word
.zpvar arg .byte

pending_room   dta NONE         ; set by GOTO_ROOM, handled when scripts end
pending_column dta 0
pending_row    dta 0

; Runs the script at offset A = low, X = high; 0 means there is none.
; Scripts nest: a script may start a dialog whose options run scripts.
.proc run_script
        sta tmp
        txa
        ora tmp
        beq done
        lda pc
        pha
        lda pc+1
        pha
        lda tmp
        jsr set_pc
next    jsr fetch
        beq end                 ; OP_END
        jsr perform
        lda pending_room
        cmp #NONE
        beq next                ; changing rooms ends the script
        bne leave
end     jsr refresh_objects
leave   pla
        sta pc+1
        pla
        sta pc
done    rts

perform asl
        tax
        lda commands-1,x
        pha
        lda commands-2,x
        pha
        rts

commands
        dta a(do_if-1,do_jump-1,do_set_flag-1,do_clear_flag-1)
        dta a(do_set_var-1,do_add_var-1,do_move_item-1,do_say-1)
        dta a(do_walk-1,do_anim-1,do_wait-1,do_dialog-1)
        dta a(do_goto_room-1,do_end_game-1,do_sound-1)
.endp

.proc set_pc                    ; A = low, X = high byte of an offset
        sta pc
        txa
        clc
        adc #>ROOM_BLOCK
        sta pc+1
        rts
.endp

.proc fetch                     ; -> A and Z; keeps X
        ldy #0
        lda (pc),y
        inw pc
        cmp #0
        rts
.endp

.proc fetch_word                ; -> A = low, X = high
        jsr fetch
        pha
        jsr fetch
        tax
        pla
        rts
.endp

.proc do_if
        jsr fetch_word
        jsr eval_cond
        bcc do_jump
        jmp fetch_word          ; skip the address of the other branch
.endp

.proc do_jump
        jsr fetch_word
        jmp set_pc
.endp

.proc do_set_flag
        jsr fetch
        tax
        jsr flag_mask
        ora FLAGS,x
        sta FLAGS,x
        rts
.endp

.proc do_clear_flag
        jsr fetch
        tax
        jsr flag_mask
        eor #$ff
        and FLAGS,x
        sta FLAGS,x
        rts
.endp

.proc do_set_var
        jsr fetch
        tax
        jsr fetch
        sta VARS,x
        rts
.endp

.proc do_add_var                ; signed, stops at 0 and 255
        jsr fetch
        tax
        jsr fetch
        bmi negative
        clc
        adc VARS,x
        scc:lda #255
        sta VARS,x
        rts
negative
        clc
        adc VARS,x
        scs:lda #0
        sta VARS,x
        rts
.endp

.proc do_move_item
        jsr fetch
        tax
        jsr fetch
        sta ITEMS,x
        rts
.endp

.proc do_say
        jsr refresh_objects
        jsr fetch
        jmp say
.endp

.proc do_walk
        jsr refresh_objects
        jsr fetch
        tax
        jsr fetch
        tay
        lda #0
        sta walk_cancel
        jmp walk_to
.endp

; The hero plays one cycle and stands again. An NPC switches to a looping
; animation for good, or plays a one-shot animation and returns to the old one.
.proc do_anim
        jsr refresh_objects
        jsr turn                ; the hero comes back to this one
        jsr fetch
        sta actor
        jsr fetch
        sta arg
        ldx actor
        lda actor_anim,x
        sta old
        lda arg
        jsr change_animation
        ldx actor
        beq once
        ldy arg
        lda ANIM_LOOP,y
        bne done
once    jsr tick
        ldx actor
        lda actor_loops,x
        beq once
        lda old
        jsr change_animation
        ldx actor
        bne done
        stx actor_moving
done    rts
actor   dta 0
old     dta 0
.endp

.proc do_wait
        jsr refresh_objects
        jsr fetch
        beq done
        sta arg
@       jsr tick
        dec arg
        bne @-
done    rts
.endp

.proc do_sound                  ; does not wait for the end
        jsr fetch
        tax
        jmp play_sound
.endp

.proc do_goto_room
        jsr fetch
        sta pending_room
        jsr fetch
        sta pending_column
        jsr fetch
        sta pending_row
        rts
.endp

.proc do_end_game
        jsr refresh_objects
        jsr fetch
        ldx #MODE_ENDED
        jsr say_in_mode
        jsr finish_sound        ; while the hero is still in his place
        jmp new_game
.endp

; Changes rooms until no script asks for another change.
.proc change_rooms
        lda pending_room
        cmp #NONE
        beq done
        ldx #NONE
        stx pending_room
        pha
        lda ROOM_BLOCK+ROOM_EXIT
        ldx ROOM_BLOCK+ROOM_EXIT+1
        jsr run_script
        jsr finish_sound        ; while the old room is still on the screen
        lda pending_column
        ldx pending_row
        jsr place_hero
        pla
        jsr enter_room
        jmp change_rooms
done    rts
.endp

.proc enter_room                ; A = room
        jsr load_room
        lda ROOM_BLOCK+ROOM_ENTER
        ldx ROOM_BLOCK+ROOM_ENTER+1
        jmp run_script
.endp


; Handles a click on the hotspot in HOVER.
.proc use_hotspot
        lda HOVER
        sta spot
        lda VERB
        cmp #LOOK_VERB
        beq arrived             ; looking needs no walking
        lda #1
        sta walk_cancel
        lda spot
        jsr hotspot_ptr
        ldy #4
        lda (ptr),y
        tax
        iny
        lda (ptr),y
        tay
        jsr walk_to
        cmp #WALK_CANCELLED
        jeq done
        cmp #WALK_NO_ROUTE
        jeq default
        lda spot
        jsr hotspot_ptr
        ldy #6
        lda (ptr),y
        jsr face

arrived lda spot
        jsr hotspot_ptr
        ldy #10
        lda (ptr),y
        pha
        iny
        lda (ptr),y
        tay
        pla
        sta ptr
        tya
        ora ptr
        beq nothing             ; no rules
        tya
        clc
        adc #>ROOM_BLOCK
        sta ptr+1
next    ldy #0
        lda (ptr),y
        cmp #NONE
        beq nothing
        iny
        cmp #ANY_VERB
        bne exact
        lda VERB
        cmp #LOOK_VERB
        beq skip
        lda (ptr),y             ; without an item it matches any held one
        cmp #NONE
        beq item_ok
        bne check_item
exact   cmp VERB
        bne skip
check_item
        lda (ptr),y
        cmp HELD
        bne skip
item_ok ldy #3
        lda (ptr),y
        tax
        dey
        lda (ptr),y
        jsr eval_cond
        bcc skip
        ldy #5
        lda (ptr),y
        tax
        dey
        lda (ptr),y
        jsr run_script
        jmp finish
skip    lda ptr
        clc
        adc #6
        sta ptr
        scc:inc ptr+1
        jmp next

nothing lda VERB
        cmp #GO_VERB
        beq finish              ; the hero has come, there is nothing to add
default jsr default_answer
finish  jsr reset_orders
        lda #WALK_DONE
        sta walk_result
done    rts
spot    dta 0
.endp

.proc default_answer
        lda VERB
        ora #SHARED_TEXT
        jmp say
.endp
