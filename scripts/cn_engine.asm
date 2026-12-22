; Ducumon PA Chinese text engine (RGBDS v1.0.4 syntax)
; Bank 0x3D holds code; glyph bitmap data lives in later banks.
; Dynamic glyph tiles use VRAM slot tiles $A0-$DF (64 tiles, bank 0).

DEF hLoadedROMBank EQU $FFB8
DEF hUILayoutFlags EQU $FFF6
DEF hJoyHeld EQU $FFB4
DEF rP1 EQU $FF00
DEF rSVBK EQU $FF70
DEF rVBK EQU $FF4F
DEF rLCDC EQU $FF40
DEF rLY EQU $FF44
DEF wTileMap EQU $C3A0
DEF CACHE EQU $D980        ; 48 entries * 3 bytes, WRAM bank 2
DEF CURSOR EQU $D900       ; 1 byte
DEF NEXT_CN EQU $D901      ; next free tile for Chinese glyphs (grows up by 4)
DEF CACHE_FLAG EQU $D902   ; 1 byte
DEF NEXT_ASCII EQU $D903   ; next free tile for ASCII glyphs (grows down by 1)
DEF CACHE_STALE EQU $D904  ; 1 = completed message keeps its glyph tiles until the next textbox clear
DEF COMPACT_MODE EQU $D905 ; 0=auto, 1=compact 8px, 2=normal 16px
DEF GLYPH_TYPE EQU $D906   ; 0=1-tile glyph, 1=4-tile 16x16 glyph
DEF BOX_CLEAR_FLAG EQU $D907 ; 1 = clear the textbox attrs/markers before the next glyph
DEF GLYPH_MAP EQU $D880    ; 24-byte glyph-cell bitmap for window rows 12-17
DEF SCRATCH EQU $D910      ; 16 bytes scratch
DEF CN_TOP_PENDING EQU $D8C8 ; snapshot of top markers before pruning
DEF CN_ATTR_PTR EQU $D8F8  ; temporary window-attr map pointer
DEF CN_CHUNK_COUNT EQU $D8FA ; temporary chunk counter
DEF CN_CHUNK_DATA EQU $D8FB ; temporary candidate bits
DEF CN_TMP_MASK EQU $D8FC  ; temporary bit mask
DEF CN_USED_TILES EQU CN_TOP_PENDING ; 16-byte tile-use bitmap during cache keep
DEF CN_USED_MAX_COMPACT EQU CN_TOP_PENDING+16
DEF CN_USED_MIN_NORMAL EQU CN_TOP_PENDING+17
DEF CN_USED_REMAIN EQU CN_TOP_PENDING+18
DEF CN_USED_KEPT EQU CN_TOP_PENDING+19
DEF CN_USED_TMP_TILE EQU CN_TOP_PENDING+20
DEF COMPACT_BASE EQU 1792
DEF FONT_RESTORE_BANK EQU $30
DEF TITLE_RESTORE_ADDR EQU $749A
DEF FONT_RESTORE_ADDR EQU $789A

SECTION "cn_trampoline", ROM0[$3ED1]
CN_HOOK:
    ld a, [de]
    jp CN_ROW_SHIFT
CN_HOOK_AFTER_SHIFT:
    cp $50
    jr nz, .not_end
    ld b, h
    ld c, l
    pop hl
    ret
.not_end:
    cp $4D
    jp z, CN_PAGE_TRAMP
    cp $4E
    jp z, CN_NEXT_TRAMP
    cp $1E
    jp z, $1911
    cp $C1
    jr c, .check_special
    cp $C9
    jp c, CN_CHAR_TRAMP
    cp $DD
    jp z, CN_CHAR_TRAMP
    cp $EC
    jp z, CN_CHAR_TRAMP
    cp $CF
    jp z, CN_CHAR_TRAMP
.check_special:
    cp $57
    jp z, CN_DONE_TRAMP
    cp $58
    jp z, CN_PROMPT_TRAMP
    cp $5F
    jp z, CN_DEXEND_TRAMP
.normal:
    jp $1884

CN_CHAR_TRAMP:
    ld b, a                  ; prefix byte
    inc de                   ; point at second byte while original bank is mapped
    ld a, [de]
    ld c, a                  ; second byte
    ldh a, [hLoadedROMBank]
    push af
    ld a, $3D
    ldh [hLoadedROMBank], a
    ld [$2000], a
    ld a, b                  ; prefix
    ld b, c                  ; second byte
    jp CN_CHAR

CN_PAGE_TRAMP:
    push bc
    ld bc, CN_PAGE
    jr CN_SWITCH_BC

CN_NEXT_TRAMP:
    push bc
    ld bc, CN_NEXT
    jr CN_SWITCH_BC

CN_DONE_TRAMP:
    push bc
    ld bc, CN_DONE
    jr CN_SWITCH_BC

CN_PROMPT_TRAMP:
    push bc
    ld bc, CN_PROMPT
    jr CN_SWITCH_BC

CN_DEXEND_TRAMP:
    push bc
    ld bc, CN_DEXEND
    jr CN_SWITCH_BC

; Switch to the engine bank while preserving the caller's HL/DE, then jump to BC.
CN_SWITCH_BC:
    ldh a, [hLoadedROMBank]
    push af
    ld a, $3D
    ldh [hLoadedROMBank], a
    ld [$2000], a
    push bc
    ret

CN_ASCII_TRAMP:
    ld b, a
    ldh a, [hLoadedROMBank]
    push af
    ld a, $3D
    ldh [hLoadedROMBank], a
    ld [$2000], a
    ld a, b
    jp CN_ASCII

; Restore the game's original ROM bank from A and continue the text loop.
CN_RETURN_NEXT:
    ldh [hLoadedROMBank], a
    ld [$2000], a
    jp $1911

; Restore the game's bank, run the per-letter delay in ROM0, then continue.
CN_FINISH_CHAR:
    ldh [hLoadedROMBank], a
    ld [$2000], a
    call $372D
    jp $1911

; Turn the LCD off and restore a 64-tile 2bpp sheet ($A0-$DF).
; Two entry points: the original title sheet, or the stock font sheet.
CN_LCDOFF_RESTORE_TITLE:
    call $3E5E
    ld hl, TITLE_RESTORE_ADDR
    jr CN_RESTORE_COMMON

CN_LCDOFF_RESTORE_FONT:
    call $3E5E
    ld hl, FONT_RESTORE_ADDR

CN_RESTORE_COMMON:
    ldh a, [hLoadedROMBank]
    push af
    ld a, FONT_RESTORE_BANK
    ldh [hLoadedROMBank], a
    ld [$2000], a
    ld de, $8A00
    ld bc, $0400
.loop:
    ld a, [hli]
    ld [de], a
    inc de
    dec bc
    ld a, b
    or c
    jr nz, .loop
    ld a, 2
    ldh [rSVBK], a
    xor a
    ld [CACHE_FLAG], a       ; force a fresh glyph cache on the next text draw
    ld a, 1
    ldh [rSVBK], a
    pop af
    ldh [hLoadedROMBank], a
    ld [$2000], a
    ret

; Copy glyph bitmap data into VRAM bank 0 at tile $A0 + slot.
; Inputs: A = type (0 = ASCII 1 tile, nonzero = Chinese 4 tiles)
;         B = source ROM bank, HL = source address, E = VRAM slot (0..63)
; Interrupts must be disabled by caller; ROM bank is restored before return.
CN_COPY_ROM0:
    ld c, a
    di
    ldh a, [rLCDC]
    bit 7, a
    jr z, .lcd_off
