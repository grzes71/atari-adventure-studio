; The player of the title screen's music, assembled on its own: the builder packs it, and the title
; screen unpacks it to where the rooms are later.

        opt h-
        icl 'abi.inc'

PLAYER_ZP_BASE = MUSIC_ZP

        org MUSIC_PLAYER
        icl 'player.asm'
PLAYER_END
        .if * > TITLE_SCREEN
        .error 'the player does not fit below the title screen'
        .endif
