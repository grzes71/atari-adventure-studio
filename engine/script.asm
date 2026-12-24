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