.wait_vblank:
    ldh a, [rLY]
    cp 144
    jr nz, .wait_vblank
.lcd_off:
    ldh a, [hLoadedROMBank]
    push af
    ld a, b
    ldh [hLoadedROMBank], a
    ld [$2000], a
    ldh a, [rVBK]
    push af
    ld a, 1
    ldh [rVBK], a
    ld d, 0
    ld a, e
    add a, a
    rl d
    add a, a
    rl d
    add a, a
    rl d
    add a, a
    rl d
    ld e, a
    ld a, d
    add a, $80
    ld d, a                  ; DE = $8000 + tile*16
    ld b, 8
    ld a, c
    and a
    jr z, .copy
    ld b, 32
.copy:
    ld a, [hli]
    ld [de], a
    inc de
    ld [de], a
    inc de
    dec b
    jr nz, .copy
    pop af
    ldh [rVBK], a
    pop af
    ldh [hLoadedROMBank], a
    ld [$2000], a
    ei
    ret

SECTION "cn_engine", ROMX[$4000], BANK[$3D]

; Reset cache metadata. Must be called with SVBK=2.
CN_CACHE_RESET:
    ld hl, CACHE
    ld b, 144
    ld a, $FF
.reset:
    ld [hli], a
    dec b
    jr nz, .reset
    xor a
    ld [CURSOR], a
    xor a
    ld [NEXT_CN], a
    ld a, $80
    ld [NEXT_ASCII], a
    ld a, $A5
    ld [CACHE_FLAG], a
    xor a
    ld [CACHE_STALE], a
    ld [COMPACT_MODE], a
    ret


CN_CHAR:
    cp $C8
    jr z, .cp0
    cp $DD
    jr z, .cp1
    cp $EC
    jr z, .cp2
    cp $CF
    jr z, .p7
    sub $C1                  ; normal 16x16 page 0..6
    jr .normal
.p7:
    ld a, 7
    jr .normal
.cp0:
    xor a
    jr .compact
.cp1:
    ld a, 1
    jr .compact
.cp2:
    ld a, 2
.compact:
    ld c, b                  ; second byte
    add a, 8                 ; compact glyph ids start at 2048 (0x0800)
    ld b, a
    jp CN_CGLYPH
.normal:
    ld c, b                  ; second byte
    ld b, a                  ; normal page
    ld a, c
    add a, 128
    ld c, a
    jr nc, .no_carry
    inc b
.no_carry:
    jp CN_GLYPH

CN_CGLYPH:
    ; The normal battle menu (text box ID $0B) prints its first row as
    ; "战斗精灵" from row 14, col 10.  Leave one blank tile before "精" so
    ; the four commands read as distinct options, aligned with the second
    ; row "背包 逃跑":
    ;       战斗 精灵
    ;       背包 逃跑
    ; The right-column cursor is moved to this gap in build_full.py.
    ldh a, [rSVBK]
    push af
    ld a, 1
    ldh [rSVBK], a
    ld a, [$D128]             ; wTextBoxID
    cp $0B                    ; BATTLE_MENU_TEMPLATE
    jr nz, .battle_gap_done
    ld a, h
    cp $C4
    jr nz, .battle_gap_done
    ld a, l
    cp $C4                    ; row 14, column 12: start of "精"
    jr nz, .battle_gap_done
    call CN_CLEAR_BOX_ATTRS   ; drop stale bank-1 attrs (cursor uses tile $ED)
    inc hl                    ; skip the cell, leaving it blank
.battle_gap_done:
    pop af
    ldh [rSVBK], a
    push de
    push hl
    push bc
    ld a, 2
    ldh [rSVBK], a
    ld a, 1
    ld [COMPACT_MODE], a
    xor a
    ld [GLYPH_TYPE], a
    ld a, c
    ld [SCRATCH + 0], a
    ld a, b
    ld [SCRATCH + 1], a
    ld a, l
    ld [SCRATCH + 3], a
    ld a, h
    ld [SCRATCH + 4], a
    call CN_CHECK_BOX_CLEAR
    ld a, [CACHE_FLAG]
    cp $A5
    jr z, .cache_ready
    call CN_TEXT_START_DELAY
    call CN_INIT_GLYPH_STATE
    call CN_CHECK_BOX_CLEAR
    call CN_CACHE_RESET
.cache_ready:
    ld a, 1
    ld [COMPACT_MODE], a
    ld hl, CACHE
    ld d, 48
    ld e, 0
.search:
    ld a, [hli]
    cp c
    jr nz, .skip
    ld a, [hl]
    cp b
    jr z, .found
.skip:
    inc hl
    inc hl
    jr .next
.next:
    inc e
    dec d
    jr nz, .search
    ld a, [CURSOR]
    ld e, a
    inc a
    cp 48
    jr c, .cursor_ok
    xor a
.cursor_ok:
    ld [CURSOR], a
    ld hl, CACHE
    ld a, e
    add a, e
    add a, e
    add a, l
    ld l, a
    ld a, 0
    adc a, h
    ld h, a
    ld a, [SCRATCH + 0]
    ld [hli], a
    ld a, [SCRATCH + 1]
    ld [hli], a
    ld a, [NEXT_ASCII]
    ld [hl], a
    ld e, a
    inc a
    ld [NEXT_ASCII], a
    jr .got_slot
.found:
    inc hl
    ld e, [hl]
.got_slot:
    ld a, [SCRATCH + 3]
    ld l, a
    ld a, [SCRATCH + 4]
    ld h, a
    call CN_WAIT_VBLANK
    ldh a, [rVBK]
    push af
    di
    ld a, 1
    ldh [rVBK], a
    call CN_ATTR_CELL
    pop af
    ldh [rVBK], a
    ei
    ld a, e
    ld d, a
    ld [hli], a
    ld a, 1
    ldh [rSVBK], a
    pop bc
    pop hl
    push hl
    call CN_LOAD_VRAM
    pop hl
    add a, l
    ld l, a
    jr nc, .no_carry
    inc h
.no_carry:
    pop de
    pop af
    jp CN_FINISH_CHAR

CN_ASCII:
    cp $80
    jr c, .low_ascii
    sub $80
    ld c, a
    ld b, 0
    jr CN_GLYPH
.low_ascii:
    push af
    ld a, h
    cp $C4
    jr nz, .low_ok
    ld a, l
    cp $B9
    jr nz, .low_ok
    ld hl, sp+4
    ld a, $A5
    ld [hli], a
    ld a, $C4
    ld [hl], a
    call CN_CLEAR_BOX_ATTRS
    ld hl, $C4A5
.low_ok:
    pop af
    ld [hli], a
    pop af
    jp CN_FINISH_CHAR
    ; fall through

; Inputs: BC = glyph id (0-127 ASCII, >=128 Chinese), HL = tilemap dest, DE = text ptr.
; Stack on entry: saved original ROM bank (AF).
CN_GLYPH:
    ; The Pokedex height/weight attributes are repaired after the description
    ; text has finished, from CN_DEX_INFO_AFTER_TEXT_HOOK.  Do not run that
    ; repair from this glyph draw path: its VBlank waits run on the text
    ; engine's return stack.
    ; Standard dialogue starts at row 14; our 16px glyphs need to start one
    ; row higher so two lines fit inside the text box.
    ld a, h
    cp $C4
    jr nz, .row_ok
    ld a, l
    cp $B9
    jr nz, .row_ok
    push af
    ld hl, sp+4
    ld a, $A5
    ld [hli], a
    ld a, $C4
    ld [hl], a
    pop af
    call CN_CLEAR_BOX_ATTRS
    ld hl, $C4A5
.row_ok:
    push de
    push hl
    push bc
    ld a, 2
    ldh [rSVBK], a
    ld a, b
    or a
    jr nz, .set_normal_mode
    ld a, c
    cp 128
    jr c, .set_ascii_type
.set_normal_mode:
    ld a, 2
    ld [COMPACT_MODE], a
    ld a, 1
    ld [GLYPH_TYPE], a
    jr .mode_done
.set_ascii_type:
    xor a
    ld [GLYPH_TYPE], a
.mode_done:
    ld a, c
    ld [SCRATCH + 0], a
    ld a, b
    ld [SCRATCH + 1], a
    ld a, l
    ld [SCRATCH + 3], a
    ld a, h
    ld [SCRATCH + 4], a

    call CN_CHECK_BOX_CLEAR
    ld a, [CACHE_FLAG]
    cp $A5
    jr z, .cache_ready
    call CN_TEXT_START_DELAY
    call CN_INIT_GLYPH_STATE
    call CN_CHECK_BOX_CLEAR
    call CN_CACHE_RESET
.cache_ready:
    ld a, [GLYPH_TYPE]
    or a
    jr z, .mode_ok
    ld a, 2
    ld [COMPACT_MODE], a
.mode_ok:

    ; ---- cache lookup (48 entries * 3 bytes) ----
    ld hl, CACHE
    ld d, 48
    ld e, 0
.search:
    ld a, [hli]              ; glyph lo
    cp c
    jr nz, .skip
    ld a, [hl]               ; glyph hi
    cp b
    jr z, .found
.skip:
    inc hl                   ; skip hi
    inc hl                   ; skip slot
    jr .next
.next:
    inc e
    dec d
    jr nz, .search

    ; ---- allocate a new entry ----
    ld a, [CURSOR]
    ld e, a
    inc a
    cp 48
    jr c, .cursor_ok
    xor a
.cursor_ok:
    ld [CURSOR], a
    ld hl, CACHE
    ld a, e
    add a, e
    add a, e
    add a, l
    ld l, a
    ld a, 0
    adc a, h
    ld h, a
    ld a, [SCRATCH + 0]
    ld [hli], a
    ld a, [SCRATCH + 1]
    ld [hli], a
    ; choose VRAM slot
    ld a, [SCRATCH + 1]
    or a
    jr nz, .alloc_cn
    ld a, [SCRATCH + 0]
    cp 128
    jr nc, .alloc_cn
    ; ASCII: next free tile
    ld a, [NEXT_ASCII]
    ld c, a
    inc a
    ld [NEXT_ASCII], a
    jr .store_slot
.alloc_cn:
    ; Chinese: 4 tiles from the high end of bank1 tile space
    ld a, [NEXT_CN]
    sub 4
    ld c, a
    ld [NEXT_CN], a
.store_slot:
    ld [hl], c               ; entry slot
    ld e, c
    ld a, c
    ld d, a                  ; tile id base
    jr .have_slot
.found:
    inc hl                   ; point at slot byte
    ld e, [hl]
    ld a, e
    ld d, a
.have_slot:

    ; ---- write tile ids to wTileMap ----
    ld a, [SCRATCH + 3]
    ld l, a
    ld a, [SCRATCH + 4]
    ld h, a
    ld a, [SCRATCH + 1]
    or a
    jr nz, .wt_cn
    ld a, [SCRATCH + 0]
    cp 128
    jr c, .wt_ascii
.wt_cn:
    call CN_WAIT_VBLANK
    ldh a, [rVBK]
    push af
    di
    ld a, 1
    ldh [rVBK], a
    call CN_ATTR_CELL
    inc hl
    call CN_ATTR_CELL
    ld a, l
    add a, 19
    ld l, a
    jr nc, .attr_nc
    inc h
.attr_nc:
    call CN_ATTR_CELL
    inc hl
    call CN_ATTR_CELL
    pop af
    ldh [rVBK], a
    ei
    ld a, [SCRATCH + 3]
    ld l, a
    ld a, [SCRATCH + 4]
    ld h, a
    ld a, d
    ld [hli], a
    inc a
    ld [hl], a
    ld a, l
    add a, 19
    ld l, a
    jr nc, .wt_nc
    inc h
.wt_nc:
    ld a, d
    add a, 2
    ld [hli], a
    inc a
    ld [hl], a
    jr .wt_done
.wt_ascii:
    call CN_WAIT_VBLANK
    ldh a, [rVBK]
    push af
    di
    ld a, 1
    ldh [rVBK], a
    call CN_ATTR_CELL
    pop af
    ldh [rVBK], a
    ei
    ld a, d
    ld [hli], a
.wt_done:
    ld a, 1
    ldh [rSVBK], a

    ; ---- load glyph into VRAM ----
    pop bc                   ; glyph id
    pop hl                   ; dest
    push hl                  ; keep dest for after load
    call CN_LOAD_VRAM        ; uses BC, D (tile id base); E gets slot
    pop hl
    add a, l
    ld l, a
    jr nc, .no_hl_carry
    inc h
.no_hl_carry:
    pop de
    pop af                   ; original ROM bank
    jp CN_FINISH_CHAR

; Choose glyph source bank/address and call CN_COPY_ROM0.
; Inputs: BC = glyph id, D = tile id base. Interrupts are disabled.
CN_LOAD_VRAM:
    ld a, d
    ld e, a                  ; VRAM slot
    ld a, 2
    ldh [rSVBK], a
    ld a, c
    ld [SCRATCH + 0], a
    ld a, b
    ld [SCRATCH + 1], a
    ld a, e
    ld [SCRATCH + 2], a      ; slot
    ld a, [GLYPH_TYPE]
    ld [SCRATCH + 3], a      ; type
    ld hl, GlyphSegments
.seg_loop:
    ld a, [hli]
    ld [SCRATCH + 4], a      ; bank
    ld a, [hli]
    ld [SCRATCH + 5], a      ; base lo
    ld a, [hli]
    ld [SCRATCH + 6], a      ; base hi
    ld a, [hli]
    ld e, a                  ; count lo
    ld a, [hli]
    ld d, a                  ; count hi
    ld a, [SCRATCH + 1]
    cp d
    jr c, .seg_fits
    jr nz, .seg_next
    ld a, [SCRATCH + 0]
    cp e
    jr c, .seg_fits
.seg_next:
    ld a, [SCRATCH + 0]
    sub e
    ld [SCRATCH + 0], a
    ld a, [SCRATCH + 1]
    sbc a, d
    ld [SCRATCH + 1], a
    jr .seg_loop
.seg_fits:
    ld a, [SCRATCH + 5]
    ld l, a
    ld a, [SCRATCH + 6]
    ld h, a
    ld a, [SCRATCH + 0]
    ld c, a
    ld a, [SCRATCH + 1]
    ld b, a
    sla c
    rl b
    sla c
    rl b
    sla c
    rl b
    sla c
    rl b
    sla c
    rl b
    ld a, l
    add a, c
    ld l, a
    ld a, h
    adc a, b
    ld h, a
    ld a, [SCRATCH + 4]
    ld b, a                  ; source bank
    ld a, [SCRATCH + 2]
    ld e, a                  ; VRAM slot
    ld a, [SCRATCH + 3]
    ld c, a                  ; type
    ld a, 1
    ldh [rSVBK], a
    ld a, c
    call CN_COPY_ROM0
    ld a, c
    inc a                    ; 1 tile for ASCII, 2 for Chinese
    ret

; Always two tile rows per newline for Chinese glyphs.
CN_NEXT:
    pop af                   ; saved original ROM bank
    pop bc                   ; discard saved original BC
    ld b, a                  ; keep the ROM bank for the return
    pop hl                   ; saved destination
    ldh a, [hUILayoutFlags]
    bit 2, a
    ld c, 40
    jr z, .add_rows
    ld c, 20
.add_rows:
    ld a, l
    add a, c
    ld l, a
    jr nc, .no_carry
    inc h
.no_carry:
    push hl
    ld a, b
    jp CN_RETURN_NEXT

; Compact newline: follow the game's hUILayoutFlags (1 or 2 tile rows).
CN_CNEXT:
    pop bc                   ; B = saved ROM bank, C = flags byte of AF
    pop hl                   ; saved destination
    ldh a, [hUILayoutFlags]
    bit 2, a
    ld c, 40
    jr z, .two_rows
    ld c, 20
.two_rows:
    ld a, l
    add a, c
    ld l, a
    jr nc, .no_carry
    inc h
.no_carry:
    push hl
    ld a, b
    jp CN_RETURN_NEXT

; Clear the 3-line text area and restart at row 12, col 1.
CN_PAGE:
    pop bc                   ; B = saved original ROM bank, C = flags
    pop af                   ; discard saved original BC
    push bc                  ; keep the bank value safe across the wait
.wait_release:
    ld a, $10
    ldh [rP1], a
    nop
    nop
    nop
    nop
    ldh a, [rP1]
    cpl
    and $03
    jr nz, .wait_release
.wait_press:
    ld a, $10
    ldh [rP1], a
    nop
    nop
    nop
    nop
    ldh a, [rP1]
    cpl
    and $03
    jr z, .wait_press
.wait_release2:
    ld a, $10
    ldh [rP1], a
    nop
    nop
    nop
    nop
    ldh a, [rP1]
    cpl
    and $03
    jr nz, .wait_release2
    ld a, $30
    ldh [rP1], a
    ld hl, $C4A5             ; coord 1, 13
    ld c, 4
.clear_row:
    ld b, 18
.clear_col:
    ld a, $7F
    ld [hli], a
    dec b
    jr nz, .clear_col
    dec c
    jr z, .clear_done
    inc hl                   ; skip border column 19
    inc hl                   ; skip border column 0 of the next row
    jr .clear_row
.clear_done:
    call CN_CLEAR_BOX_ATTRS
    ld a, 2
    ldh [rSVBK], a
    call CN_CACHE_RESET_KEEP_TOP
    ld a, 1
    ldh [rSVBK], a
    pop bc                   ; original bank
    pop hl                   ; discard the old destination
    ld hl, $C4A5             ; coord 1, 13
    push hl
    ld a, b
    jp CN_RETURN_NEXT

; Reset cache metadata, then hand control back to the original handler.
CN_DONE:
    pop af
    pop bc
    push af
    push bc
    push de
    push hl
    ld a, 2
    ldh [rSVBK], a
    ld a, 1
    ld [CACHE_STALE], a
    ld [BOX_CLEAR_FLAG], a
    ldh [rSVBK], a
    pop hl
    pop de
    pop bc
    pop af
    ld de, $19D6
    jp CN_FINISH_TERM

CN_PROMPT:
    pop af
    pop bc
    push af
    push bc
    push de
    push hl
    ld a, 2
    ldh [rSVBK], a
    ld a, 1
    ld [CACHE_STALE], a
    ld [BOX_CLEAR_FLAG], a
    ldh [rSVBK], a
    pop hl
    pop de
    pop bc
    pop af
    ld de, $19BE
    jp CN_FINISH_TERM

CN_DEXEND:
    pop af
    pop bc
    push af
    push bc
    push de
    push hl
    ld a, 2
    ldh [rSVBK], a
    call CN_CACHE_RESET_KEEP_TOP
    ld a, 1
    ld [BOX_CLEAR_FLAG], a
    ldh [rSVBK], a
    pop hl
    pop de
    pop bc
    pop af
    call CN_FIX_DEX_ATTRS
    jp CN_FINISH_DEXEND

; The Pokedex height/weight numbers use the CGB pokedex font in VRAM bank1.
; Dynamic 16x16 Chinese glyph tiles for the description reuse that bank and
; the same tile-ID range, replacing the digit bitmaps.  Send only the numeric
; cells to the stock bank0 font; the Ht/Wt labels and the unit glyphs stay in
; bank1, below the dynamic glyph tile range.  Called from the ROM0 hook after
; the description text has finished.  Preserves AF, BC, DE, HL, rSVBK, rVBK.
CN_FIX_DEX_ATTRS:
    push af
    push bc
    push de
    push hl
    ; Drop stale top-screen glyph markers left by the previous Pokedex panel
    ; (sprite and stock-number cells), then make sure the height/weight number
    ; cells are never marked as Chinese glyph cells.
    ldh a, [rSVBK]
    ld c, a                    ; keep the callers' WRAM bank in C (BC is preserved)
    ld a, 2
    ldh [rSVBK], a
    call CN_PRUNE_TOP_MARKERS
    ld hl, GLYPH_MAP + 25       ; row 6, cols 12-15 (height digits)
    ld a, [hl]
    and $0F
    ld [hl], a
    ld hl, GLYPH_MAP + 26       ; row 6, col 16
    ld a, [hl]
    and $FE
    ld [hl], a
    ld hl, GLYPH_MAP + 33       ; row 8, cols 11-15 (weight digits)
    ld a, [hl]
    and $07
    ld [hl], a
    ld hl, GLYPH_MAP + 34       ; row 8, col 16 (keep col 17 unit marker)
    ld a, [hl]
    and $FE
    ld [hl], a
    ld a, c
    ldh [rSVBK], a
    ldh a, [rVBK]
    push af
    call CN_WAIT_VBLANK
    ld a, 1
    ldh [rVBK], a
    ld hl, $9CCC              ; window row 6, columns 12-16 (height digits)
    ld b, 5
.height_loop:
    res 3, [hl]
    inc hl
    dec b
    jr nz, .height_loop
    ld hl, $9D0B              ; window row 8, columns 11-16 (weight digits)
    ld b, 6
.weight_loop:
    res 3, [hl]
    inc hl
    dec b
    jr nz, .weight_loop
    ld hl, $9CC9              ; height labels: row 6, columns 9-10
    ld b, 2
.height_label_loop:
    set 3, [hl]
    inc hl
    dec b
    jr nz, .height_label_loop
    ld hl, $9D09              ; weight labels: row 8, columns 9-10
    ld b, 2
.weight_label_loop:
    set 3, [hl]
    inc hl
    dec b
    jr nz, .weight_label_loop
    ld hl, $9D11              ; unit glyphs: row 8, columns 17-18
    ld b, 2
.unit_loop:
    set 3, [hl]
    inc hl
    dec b
    jr nz, .unit_loop
    pop af
    ldh [rVBK], a
    pop hl
    pop de
    pop bc
    pop af
    ei
    ret

; Set VRAM bank1 attribute bit3 for the window-map cell corresponding to the
; wTileMap address in HL. Preserves AF, BC, DE, HL.
CN_WAIT_VBLANK:
    ; Wait near the bottom of the visible screen with interrupts enabled, then
    ; block the VBlank handler only for the short final wait and the VRAM write.
    ldh a, [rLY]
    cp 143
    jr c, CN_WAIT_VBLANK
    di
.wait_vblank:
    ldh a, [rLY]
    cp 144
    jr c, .wait_vblank
    ret

; Give the game's pending VBlank window-map/attribute transfer time to run
; before we start drawing a new text page. Preserves AF, BC, DE, HL.
CN_TEXT_START_DELAY:
    push af
    push bc
    push de
    push hl
    ei
    ld c, 3
    call $3552
    pop hl
    pop de
    pop bc
    pop af
    ret

; Clear textbox attrs/markers once when a new text block starts in the
; standard textbox. Preserves AF, BC, DE, HL. Must be called with SVBK=2.
CN_CHECK_BOX_CLEAR:
    push af
    push bc
    push de
    push hl
    ld a, [BOX_CLEAR_FLAG]
    and a
    jr z, .skip
    ld a, h
    cp $C4
    jr nz, .check_c5
    ld a, l
    cp $A4
    jr nc, .do_clear
    jr .not_bottom
.check_c5:
    cp $C5
    jr nz, .not_bottom
    ld a, l
    cp $08
    jr nc, .not_bottom
.do_clear:
    call CN_CLEAR_BOX_ATTRS
    xor a
    ld [BOX_CLEAR_FLAG], a
    jr .maybe_reset_cache
.not_bottom:
    ; A menu glyph above the textbox: keep the pending clear only if the old
    ; textbox still has dynamic glyph tiles in its bottom tile buffer.
    ld hl, $C490
    ld b, 120
.scan:
    ld a, [hli]
    cp $80
    jr nc, .skip
    dec b
    jr nz, .scan
    call CN_CLEAR_BOX_ATTRS
    xor a
    ld [BOX_CLEAR_FLAG], a
.maybe_reset_cache:
    ld a, [CACHE_STALE]
    and a
    jr z, .skip
    call CN_CACHE_RESET_KEEP_TOP
.skip:
    pop hl
    pop de
    pop bc
    pop af
    ret

; Clear the bottom-chunk glyph marker bitmap and require a fresh textbox clear.
; Preserves AF, BC, DE, HL. Must be called with SVBK=2.
CN_INIT_GLYPH_STATE:
    push af
    push bc
    push de
    push hl
    call CN_CLEAR_MARKERS_REGION
    ld a, 1
    ld [BOX_CLEAR_FLAG], a
    pop hl
    pop de
    pop bc
    pop af
    ret

; Clear all bottom-textbox markers and drop top-row markers only for cells whose
; window tile is no longer a dynamic glyph. This keeps persistent top-screen
; text (save info, menus, keyboards) while removing stale menu markers.
; Preserves AF, BC, DE, HL. Must be called with SVBK=2.
CN_CLEAR_MARKERS_REGION:
    push af
    push bc
    push de
    push hl
    ld hl, GLYPH_MAP + 48
    ld b, 24
    xor a
.clear_bottom:
    ld [hli], a
    dec b
    jr nz, .clear_bottom
    call CN_PRUNE_TOP_MARKERS
    pop hl
    pop de
    pop bc
    pop af
    ret

; Scan window rows 0-11 in the tile buffer at $C3A0. Any marker bit whose cell
; now holds a non-glyph tile (< $80) is removed. Preserves AF, BC, DE, HL.
; Must be called with SVBK=2.
CN_PRUNE_TOP_MARKERS:
    push af
    push bc
    push de
    push hl
    ; Snapshot the current top marker bytes so cells that are about to lose
    ; their marker can also have their VRAM bank attribute bit cleared.
    ld hl, GLYPH_MAP
    ld de, CN_TOP_PENDING
    ld b, 48
.copy_pending:
    ld a, [hli]
    ld [de], a
    inc de
    dec b
    jr nz, .copy_pending
    ld hl, $C3A0
    ld de, GLYPH_MAP
    ld b, 12
.row:
    push bc
    ld b, $01
    ld c, 20
.col:
    ld a, [de]
    and b
    jr z, .next
    ld a, [hl]
    cp $80
    jr nc, .next
    ld a, [de]
    xor b
    ld [de], a
.next:
    inc hl
    ld a, b
    rlca
    ld b, a
    jr nc, .no_inc
    inc de
.no_inc:
    dec c
    jr nz, .col
    inc de
    inc de
    pop bc
    dec b
    jr nz, .row
    call CN_CLEAR_PRUNED_ATTRS
    pop hl
    pop de
    pop bc
    pop af
    ret

; For cells whose marker was removed, clear bit 3 of their window attribute
; byte so they stop showing VRAM bank1 data. Pending bits are processed in
; eight-column chunks; only chunks with candidates wait for VBlank.
CN_CLEAR_PRUNED_ATTRS:
    push af
    push bc
    push de
    push hl
    xor a
    ld [CN_ATTR_PTR], a
    ld a, $9C
    ld [CN_ATTR_PTR + 1], a
    ld a, 48
    ld [CN_CHUNK_COUNT], a
    ld hl, CN_TOP_PENDING
    ld de, GLYPH_MAP
.chunk_loop:
    ld a, [de]
    cpl
    and [hl]
    jr z, .skip_chunk
    ld [CN_CHUNK_DATA], a
    ld a, [CN_ATTR_PTR]
    ld c, a
    ld a, [CN_ATTR_PTR + 1]
    ld b, a
    push hl
    push de
    ldh a, [rVBK]
    push af
    call CN_WAIT_VBLANK
    ld a, 1
    ldh [rVBK], a
    ld a, 1
    ld [CN_TMP_MASK], a
    ld e, 8
.bit_loop:
    ld a, [CN_TMP_MASK]
    ld d, a
    ld a, [CN_CHUNK_DATA]
    and d
    jr z, .bit_skip
    ld a, [bc]
    and $F7
    ld [bc], a
.bit_skip:
    inc bc
    ld a, [CN_TMP_MASK]
    add a, a
    ld [CN_TMP_MASK], a
    dec e
    jr nz, .bit_loop
    ld a, c
    ld [CN_ATTR_PTR], a
    ld a, b
    ld [CN_ATTR_PTR + 1], a
    pop af
    ldh [rVBK], a
    pop de
    pop hl
    ei
    jr .next_marker
.skip_chunk:
    ld a, [CN_ATTR_PTR]
    add a, 8
    ld [CN_ATTR_PTR], a
    ld a, [CN_ATTR_PTR + 1]
    adc a, 0
    ld [CN_ATTR_PTR + 1], a
.next_marker:
    inc hl
    inc de
    ld a, [CN_CHUNK_COUNT]
    dec a
    ld [CN_CHUNK_COUNT], a
    jr nz, .chunk_loop
    pop hl
    pop de
    pop bc
    pop af
    ret

CN_ATTR_CELL:
    push af
    push bc
    push de
    push hl
    ld a, l
    sub $A0
    ld e, a
    ld a, h
    sbc $C3
    ld d, a
    sla e
    rl d
    ld hl, AttrLut
    add hl, de
    ld e, [hl]
    inc hl
    ld d, [hl]
    ld a, $08
    ld [de], a
    ; Mark any window-map cell (rows 0-17) that now contains a dynamic glyph.
    ld a, d
    sub $9C
    cp 3
    jr nc, .no_mark
    ld h, a
    ld l, e
    ld a, l
    and $07
    ld b, a
    srl h
    rr l
    srl h
    rr l
    srl h
    rr l
    ld a, l
    add a, GLYPH_MAP & $FF
    ld l, a
    ld h, GLYPH_MAP >> 8
    ld a, b
    ld de, CN_BIT_MASK
    add a, e
    ld e, a
    jr nc, .mask_nc
    inc d
.mask_nc:
    ld a, [de]
    or [hl]
    ld [hl], a
.no_mark:
    pop hl
    pop de
    pop bc
    pop af
    ret

; Clear window attribute bits for the four-row text box interior.
; Preserves AF, BC, DE, HL.
CN_CLEAR_BOX_ATTRS:
    push af
    push bc
    push de
    push hl
    ; Drop the cached glyph-cell markers for the bottom window chunk.
    ldh a, [rSVBK]
    ld b, a
    ld a, 2
    ldh [rSVBK], a
    call CN_CLEAR_MARKERS_REGION
    ld a, b
    ldh [rSVBK], a
    call CN_WAIT_VBLANK
    ldh a, [rVBK]
    push af
    di
    ld a, 1
    ldh [rVBK], a
    ld hl, $C4A4
    ld de, $9DA0
    ld b, 4
.row:
    ld c, 20
.col:
    ld a, [hli]
    cp $80
    jr nc, .keep
    xor a
    ld [de], a
.keep:
    inc de
    dec c
    jr nz, .col
    ld a, e
    add a, 12
    ld e, a
    jr nc, .no_carry
    inc d
.no_carry:
    dec b
    jr nz, .row
    pop af
    ldh [rVBK], a
    ei
    pop hl
    pop de
    pop bc
    pop af
    ret

AttrLut:
    INCBIN "attr_lut.bin"

CN_BIT_MASK:
    db $01, $02, $04, $08, $10, $20, $40, $80

; Glyph data segments: db bank; dw cpu_base; dw count
GlyphSegments:
    db $3E
    dw $4000
    dw 512
    db $3F
    dw $4000
    dw 512
    db $38
    dw $629D
    dw 235
    db $34
    dw $4E2B
    dw 397
    db $35
    dw $461C
    dw 462
    db $3A
    dw $5FAF
    dw 256
    db $3B
    dw $623A
    dw 116
    db $37
    dw $7162
    dw 116
    db $36
    dw $7860
    dw 61
    db $33
    dw $7BDF
    dw 33
    db $32
    dw $7412
    dw 95
    db $30
    dw $7C9A
    dw 27
    db $FF
    dw $0000
    dw 0

SECTION "cn_scroll", ROMX[$70C0], BANK[$3B]
; Called after an unprompted intro text page: invalidate the glyph cache before
; waiting for A, so the next page can reuse VRAM slots without overflow.
CN_SCROLL_RESET:
    ; Draw the compact Chinese "press A" prompt using the still-valid page cache.
    ld hl, $C4FC
    ld de, CN_PROMPT_TEXT
    call $187A
    ld a, 2
    ldh [rSVBK], a
    xor a
    ld [CACHE_FLAG], a
    ld a, 1
    ldh [rSVBK], a
    jp $36BF

; The first intro text page is drawn while a background tile animation is still
; running; wait for it to settle before printing.
CN_PAGE1_DELAY:
    push de
    push hl
    ld c, 60
    call $3552
    pop hl
    pop de
    jp $187A

; Encoded compact prompt "按A继续" + $50, filled in by build_full.py.
CN_PROMPT_TEXT:
    ds 16

SECTION "cn_title_clean", ROMX[$7100], BANK[$3B]
; Called with the LCD off after the boot warning, just before the title screen
; turns the LCD back on. Clear stale glyph markers and VRAM bank-attribute bits
; so the following BG/window setup does not inherit bank1 selections.
CN_TITLE_TRANSITION_CLEAN:
    push af
    push bc
    push de
    push hl
    ld a, 2
    ldh [rSVBK], a
    xor a
    ld hl, GLYPH_MAP
    ld b, 72
.clear_markers:
    ld [hli], a
    dec b
    jr nz, .clear_markers
    ld a, 1
    ldh [rSVBK], a
    ldh a, [rVBK]
    push af
    ld a, 1
    ldh [rVBK], a
    ld hl, $9C00
    ld bc, 18 * 32
.clear_win:
    ld a, [hl]
    and $F7
    ld [hl+], a
    dec bc
    ld a, b
    or c
    jr nz, .clear_win
    ld hl, $9800
    ld bc, 18 * 32
.clear_bg:
    ld a, [hl]
    and $F7
    ld [hl+], a
    dec bc
    ld a, b
    or c
    jr nz, .clear_bg
    pop af
    ldh [rVBK], a
    pop hl
    pop de
    pop bc
    pop af
    jp $3E78
CN_TITLE_TRANSITION_CLEAN_END:

; New-text-block row shift and <LINE> handling in ROM0 code caves.
SECTION "cn_row_shift", ROM0[$0080]
CN_ROW_SHIFT:
    cp $4F
    jp z, CN_LINE_TOKEN
    ld b, a
    ld a, h
    cp $C4
    jr nz, .done
    ld a, l
    cp $B9
    jr nz, .done
    ; The saved copy on the stack can be stale after Paragraph/Page reset the
    ; cursor directly to row 14.  Always replace it with the 16px row-13 start.
    pop hl
    ld hl, $C4A5
    push hl
    call CN_SET_BOX_CLEAR
.done:
    ld a, b
    jp CN_HOOK_AFTER_SHIFT

SECTION "cn_line_token", ROM0[$11C8]
CN_LINE_TOKEN:
    pop hl
    ld hl, $C4CD
    push hl
    jp $1911

SECTION "cn_set_box_clear", ROM0[$11D0]
; Mark that the next glyph in the standard textbox must clear all cached glyph
; markers. Preserves B/DE/HL; A and C are scratch.
CN_SET_BOX_CLEAR:
    ldh a, [rSVBK]
    ld c, a
    ld a, 2
    ldh [rSVBK], a
    dec a
    ld [BOX_CLEAR_FLAG], a
    ld a, c
    ldh [rSVBK], a
    ret

SECTION "cn_finish_term", ROM0[$0028]
; Restore the original bank from A, then jump to the address in DE.
; The terminal handlers use this because switching banks inside the switchable
; window would otherwise unmap the code that performs the final jump.
CN_FINISH_TERM:
    ldh [hLoadedROMBank], a
    ld [$2000], a
    push de
    ret

SECTION "cn_dex_cache_invalidate", ROM0[$002F]
; ShowPokedexDataInternal reloads its font/sprite data on every entry.  Force
; the glyph cache to be reinitialised before it draws the name/height-weight
; labels, otherwise a second visit reuses cached glyph tiles whose VRAM
; contents were overwritten while the screen was away.
CN_DEX_CACHE_INVALIDATE:
    push af
    ld a, 2
    ldh [rSVBK], a
    xor a
    ld [CACHE_FLAG], a
    ld a, 1
    ldh [rSVBK], a
    pop af
    jp $447E

SECTION "cn_finish_dexend", ROM0[$0068]
; Restore the original bank, then resume the game's own <DEXEND> handler while
; keeping DE (the current text pointer) intact.
CN_FINISH_DEXEND:
    ldh [hLoadedROMBank], a
    ld [$2000], a
    jp $19BA

SECTION "cn_scroll_hook_rom0", ROM0[$0070]
; Replace the first instruction of ScrollTextUpOneLine with a jump here.
; Save the caller's ROM bank, map the engine bank, and let the engine shift
; the glyph markers before the original routine copies the text rows upward.
CN_SCROLL_HOOK_ROM0:
    ldh a, [hLoadedROMBank]
    push af
    ld a, $3D
    ldh [hLoadedROMBank], a
    ld [$2000], a
    jp CN_SCROLL_HOOK_ENGINE

; The overworld textbox updates window attributes from tile-ID table $D200.
; Overlay our per-cell glyph marker bits into its $D500 GDMA source before the
; VBlank transfer, then run the original routine exit.
SECTION "cn_mark_table", ROM0[$00A0]
CN_MARK_TABLE:
    dw GLYPH_MAP
    dw GLYPH_MAP + 24
    dw GLYPH_MAP + 48

SECTION "cn_dex_info_after_text_hook", ROM0[$00A6]
; ShowPokedexDataInternal calls $1A69 to print the description.  Wrap that
; call so the already-drawn height/weight/sprite panel is repaired just before
; the description starts; the description then draws normally.  The code at
; $4427 runs with bank $10 mapped and AF/BC/DE/HL carrying the caller's setup.
CN_DEX_INFO_AFTER_TEXT_HOOK:
    push af
    ld a, $3D
    ldh [hLoadedROMBank], a
    ld [$2000], a
    call CN_FIX_DEX_ATTRS
    ld a, $10
    ldh [hLoadedROMBank], a
    ld [$2000], a
    pop af
    call $1A69
    ret

SECTION "cn_win_attr_overlay", ROMX[$7FCC], BANK[$2C]
CN_WIN_ATTR_OVERLAY:
    ldh a, [$FFBB]
    cp $03
    jr nc, .exit
    push bc
    push de
    push hl
    add a, a
    ld hl, CN_MARK_TABLE
    add a, l
    ld l, a
    jr nc, .no_carry
    inc h
.no_carry:
    ld e, [hl]
    inc hl
    ld d, [hl]
    ld hl, $D500
    ld b, 24
.byte_loop:
    ld a, [de]
    ld c, 8
.bit_loop:
    rra
    jr nc, .skip
    set 3, [hl]
.skip:
    inc hl
    dec c
    jr nz, .bit_loop
    inc de
    dec b
    jr nz, .byte_loop
    pop hl
    pop de
    pop bc
.exit:
    pop af
    ldh [rSVBK], a
    ret

SECTION "cn_status_attr_fix", ROMX[$5E2D], BANK[$04]
; The status screen's palette code rewrites the status-value cell's attribute
; to palette 1 without bit 3.  Re-apply bit 3 for the glyph cells on that
; screen row, then perform the original wait-for-button call.
CN_STATUS_ATTR_FIX:
    push af
    push bc
    push de
    push hl
    ldh a, [rVBK]
    push af
    di
.wait_visible:
    ldh a, [rLY]
    cp 144
    jr nc, .wait_visible
.wait_vblank:
    ldh a, [rLY]
    cp 144
    jr c, .wait_vblank
    ld a, 1
    ldh [rVBK], a
    ld a, 2
    ldh [rSVBK], a
    ld hl, GLYPH_MAP + 24
    ld de, $9CC0
    ld b, 4
.byte_loop:
    ld a, [hli]
    ld c, 8
.bit_loop:
    rra
    jr nc, .skip
    ld [CN_TMP_MASK], a
    ld a, [de]
    or $08
    ld [de], a
    ld a, [CN_TMP_MASK]
.skip:
    inc de
    dec c
    jr nz, .bit_loop
    dec b
    jr nz, .byte_loop
    ld a, 1
    ldh [rSVBK], a
    pop af
    ldh [rVBK], a
    ei
    pop hl
    pop de
    pop bc
    pop af
    jp $36BF
CN_STATUS_ATTR_FIX_END:

SECTION "cn_status_cache_invalidate", ROMX[$5E77], BANK[$04]
; StatusScreen loads its own fonts and sprite tiles before drawing.  Invalidate
; the glyph cache before that drawing starts so the next glyph draw prunes
; stale top-screen markers and loads fresh glyph tiles; otherwise the summary
; screen inherits marker/VRAM-bank corruption from the screen before it.
CN_STATUS_CACHE_INVALIDATE:
    push af
    ld a, 2
    ldh [rSVBK], a
    xor a
    ld [CACHE_FLAG], a
    ld a, 1
    ldh [rSVBK], a
    pop af
    jp $22AE
CN_STATUS_CACHE_INVALIDATE_END:

SECTION "cn_status2_attr_fix", ROMX[$5E88], BANK[$04]
; StatusScreen2 prints the moves/PP panel after the first summary page.  The
; first PP label can keep VRAM-bank bit 3 from the preceding page, hiding the
; bold-P tile ($72) while later PP labels display.  Clear that bit on the four
; PP-label cell pairs (rows 10/12/14/16, columns 11-12) during VBlank.
CN_STATUS2_ATTR_FIX:
    push af
    push bc
    push de
    push hl
    ldh a, [rVBK]
    push af
    di
.wait_vblank:
    ldh a, [rLY]
    cp 144
    jr c, .wait_vblank
    ld a, 1
    ldh [rVBK], a
    ld hl, $9D4B          ; row 10, col 11: first PP label
    ld b, 4
.row:
    ld a, [hl]
    and $F7
    ld [hl], a
    inc hl
    ld a, [hl]
    and $F7
    ld [hl], a
    ld de, 63
    add hl, de
    dec b
    jr nz, .row
    pop af
    ldh [rVBK], a
    ei
    pop hl
    pop de
    pop bc
    pop af
    jp $36BF
CN_STATUS2_ATTR_FIX_END:

SECTION "cn_scroll_hook_engine", ROMX[$4A00], BANK[$3D]
; Called from CN_SCROLL_HOOK_ROM0 with bank $3d mapped and the original ROM
; bank saved on the stack.  ScrollTextUpOneLine is about to copy wTileMap
; rows 14-16 up to rows 13-15, so move the matching glyph markers the same
; way before resuming the original routine at $1a44.
CN_SCROLL_HOOK_ENGINE:
    di
    push bc
    ldh a, [rVBK]
    push af
    ldh a, [rSVBK]
    ld c, a
    ld a, 2
    ldh [rSVBK], a
    ld hl, GLYPH_MAP + 14 * 4
    ld de, GLYPH_MAP + 13 * 4
    ld b, 12
.copy:
    ld a, [hl+]
    ld [de], a
    inc de
    dec b
    jr nz, .copy
    ; DE now points at row 16; clear it like the original routine.
    xor a
    ld b, 4
.clear:
    ld [de], a
    inc de
    dec b
    jr nz, .clear
    ld a, c
    ldh [rSVBK], a
    ; Shift the visible window attributes the same way.  The window map is
    ; 32 columns wide while wTileMap uses 20 columns per row.
    ; Wait for VBlank with interrupts disabled so the VRAM writes are safe.
.wait_vblank:
    ldh a, [rLY]
    cp 144
    jr c, .wait_vblank
    ld a, 1
    ldh [rVBK], a
CN_SCROLL_HOOK_ATTR_START:
    ld hl, $9C00 + 14 * 32
    ld de, $9C00 + 13 * 32
    ld b, 3
.row_copy:
    ld c, 20
.col_copy:
    ld a, [hl+]
    ld [de], a
    inc de
    dec c
    jr nz, .col_copy
    ld a, l
    add a, 12
    ld l, a
    jr nc, .no_hcarry
    inc h
.no_hcarry:
    ld a, e
    add a, 12
    ld e, a
    jr nc, .no_dcarry
    inc d
.no_dcarry:
    dec b
    jr nz, .row_copy
    ld hl, $9C00 + 16 * 32
    xor a
    ld b, 20
.clear_row:
    ld [hl+], a
    dec b
    jr nz, .clear_row
CN_SCROLL_HOOK_ATTR_END:
    pop af
    ldh [rVBK], a
    ei
    pop bc
    pop af                  ; original ROM bank saved by the ROM0 stub
    ld hl, $C4B8
    ld de, $1A44
    jp CN_FINISH_TERM

SECTION "cn_cache_keep", ROMX[$4B00], BANK[$3D]

; Reset the cache without recycling tile bitmaps that are still displayed in
; the top twelve window rows (battle HUD names, Pokedex labels, menus).
; Called at textbox/page boundaries while SVBK=2.  The cache entries for those
; glyphs are compacted to the front, and the allocation cursors are moved past
; their tiles so newly printed text cannot overwrite what is still on screen.
CN_CACHE_RESET_KEEP_TOP:
    push af
    push bc
    push de
    push hl
    ; Clear the 16-byte bitmap of tile ids $80-$FF used on screen.
    xor a
    ld hl, CN_USED_TILES
    ld b, 16
.used_clear:
    ld [hli], a
    dec b
    jr nz, .used_clear
    ld a, $7F
    ld [CN_USED_MAX_COMPACT], a
    ld a, $FF
    ld [CN_USED_MIN_NORMAL], a
    xor a
    ld [CN_USED_KEPT], a
    ; Scan the top marker map and the matching tile-map cells.
    ld hl, $C3A0
    ld de, GLYPH_MAP
    ld b, 12
.top_row:
    push bc
    ld b, $01
    ld c, 20
.top_col:
    ld a, [de]
    and b
    jr z, .top_next
    ld a, [hl]
    cp $80
    jr c, .top_next
    call CN_SET_USED_TILE
.top_next:
    inc hl
    ld a, b
    rlca
    ld b, a
    jr nc, .top_no_de
    inc de
.top_no_de:
    dec c
    jr nz, .top_col
    inc de
    inc de
    pop bc
    dec b
    jr nz, .top_row

    ; Compact the cache, retaining entries whose tile ids are in use above.
    ld hl, CACHE
    ld de, CACHE
    ld a, 48
    ld [CN_USED_REMAIN], a
.entry_loop:
    ld a, [hl]               ; glyph id low
    ld b, a
    inc hl
    ld a, [hl]               ; glyph id high
    ld c, a
    inc hl
    ld a, [hl]               ; tile id
    ld [CN_USED_TMP_TILE], a
    inc hl
    push hl                  ; next source entry
    ld a, c
    cp $FF
    jr z, .entry_done        ; empty slot
    ld a, [CN_USED_TMP_TILE]
    call CN_TILE_USED
    and a
    jr z, .entry_done        ; no longer displayed
    ld a, b
    ld [de], a
    inc de
    ld a, c
    ld [de], a
    inc de
    ld a, [CN_USED_TMP_TILE]
    ld [de], a
    inc de
    ; Classify 1-tile (ASCII/compact) versus 4-tile (normal) glyphs.
    ld a, c
    or a
    jr nz, .not_hi0
    ld a, b
    cp 128
    jr c, .class_compact
    jr .class_normal
.not_hi0:
    cp 8
    jr c, .class_normal
.class_compact:
    ld a, [CN_USED_MAX_COMPACT]
    ld b, a
    ld a, [CN_USED_TMP_TILE]
    cp b
    jr c, .entry_kept_count
    ld [CN_USED_MAX_COMPACT], a
    jr .entry_kept_count
.class_normal:
    ld a, [CN_USED_MIN_NORMAL]
    ld b, a
    ld a, [CN_USED_TMP_TILE]
    cp b
    jr nc, .entry_kept_count
    ld [CN_USED_MIN_NORMAL], a
.entry_kept_count:
    ld a, [CN_USED_KEPT]
    inc a
    ld [CN_USED_KEPT], a
.entry_done:
    pop hl
    ld a, [CN_USED_REMAIN]
    dec a
    ld [CN_USED_REMAIN], a
    jr nz, .entry_loop

    ; Clear the entries that were not retained.
    ld a, 48
    ld b, a
    ld a, [CN_USED_KEPT]
    ld c, a
    ld a, b
    sub c
    jr z, .cache_no_clear
    ld b, a
.trail_clear:
    ld a, $FF
    ld [de], a
    inc de
    ld [de], a
    inc de
    ld [de], a
    inc de
    dec b
    jr nz, .trail_clear
.cache_no_clear:
    ld a, [CN_USED_KEPT]
    ld [CURSOR], a
    ld a, [CN_USED_MAX_COMPACT]
    inc a
    ld [NEXT_ASCII], a
    ld a, [CN_USED_MIN_NORMAL]
    cp $FF
    jr nz, .store_next_cn
    xor a
.store_next_cn:
    ld [NEXT_CN], a
    ld a, $A5
    ld [CACHE_FLAG], a
    xor a
    ld [COMPACT_MODE], a
    ld [CACHE_STALE], a
    pop hl
    pop de
    pop bc
    pop af
    ret

; A = tile id ($80-$FF).  Returns A=0 if the tile is not used by a marked
; top-screen glyph cell, non-zero otherwise.  Preserves BC/DE/HL.
CN_TILE_USED:
    push bc
    push de
    push hl
    sub $80
    ld c, a
    and $07
    ld hl, CN_BIT_MASK
    add a, l
    ld l, a
    jr nc, .no_carry1
    inc h
.no_carry1:
    ld b, [hl]
    ld a, c
    srl a
    srl a
    srl a
    ld hl, CN_USED_TILES
    add a, l
    ld l, a
    jr nc, .no_carry2
    inc h
.no_carry2:
    ld a, [hl]
    and b
    pop hl
    pop de
    pop bc
    ret

; A = tile id ($80-$FF).  Sets the corresponding used-tile bitmap bit.
; Preserves AF/BC/DE/HL.
CN_SET_USED_TILE:
    push af
    push bc
    push de
    push hl
    sub $80
    ld c, a
    and $07
    ld hl, CN_BIT_MASK
    add a, l
    ld l, a
    jr nc, .no_carry1
    inc h
.no_carry1:
    ld b, [hl]
    ld a, c
    srl a
    srl a
    srl a
    ld hl, CN_USED_TILES
    add a, l
    ld l, a
    jr nc, .no_carry2
    inc h
.no_carry2:
    ld a, [hl]
    or b
    ld [hl], a
    pop hl
    pop de
    pop bc
    pop af
    ret
