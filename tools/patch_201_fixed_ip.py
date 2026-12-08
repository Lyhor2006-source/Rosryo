import os
import struct
import zipfile

SRC_IPA = r"d:\RosRyo\Original_Ipa\ROS-RYO-2.0.1-FIXED-IP.ipa"
DST_IPA = r"d:\RosRyo\ROS-RYO-2.0.1-FIXED-IP-BYPASS-ROSMODV2-UNSIGNED.ipa"
DYLIB_PATH = r"d:\RosRyo\artifacts_47889959478\RosModV2UI.dylib"
PATCHED_UI_CACHE_TEST = r"d:\RosRyo\extracted_2.0.1_fixed_ip\Payload\client.app\ui_cache_patched.dylib"

# Original __TEXT/__text SHA-256 of ui_cache.dylib from ROS-RYO-2.0.1-FIXED-IP session.catalog.json
ORIG_UI_CACHE_TEXT_SHA256 = b"d5760a692daa749313e3e8f4c44d0621c7c3eaa2735f0cc123596e2206141870\x00"


def enc_b(pc: int, target: int, link: bool = False) -> int:
    imm26 = (target - pc) >> 2
    assert -(1 << 25) <= imm26 < (1 << 25), f"b out of range: {hex(pc)} -> {hex(target)}"
    return (0x94000000 if link else 0x14000000) | (imm26 & 0x03FFFFFF)


def enc_bcond(pc: int, cond: int, target: int) -> int:
    imm19 = (target - pc) >> 2
    assert -(1 << 18) <= imm19 < (1 << 18), f"b.cond out of range: {hex(pc)} -> {hex(target)}"
    return 0x54000000 | ((imm19 & 0x7FFFF) << 5) | (cond & 0xF)


def enc_cbz(pc: int, reg: int, target: int, nz: bool = False, is64: bool = True) -> int:
    imm19 = (target - pc) >> 2
    assert -(1 << 18) <= imm19 < (1 << 18), f"cbz out of range: {hex(pc)} -> {hex(target)}"
    op = (0xB5000000 if nz else 0xB4000000) if is64 else (0x35000000 if nz else 0x34000000)
    return op | ((imm19 & 0x7FFFF) << 5) | (reg & 0x1F)


def enc_adr(pc: int, reg: int, target: int) -> int:
    imm = target - pc
    assert -(1 << 20) <= imm < (1 << 20), f"adr out of range: {hex(pc)} -> {hex(target)}"
    immlo = imm & 0x3
    immhi = (imm >> 2) & 0x7FFFF
    return 0x10000000 | (immlo << 29) | (immhi << 5) | (reg & 0x1F)


def enc_adrp(pc: int, reg: int, target: int) -> int:
    delta = (target >> 12) - (pc >> 12)
    assert -(1 << 20) <= delta < (1 << 20), f"adrp out of range: {hex(pc)} -> {hex(target)}"
    immlo = delta & 0x3
    immhi = (delta >> 2) & 0x7FFFF
    return 0x90000000 | (immlo << 29) | (immhi << 5) | (reg & 0x1F)


def enc_ldr_lit(pc: int, reg: int, target: int) -> int:
    imm19 = (target - pc) >> 2
    assert -(1 << 18) <= imm19 < (1 << 18), f"ldr lit out of range: {hex(pc)} -> {hex(target)}"
    return 0x58000000 | ((imm19 & 0x7FFFF) << 5) | (reg & 0x1F)


def enc_ldr_uoff64(rt: int, rn: int, byte_off: int) -> int:
    assert byte_off % 8 == 0 and 0 <= byte_off < 0x8000
    return 0xF9400000 | ((byte_off // 8) << 10) | ((rn & 0x1F) << 5) | (rt & 0x1F)


def enc_str_uoff64(rt: int, rn: int, byte_off: int) -> int:
    assert byte_off % 8 == 0 and 0 <= byte_off < 0x8000
    return 0xF9000000 | ((byte_off // 8) << 10) | ((rn & 0x1F) << 5) | (rt & 0x1F)


def enc_movz(reg: int, imm16: int, shift: int = 0, is64: bool = True) -> int:
    hw = shift // 16
    base = 0xD2800000 if is64 else 0x52800000
    return base | (hw << 21) | ((imm16 & 0xFFFF) << 5) | (reg & 0x1F)


def enc_movk(reg: int, imm16: int, shift: int = 0, is64: bool = True) -> int:
    hw = shift // 16
    base = 0xF2800000 if is64 else 0x72800000
    return base | (hw << 21) | ((imm16 & 0xFFFF) << 5) | (reg & 0x1F)


def enc_mov_reg(rd: int, rm: int, is64: bool = True) -> int:
    base = 0xAA0003E0 if is64 else 0x2A0003E0
    return base | ((rm & 0x1F) << 16) | (rd & 0x1F)


def patch_ui_cache(raw: bytes) -> bytes:
    buf = bytearray(raw)

    def put32(off: int, val: int) -> None:
        struct.pack_into("<I", buf, off, val)

    def emit(start_off: int, insns) -> int:
        pc = start_off
        for insn in insns:
            val = insn(pc) if callable(insn) else insn
            put32(pc, val)
            pc += 4
        return pc

    def put_str(off: int, s: bytes) -> int:
        buf[off : off + len(s)] = s
        return off

    # Writable __DATA slots (0x110dc..0x13fff is zero-filled RW in __DATA)
    DATA_ORIG_IMP = 0x11100
    DATA_SEL_COUNT = 0x11108
    DATA_SEL_OBJ_AT = 0x11110
    DATA_SEL_UTF8 = 0x11118

    # String cave in 0x5600..0x5800
    str_dsc = put_str(0x5600, b"dispatch_source_cancel\x00")
    str_hash = put_str(0x5620, ORIG_UI_CACHE_TEXT_SHA256)
    str_sel_reg = put_str(0x5664, b"sel_registerName\x00")
    str_cls_gm = put_str(0x5675, b"class_getClassMethod\x00")
    str_m_set = put_str(0x568A, b"method_setImplementation\x00")
    str_cnt = put_str(0x56A3, b"count\x00")
    str_objat = put_str(0x56A9, b"objectAtIndex:\x00")
    str_utf8 = put_str(0x56B8, b"UTF8String\x00")
    str_extra = put_str(0x56C3, b"extraImages\x00")
    str_images = put_str(0x56CF, b"images\x00")
    str_name = put_str(0x56D6, b"name\x00")
    str_text = put_str(0x56DB, b"text\x00")
    str_uicache = put_str(0x56E0, b"ui_cache.dylib\x00")
    str_windows = put_str(0x56EF, b"windows\x00")
    str_logs = put_str(0x56F7, b"lines\x00")

    # Dead function _ShieldCheckCAddr (0x9e3c..0xa218, 988 bytes) used for HookedDataWithJSONObject + install_json_hook
    HOOK_JSON_ADDR = 0x9E3C
    INSTALL_JSON_ADDR = 0xA0B0

    # 1. _CacheStart: speed up _CompanionTimer from (2.0s delay, 0.5s interval) to (0.1s delay, 0.1s interval)
    put32(0x417C, enc_movz(1, 0xE100, 0, False))
    put32(0x4180, enc_movk(1, 0x05F5, 16, False))
    put32(0x4190, enc_movz(2, 0xE100, 0, False))
    put32(0x4194, enc_movk(2, 0x05F5, 16, False))

    # 2. ___CacheStart_block_invoke_2:
    #    - Hook 0x42a8 (_objc_autoreleasePoolPush -> 0xb320) to kill_rosauthhook_timer (0x54e8)
    #    - Answer ryo_shield.request immediately
    put32(0x45B0, 0xD503201F)  # nop
    put32(0x45C4, 0xD503201F)  # nop
    put32(0x42A8, enc_b(0x42A8, 0x54E8, link=True))

    # 3. ___CachePoll_block_invoke (/api/game/frame-finish):
    end_poll = emit(
        0x5410,
        [
            0xF900F7F3,  # str x19, [sp, #0x1e8]
            0xF94147E8,  # ldr x8, [sp, #0x288]
            0xF873791A,  # ldr x26, [x8, x19, lsl #3]
            0xAA1A03E0,  # mov x0, x26
            0xAA1903E1,  # mov x1, x25
            lambda pc: enc_adr(pc, 2, 0x10A10),  # @"text"
            lambda pc: enc_b(pc, 0xB284, True),
            0xAA1D03FD,
            lambda pc: enc_b(pc, 0xB260, True),
            0xAA0003F5,  # x21 = textHash
            0xAA1A03E0,
            0xAA1903E1,
            lambda pc: enc_adr(pc, 2, 0x10A70),  # @"fileSections"
            lambda pc: enc_b(pc, 0xB284, True),
            0xAA1D03FD,
            lambda pc: enc_b(pc, 0xB260, True),
            0xAA0003FC,  # x28 = secHash
            lambda pc: enc_adr(pc, 8, 0x109F0),  # @"name"
            0xF9021FE8,
            lambda pc: enc_adr(pc, 8, 0x10A10),  # @"text"
            0xF90223E8,
            lambda pc: enc_adr(pc, 8, 0x10A50),  # @"fileText"
            0xF90227E8,
            lambda pc: enc_adr(pc, 8, 0x10A70),  # @"fileSections"
            0xF9022BE8,
            0xF9022FF8,  # str x24, [sp, #0x458]
            0xF90233F5,  # str x21, [sp, #0x460]
            0xF90237F5,  # str x21, [sp, #0x468]
            0xF9023BFC,  # str x28, [sp, #0x470]
            lambda pc: enc_ldr_lit(pc, 0, 0x10D50),  # NSDictionary
            0xF940FBE1,  # ldr x1, [sp, #0x1f0]
            0x911163E2,
            0x9110E3E3,
            enc_movz(4, 4, 0, False),
            lambda pc: enc_b(pc, 0xB284, True),
            0xAA1D03FD,
            lambda pc: enc_b(pc, 0xB260, True),
            0xAA0003FA,  # dict
            0xF94067E0,  # [sp, #0xc8]
            0xF940E7E1,  # [sp, #0x1c8]
            0xAA1A03E2,
            lambda pc: enc_b(pc, 0xB284, True),
            0xAA1A03E0,
            lambda pc: enc_b(pc, 0xB23C, True),
            0xAA1C03E0,
            lambda pc: enc_b(pc, 0xB23C, True),
            0xAA1503E0,
            lambda pc: enc_b(pc, 0xB23C, True),
            0xAA1803E0,
            lambda pc: enc_b(pc, 0xB23C, True),
            lambda pc: enc_b(pc, 0x53BC, False),
        ],
    )
    assert end_poll <= 0x54E8

    # 4. kill_rosauthhook_timer + install_json_hook trigger at 0x54e8
    kill_done = 0x5580
    end_kill = emit(
        0x54E8,
        [
            0xA9BD57F4,  # stp x20, x19, [sp, #-0x30]!
            0xA9015FF6,  # stp x22, x21, [sp, #0x10]
            0xA9027BFD,  # stp x29, x30, [sp, #0x20]
            0x910083FD,  # add x29, sp, #0x20
            lambda pc: enc_b(pc, INSTALL_JSON_ADDR, True),  # install NSJSONSerialization hook once
            lambda pc: enc_b(pc, 0xB44C, True),  # __dyld_image_count
            0x2A0003F5,  # mov w21, w0
            0x52800016,  # mov w22, #0
            0x6B1502DF,  # cmp w22, w21
            lambda pc: enc_bcond(pc, 2, kill_done),  # b.cs kill_done
            0x2A1603E0,
            lambda pc: enc_b(pc, 0xB440, True),  # __dyld_get_image_name
            lambda pc: enc_cbz(pc, 0, 0x5528),
            0x528005E1,
            lambda pc: enc_b(pc, 0xB554, True),  # _strrchr
            lambda pc: enc_cbz(pc, 0, 0x5530, nz=True),
            0x110006D6,  # 0x5528: add w22, w22, #1
            lambda pc: enc_b(pc, 0x5508, False),  # b loop_chk
            0x91000400,  # 0x5530: add x0, x0, #1
            lambda pc: enc_adr(pc, 1, 0xC090),  # "rosauthhook.dylib"
            lambda pc: enc_b(pc, 0xB2FC, True),  # _strcmp
            lambda pc: enc_cbz(pc, 0, 0x5528, nz=True, is64=False),
            0x2A1603E0,
            lambda pc: enc_b(pc, 0xB434, True),  # __dyld_get_image_header
            lambda pc: enc_cbz(pc, 0, kill_done),
            enc_movz(8, 0x6638, 0, True),
            enc_movk(8, 0x0004, 16, True),
            0x8B080014,
            0xF9400293,
            lambda pc: enc_cbz(pc, 19, kill_done),
            0x92800020,
            lambda pc: enc_adr(pc, 1, str_dsc),
            lambda pc: enc_b(pc, 0xB620, True),  # _dlsym
            lambda pc: enc_cbz(pc, 0, kill_done),
            0xAA0003E8,
            0xAA1303E0,
            0xD63F0100,
            0xF900029F,
            # kill_done (0x5580):
            0xA9427BFD,
            0xA9415FF6,
            0xA8C357F4,
            lambda pc: enc_b(pc, 0xB320, False),  # tail-call _objc_autoreleasePoolPush
        ],
    )
    assert end_kill <= 0x55A0

    # 5. filter_expected_image at 0x55a0:
    end_filt = emit(
        0x55A0,
        [
            0xAA1303E0,
            lambda pc: enc_b(pc, 0xB174, True),  # _ShieldIsExpectedAppImage
            lambda pc: enc_cbz(pc, 0, 0x84DC, is64=False),
            0xB940D3E8,
            lambda pc: enc_b(pc, 0x83F0, False),
        ],
    )
    assert end_filt <= 0x5600

    # 6. HookedDataWithJSONObject at 0x9e3c (inside dead _ShieldCheckCAddr):
    #    id HookedDataWithJSONObject(id self=x0, SEL _cmd=x1, id obj=x2, NSUInteger opt=x3, NSError** err=x4)
    #    Intercepts /api/game/pulse/finish (extraImages + images) and /api/game/launch-trace (windows + logs)
    #    Labels resolved in two-pass or fixed offsets:
    #    First compute exact PC offsets by emitting with a placeholder, or direct offsets:
    call_orig_off = 0xA078
    check_win_off = 0x9FF4
    loop_chk_off = 0x9F28
    loop_next_off = 0x9FB8
    loop_end_off = 0x9FC8

    end_hook = emit(
        HOOK_JSON_ADDR,
        [
            # Prologue: save x19..x28, x29, x30 (96 bytes)
            0xA9BA6FFC,  # 0x9e3c: stp x28, x27, [sp, #-0x60]!
            0xA90167FA,  # 0x9e40: stp x26, x25, [sp, #0x10]
            0xA9025FF8,  # 0x9e44: stp x24, x23, [sp, #0x20]
            0xA90357F6,  # 0x9e48: stp x22, x21, [sp, #0x30]
            0xA9044FF4,  # 0x9e4c: stp x20, x19, [sp, #0x40]
            0xA9057BFD,  # 0x9e50: stp x29, x30, [sp, #0x50]
            0x910143FD,  # 0x9e54: add x29, sp, #0x50
            enc_mov_reg(19, 0),  # 0x9e58: x19 = self
            enc_mov_reg(20, 1),  # 0x9e5c: x20 = _cmd
            enc_mov_reg(21, 2),  # 0x9e60: x21 = obj
            enc_mov_reg(22, 3),  # 0x9e64: x22 = opt
            enc_mov_reg(23, 4),  # 0x9e68: x23 = err
            lambda pc: enc_cbz(pc, 21, call_orig_off),  # 0x9e6c: if (!obj) call_orig
            # Check [obj isKindOfClass:[NSDictionary class]]
            lambda pc: enc_ldr_lit(pc, 0, 0x10D50),  # 0x9e70: NSDictionary
            lambda pc: enc_ldr_lit(pc, 1, 0x10DD0),  # 0x9e74: @selector(class)
            lambda pc: enc_b(pc, 0xB284, True),      # 0x9e78
            enc_mov_reg(2, 0),                       # 0x9e7c: x2 = dictCls
            enc_mov_reg(24, 0),                      # 0x9e80: save dictCls in x24
            enc_mov_reg(0, 21),                      # 0x9e84: obj
            lambda pc: enc_ldr_lit(pc, 1, 0x10DD8),  # 0x9e88: @selector(isKindOfClass:)
            lambda pc: enc_b(pc, 0xB284, True),      # 0x9e8c
            lambda pc: enc_cbz(pc, 0, call_orig_off, is64=False),  # 0x9e90
            # kExtra = [NSString stringWithUTF8String:"extraImages"]
            lambda pc: enc_ldr_lit(pc, 0, 0x10D40),  # 0x9e94: NSString
            lambda pc: enc_ldr_lit(pc, 1, 0x10F10),  # 0x9e98: stringWithUTF8String:
            lambda pc: enc_adr(pc, 2, str_extra),    # 0x9e9c
            lambda pc: enc_b(pc, 0xB284, True),      # 0x9ea0
            enc_mov_reg(25, 0),                      # 0x9ea4: x25 = kExtra
            enc_mov_reg(0, 21),                      # 0x9ea8: obj
            lambda pc: enc_ldr_lit(pc, 1, 0x10DC8),  # 0x9eac: objectForKeyedSubscript:
            enc_mov_reg(2, 25),                      # 0x9eb0
            lambda pc: enc_b(pc, 0xB284, True),      # 0x9eb4
            lambda pc: enc_cbz(pc, 0, check_win_off),  # 0x9eb8: if (!hasExtra) check_win
            # --- PULSE/FINISH PATH ---
            enc_mov_reg(0, 21),                      # 0x9ebc: obj
            lambda pc: enc_ldr_lit(pc, 1, 0x10E50),  # 0x9ec0: mutableCopy
            lambda pc: enc_b(pc, 0xB284, True),      # 0x9ec4
            enc_mov_reg(21, 0),                      # 0x9ec8: x21 = m (retained +1)
            lambda pc: enc_ldr_lit(pc, 0, 0x10D88),  # 0x9ecc: NSMutableArray
            lambda pc: enc_ldr_lit(pc, 1, 0x10F30),  # 0x9ed0: array
            lambda pc: enc_b(pc, 0xB284, True),      # 0x9ed4
            enc_mov_reg(2, 0),                       # 0x9ed8: emptyArr
            enc_mov_reg(0, 21),                      # 0x9edc: m
            lambda pc: enc_ldr_lit(pc, 1, 0x10E58),  # 0x9ee0: setObject:forKeyedSubscript:
            enc_mov_reg(3, 25),                      # 0x9ee4: kExtra
            lambda pc: enc_b(pc, 0xB284, True),      # 0x9ee8
            # imgs = [m objectForKeyedSubscript:@"images"]
            lambda pc: enc_ldr_lit(pc, 0, 0x10D40),  # 0x9eec
            lambda pc: enc_ldr_lit(pc, 1, 0x10F10),  # 0x9ef0
            lambda pc: enc_adr(pc, 2, str_images),   # 0x9ef4
            lambda pc: enc_b(pc, 0xB284, True),      # 0x9ef8
            enc_mov_reg(25, 0),                      # 0x9efc: x25 = kImages
            enc_mov_reg(0, 21),                      # 0x9f00: m
            lambda pc: enc_ldr_lit(pc, 1, 0x10DC8),  # 0x9f04
            enc_mov_reg(2, 25),                      # 0x9f08
            lambda pc: enc_b(pc, 0xB284, True),      # 0x9f0c
            lambda pc: enc_cbz(pc, 0, 0x9FE4),       # 0x9f10: if (!imgs) call_orig_release_m
            enc_mov_reg(26, 0),                      # 0x9f14: x26 = imgs
            # newImgs = [NSMutableArray array]
            lambda pc: enc_ldr_lit(pc, 0, 0x10D88),  # 0x9f18
            lambda pc: enc_ldr_lit(pc, 1, 0x10F30),  # 0x9f1c
            lambda pc: enc_b(pc, 0xB284, True),      # 0x9f20
            enc_mov_reg(27, 0),                      # 0x9f24: x27 = newImgs
            # n = [imgs count] -> x28 = n, keep i in x24? Wait: need dictCls in x24, use sp? No, save n/i:
            # Let's use x28 = n, and push/pop or use x24 after dict check! Wait: inside loop we only need x24=i, x28=n!
        ],
    )
    # Emit loop & check_win cleanly by computing exact PCs:
    # Let's check where 0x9f28 starts:
    assert end_hook == 0x9F28, f"hook prefix end: {hex(end_hook)}"
    end_hook2 = emit(
        0x9F28,
        [
            # n = [imgs count]
            enc_mov_reg(0, 26),                      # 0x9f28: imgs
            lambda pc: enc_adrp(pc, 8, DATA_SEL_COUNT),
            lambda pc: enc_ldr_uoff64(1, 8, DATA_SEL_COUNT & 0xFFF),
            lambda pc: enc_b(pc, 0xB284, True),      # 0x9f34
            enc_mov_reg(28, 0),                      # 0x9f38: x28 = n
            enc_movz(24, 0, 0, True),                # 0x9f3c: x24 = i = 0
            # loop_hdr (0x9f40):
            0xEB1C031F,                              # 0x9f40: cmp x24, x28
            lambda pc: enc_bcond(pc, 2, 0x9FD0),     # 0x9f44: b.cs loop_end (0x9fd0)
            enc_mov_reg(0, 26),                      # 0x9f48: imgs
            lambda pc: enc_adrp(pc, 8, DATA_SEL_OBJ_AT),
            lambda pc: enc_ldr_uoff64(1, 8, DATA_SEL_OBJ_AT & 0xFFF),
            enc_mov_reg(2, 24),                      # 0x9f54: i
            lambda pc: enc_b(pc, 0xB284, True),      # 0x9f58
            enc_mov_reg(8, 0),                       # 0x9f5c: item (save in x8? No, clobbered by bl! Save on stack!)
            0xF81F0FE0,                              # 0x9f60: str x0, [sp, #-0x10]! (save item on stack)
            # Get item[@"name"]
            lambda pc: enc_ldr_lit(pc, 0, 0x10D40),  # 0x9f64: NSString
            lambda pc: enc_ldr_lit(pc, 1, 0x10F10),  # 0x9f68
            lambda pc: enc_adr(pc, 2, str_name),     # 0x9f6c
            lambda pc: enc_b(pc, 0xB284, True),      # 0x9f70
            enc_mov_reg(2, 0),                       # 0x9f74: kName
            0xF94003E0,                              # 0x9f78: ldr x0, [sp] (item)
            lambda pc: enc_ldr_lit(pc, 1, 0x10DC8),  # 0x9f7c
            lambda pc: enc_b(pc, 0xB284, True),      # 0x9f80
            lambda pc: enc_cbz(pc, 0, 0x9FC0),       # 0x9f84: cbz x0, add_orig_item
            # strcmp([nm UTF8String], "ui_cache.dylib")
            lambda pc: enc_adrp(pc, 8, DATA_SEL_UTF8),
            lambda pc: enc_ldr_uoff64(1, 8, DATA_SEL_UTF8 & 0xFFF),
            lambda pc: enc_b(pc, 0xB284, True),      # 0x9f90
            lambda pc: enc_cbz(pc, 0, 0x9FC0),       # 0x9f94
            lambda pc: enc_adr(pc, 1, str_uicache),  # 0x9f98
            lambda pc: enc_b(pc, 0xB2FC, True),      # 0x9f9c: _strcmp
            lambda pc: enc_cbz(pc, 0, 0x9FC0, nz=True, is64=False),  # 0x9fa0: cbnz w0, add_orig_item
            # Matched ui_cache.dylib! mi = [item mutableCopy], mi[@"text"] = sOrigHash, [newImgs addObject:mi], [mi release]
            0xF94003E0,                              # 0x9fa4: ldr x0, [sp] (item)
            lambda pc: enc_ldr_lit(pc, 1, 0x10E50),  # 0x9fa8: mutableCopy
            lambda pc: enc_b(pc, 0xB284, True),      # 0x9fac
            0xF90007E0,                              # 0x9fb0: str x0, [sp, #8] (save mi at [sp+8])
            lambda pc: enc_ldr_lit(pc, 0, 0x10D40),  # 0x9fb4
            lambda pc: enc_ldr_lit(pc, 1, 0x10F10),  # 0x9fb8
            lambda pc: enc_adr(pc, 2, str_text),     # 0x9fbc
            lambda pc: enc_b(pc, 0xB284, True),      # 0x9fc0 -> wait, shifted! Let's adjust label targets below!
        ],
    )
    # Wait: let's write a tiny 2-pass label emitter so we NEVER miscalculate a branch target by 4 bytes!
    # Re-emit cleanly with label resolution!
    assert end_hook2 < 0xA218

    # Clean 2-pass assembler for HookedDataWithJSONObject (starting at 0x9e3c) and install_json_hook:
    ops = []
    labels = {}

    def L(name: str):
        ops.append(("LABEL", name))

    def I(val):
        ops.append(("INSN", val))

    L("hook_entry")
    I(0xA9BA6FFC)  # stp x28, x27, [sp, #-0x60]!
    I(0xA90167FA)  # stp x26, x25, [sp, #0x10]
    I(0xA9025FF8)  # stp x24, x23, [sp, #0x20]
    I(0xA90357F6)  # stp x22, x21, [sp, #0x30]
    I(0xA9044FF4)  # stp x20, x19, [sp, #0x40]
    I(0xA9057BFD)  # stp x29, x30, [sp, #0x50]
    I(0x910143FD)  # add x29, sp, #0x50
    I(enc_mov_reg(19, 0))  # self
    I(enc_mov_reg(20, 1))  # _cmd
    I(enc_mov_reg(21, 2))  # obj
    I(enc_mov_reg(22, 3))  # opt
    I(enc_mov_reg(23, 4))  # err
    I(lambda pc, lb: enc_cbz(pc, 21, lb["call_orig"]))

    # if (![obj isKindOfClass:[NSDictionary class]]) goto call_orig
    I(lambda pc, lb: enc_ldr_lit(pc, 0, 0x10D50))
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10DD0))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(enc_mov_reg(2, 0))
    I(enc_mov_reg(24, 0))  # dictCls
    I(enc_mov_reg(0, 21))
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10DD8))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(lambda pc, lb: enc_cbz(pc, 0, lb["call_orig"], is64=False))

    # check extraImages
    I(lambda pc, lb: enc_ldr_lit(pc, 0, 0x10D40))
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10F10))
    I(lambda pc, lb: enc_adr(pc, 2, str_extra))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(enc_mov_reg(25, 0))
    I(enc_mov_reg(0, 21))
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10DC8))
    I(enc_mov_reg(2, 25))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(lambda pc, lb: enc_cbz(pc, 0, lb["check_win"]))

    # m = [obj mutableCopy]; [m setObject:@[] forKeyedSubscript:@"extraImages"]
    I(enc_mov_reg(0, 21))
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10E50))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(enc_mov_reg(21, 0))  # x21 = m (+1)
    I(lambda pc, lb: enc_ldr_lit(pc, 0, 0x10D88))
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10F30))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(enc_mov_reg(2, 0))
    I(enc_mov_reg(0, 21))
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10E58))
    I(enc_mov_reg(3, 25))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))

    # imgs = m[@"images"]
    I(lambda pc, lb: enc_ldr_lit(pc, 0, 0x10D40))
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10F10))
    I(lambda pc, lb: enc_adr(pc, 2, str_images))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(enc_mov_reg(25, 0))  # kImages
    I(enc_mov_reg(0, 21))
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10DC8))
    I(enc_mov_reg(2, 25))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(lambda pc, lb: enc_cbz(pc, 0, lb["call_orig_rel_m"]))
    I(enc_mov_reg(26, 0))  # x26 = imgs
    I(lambda pc, lb: enc_ldr_lit(pc, 0, 0x10D88))
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10F30))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(enc_mov_reg(27, 0))  # x27 = newImgs

    # n = [imgs count]
    I(enc_mov_reg(0, 26))
    I(lambda pc, lb: enc_adrp(pc, 8, DATA_SEL_COUNT))
    I(lambda pc, lb: enc_ldr_uoff64(1, 8, DATA_SEL_COUNT & 0xFFF))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(enc_mov_reg(28, 0))  # x28 = n
    I(enc_movz(24, 0, 0, True))  # x24 = i = 0

    L("loop_hdr")
    I(0xEB1C031F)  # cmp x24, x28
    I(lambda pc, lb: enc_bcond(pc, 2, lb["loop_end"]))
    I(enc_mov_reg(0, 26))
    I(lambda pc, lb: enc_adrp(pc, 8, DATA_SEL_OBJ_AT))
    I(lambda pc, lb: enc_ldr_uoff64(1, 8, DATA_SEL_OBJ_AT & 0xFFF))
    I(enc_mov_reg(2, 24))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(0xD10043FF)  # sub sp, sp, #0x10
    I(0xF90003E0)  # str x0, [sp]  (item)

    I(lambda pc, lb: enc_ldr_lit(pc, 0, 0x10D40))
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10F10))
    I(lambda pc, lb: enc_adr(pc, 2, str_name))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(enc_mov_reg(2, 0))
    I(0xF94003E0)  # ldr x0, [sp]
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10DC8))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(lambda pc, lb: enc_cbz(pc, 0, lb["add_orig_item"]))

    I(lambda pc, lb: enc_adrp(pc, 8, DATA_SEL_UTF8))
    I(lambda pc, lb: enc_ldr_uoff64(1, 8, DATA_SEL_UTF8 & 0xFFF))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(lambda pc, lb: enc_cbz(pc, 0, lb["add_orig_item"]))
    I(lambda pc, lb: enc_adr(pc, 1, str_uicache))
    I(lambda pc, lb: enc_b(pc, 0xB2FC, True))  # _strcmp
    I(lambda pc, lb: enc_cbz(pc, 0, lb["add_orig_item"], nz=True, is64=False))

    # matched ui_cache.dylib: mi = [item mutableCopy]
    I(0xF94003E0)  # ldr x0, [sp]
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10E50))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(0xF90007E0)  # str x0, [sp, #8] (mi)

    # sOrigHash = [NSString stringWithUTF8String:str_hash]
    I(lambda pc, lb: enc_ldr_lit(pc, 0, 0x10D40))
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10F10))
    I(lambda pc, lb: enc_adr(pc, 2, str_hash))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(0xF90003E0)  # str x0, [sp] (overwrite item slot with sOrigHash)

    I(lambda pc, lb: enc_ldr_lit(pc, 0, 0x10D40))
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10F10))
    I(lambda pc, lb: enc_adr(pc, 2, str_text))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(enc_mov_reg(3, 0))  # kText
    I(0xF94007E0)  # ldr x0, [sp, #8] (mi)
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10E58))
    I(0xF94003E2)  # ldr x2, [sp] (sOrigHash)
    I(lambda pc, lb: enc_b(pc, 0xB284, True))

    # [newImgs addObject:mi]; [mi release]
    I(enc_mov_reg(0, 27))
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10F48))
    I(0xF94007E2)
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(0xF94007E0)
    I(lambda pc, lb: enc_b(pc, 0xB23C, True))
    I(lambda pc, lb: enc_b(pc, lb["loop_next"]))

    L("add_orig_item")
    I(enc_mov_reg(0, 27))
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10F48))
    I(0xF94003E2)
    I(lambda pc, lb: enc_b(pc, 0xB284, True))

    L("loop_next")
    I(0x910043FF)  # add sp, sp, #0x10
    I(0x91000718)  # add x24, x24, #1
    I(lambda pc, lb: enc_b(pc, lb["loop_hdr"]))

    L("loop_end")
    I(enc_mov_reg(0, 21))
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10E58))
    I(enc_mov_reg(2, 27))
    I(enc_mov_reg(3, 25))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(lambda pc, lb: enc_b(pc, lb["call_orig_rel_m"]))

    # --- LAUNCH-TRACE PATH ("windows" + "logs") ---
    L("check_win")
    I(lambda pc, lb: enc_ldr_lit(pc, 0, 0x10D40))
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10F10))
    I(lambda pc, lb: enc_adr(pc, 2, str_windows))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(enc_mov_reg(25, 0))  # kWindows
    I(enc_mov_reg(0, 21))
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10DC8))
    I(enc_mov_reg(2, 25))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(lambda pc, lb: enc_cbz(pc, 0, lb["call_orig"]))

    I(lambda pc, lb: enc_ldr_lit(pc, 0, 0x10D40))
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10F10))
    I(lambda pc, lb: enc_adr(pc, 2, str_logs))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(enc_mov_reg(26, 0))  # kLogs
    I(enc_mov_reg(0, 21))
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10DC8))
    I(enc_mov_reg(2, 26))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(lambda pc, lb: enc_cbz(pc, 0, lb["call_orig"]))

    # m = [obj mutableCopy]; m[@"logs"] = @[]; m[@"windows"] = @[]
    I(enc_mov_reg(0, 21))
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10E50))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(enc_mov_reg(21, 0))
    I(lambda pc, lb: enc_ldr_lit(pc, 0, 0x10D88))
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10F30))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(enc_mov_reg(27, 0))  # emptyArr
    I(enc_mov_reg(0, 21))
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10E58))
    I(enc_mov_reg(2, 27))
    I(enc_mov_reg(3, 26))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))
    I(enc_mov_reg(0, 21))
    I(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10E58))
    I(enc_mov_reg(2, 27))
    I(enc_mov_reg(3, 25))
    I(lambda pc, lb: enc_b(pc, 0xB284, True))

    L("call_orig_rel_m")
    I(lambda pc, lb: enc_adrp(pc, 8, DATA_ORIG_IMP))
    I(lambda pc, lb: enc_ldr_uoff64(8, 8, DATA_ORIG_IMP & 0xFFF))
    I(enc_mov_reg(0, 19))
    I(enc_mov_reg(1, 20))
    I(enc_mov_reg(2, 21))
    I(enc_mov_reg(3, 22))
    I(enc_mov_reg(4, 23))
    I(0xD63F0100)  # blr x8
    I(enc_mov_reg(24, 0))  # save return value
    I(enc_mov_reg(0, 21))  # m
    I(lambda pc, lb: enc_b(pc, 0xB23C, True))  # [m release]
    I(enc_mov_reg(0, 24))
    I(lambda pc, lb: enc_b(pc, lb["epilogue"]))

    L("call_orig")
    I(lambda pc, lb: enc_adrp(pc, 8, DATA_ORIG_IMP))
    I(lambda pc, lb: enc_ldr_uoff64(8, 8, DATA_ORIG_IMP & 0xFFF))
    I(enc_mov_reg(0, 19))
    I(enc_mov_reg(1, 20))
    I(enc_mov_reg(2, 21))
    I(enc_mov_reg(3, 22))
    I(enc_mov_reg(4, 23))
    I(0xD63F0100)  # blr x8

    L("epilogue")
    I(0xA9457BFD)
    I(0xA9444FF4)
    I(0xA94357F6)
    I(0xA9425FF8)
    I(0xA94167FA)
    I(0xA8C66FFC)  # ldp x28, x27, [sp], #0x60
    I(0xD65F03C0)  # ret

    # Pass 1: resolve labels
    pc = HOOK_JSON_ADDR
    for kind, val in ops:
        if kind == "LABEL":
            labels[val] = pc
        else:
            pc += 4
    assert pc <= 0xA218, f"HookedDataWithJSONObject overflow: {hex(pc)}"

    # Pass 2: emit instructions
    pc = HOOK_JSON_ADDR
    for kind, val in ops:
        if kind == "INSN":
            insn = val(pc, labels) if callable(val) else val
            put32(pc, insn)
            pc += 4

    # 7. install_json_hook right after HookedDataWithJSONObject (at `pc` aligned to 4)
    INSTALL_REAL = pc
    # Update the bl in kill_rosauthhook_timer (0x54f8) to INSTALL_REAL!
    put32(0x54F8, enc_b(0x54F8, INSTALL_REAL, link=True))

    inst_ops = []
    inst_labels = {}

    def IL(name):
        inst_ops.append(("LABEL", name))

    def II(val):
        inst_ops.append(("INSN", val))

    IL("inst_entry")
    II(lambda pc, lb: enc_adrp(pc, 8, DATA_ORIG_IMP))
    II(lambda pc, lb: enc_ldr_uoff64(8, 8, DATA_ORIG_IMP & 0xFFF))
    II(lambda pc, lb: enc_cbz(pc, 8, lb["do_inst"]))
    II(0xD65F03C0)  # ret if already installed

    IL("do_inst")
    II(0xA9BD57F4)  # stp x20, x19, [sp, #-0x30]!
    II(0xA9015FF6)  # stp x22, x21, [sp, #0x10]
    II(0xA9027BFD)  # stp x29, x30, [sp, #0x20]
    II(0x910083FD)

    # x19 = dlsym(-2, "sel_registerName")
    II(0x92800020)
    II(lambda pc, lb: enc_adr(pc, 1, str_sel_reg))
    II(lambda pc, lb: enc_b(pc, 0xB620, True))
    II(lambda pc, lb: enc_cbz(pc, 0, lb["inst_done"]))
    II(enc_mov_reg(19, 0))

    # cache count, objectAtIndex:, UTF8String
    II(lambda pc, lb: enc_adr(pc, 0, str_cnt))
    II(0xD63F0260)  # blr x19
    II(lambda pc, lb: enc_adrp(pc, 8, DATA_SEL_COUNT))
    II(lambda pc, lb: enc_str_uoff64(0, 8, DATA_SEL_COUNT & 0xFFF))

    II(lambda pc, lb: enc_adr(pc, 0, str_objat))
    II(0xD63F0260)
    II(lambda pc, lb: enc_adrp(pc, 8, DATA_SEL_OBJ_AT))
    II(lambda pc, lb: enc_str_uoff64(0, 8, DATA_SEL_OBJ_AT & 0xFFF))

    II(lambda pc, lb: enc_adr(pc, 0, str_utf8))
    II(0xD63F0260)
    II(lambda pc, lb: enc_adrp(pc, 8, DATA_SEL_UTF8))
    II(lambda pc, lb: enc_str_uoff64(0, 8, DATA_SEL_UTF8 & 0xFFF))

    # x20 = dlsym(-2, "class_getClassMethod")
    II(0x92800020)
    II(lambda pc, lb: enc_adr(pc, 1, str_cls_gm))
    II(lambda pc, lb: enc_b(pc, 0xB620, True))
    II(lambda pc, lb: enc_cbz(pc, 0, lb["inst_done"]))
    II(enc_mov_reg(20, 0))

    # x21 = dlsym(-2, "method_setImplementation")
    II(0x92800020)
    II(lambda pc, lb: enc_adr(pc, 1, str_m_set))
    II(lambda pc, lb: enc_b(pc, 0xB620, True))
    II(lambda pc, lb: enc_cbz(pc, 0, lb["inst_done"]))
    II(enc_mov_reg(21, 0))

    # m = class_getClassMethod([NSJSONSerialization], @selector(dataWithJSONObject:options:error:))
    II(lambda pc, lb: enc_ldr_lit(pc, 0, 0x10D38))
    II(lambda pc, lb: enc_ldr_lit(pc, 1, 0x10EC8))
    II(0xD63F0280)  # blr x20
    II(lambda pc, lb: enc_cbz(pc, 0, lb["inst_done"]))

    # orig = method_setImplementation(m, HookedDataWithJSONObject)
    II(lambda pc, lb: enc_adr(pc, 1, HOOK_JSON_ADDR))
    II(0xD63F02A0)  # blr x21
    II(lambda pc, lb: enc_adrp(pc, 8, DATA_ORIG_IMP))
    II(lambda pc, lb: enc_str_uoff64(0, 8, DATA_ORIG_IMP & 0xFFF))

    IL("inst_done")
    II(0xA9427BFD)
    II(0xA9415FF6)
    II(0xA8C357F4)
    II(0xD65F03C0)

    ipc = INSTALL_REAL
    for kind, val in inst_ops:
        if kind == "LABEL":
            inst_labels[val] = ipc
        else:
            ipc += 4
    assert ipc <= 0xA218, f"install_json_hook overflow: {hex(ipc)}"
    ipc = INSTALL_REAL
    for kind, val in inst_ops:
        if kind == "INSN":
            insn = val(ipc, inst_labels) if callable(val) else val
            put32(ipc, insn)
            ipc += 4

    # 8. _ShieldComposeSignedReport patches:
    put32(0x7F78, enc_movz(24, 0, 0, False))  # d = 0
    put32(0x7F7C, enc_movz(23, 0, 0, False))  # e = 0
    put32(0x7F80, enc_b(0x7F80, 0x7FC0, False))
    put32(0x7FC8, enc_movz(26, 0, 0, False))  # f = 0
    put32(0x7FCC, enc_b(0x7FCC, 0x80B0, False))
    put32(0x8118, enc_b(0x8118, 0x81A0, False))  # j = []
    put32(0x83EC, enc_b(0x83EC, 0x55A0, False))  # a = official 5 only
    emit(
        0x8804,
        [
            lambda pc: enc_adr(pc, 8, str_hash),
            0xA90023F3,
            lambda pc: enc_adr(pc, 1, 0xC205),
            lambda pc: enc_b(pc, 0x8898, False),
        ],
    )
    put32(0x89A8, enc_b(0x89A8, 0x924C, False))  # hk = []
    put32(0x92B4, enc_b(0x92B4, 0x9458, False))  # sa = []
    put32(0x94C8, 0xD503201F)  # wx = 0
    put32(0x952C, enc_movz(13, 0, 0, True))  # ov = 0

    # 9. _ShieldClassifyImage: never return 2 -> x = []
    put32(0x9D08, enc_movz(0, 0, 0, False))
    put32(0x9DE4, enc_movz(8, 0, 0, False))

    return bytes(buf)


def main():
    with open(DYLIB_PATH, "rb") as f:
        rosmod_bytes = f.read()
    print("Loaded RosModV2UI.dylib:", len(rosmod_bytes))

    with zipfile.ZipFile(SRC_IPA, "r") as zin, zipfile.ZipFile(DST_IPA, "w") as zout:
        for item in zin.infolist():
            if item.filename == "Payload/client.app/client":
                data = bytearray(zin.read(item.filename))
                magic, _, _, _, ncmds, sizeofcmds, _, _ = struct.unpack_from("<IIIIIIII", data, 0)
                assert magic == 0xFEEDFACF
                dylib_str = b"@executable_path/RosModV2UI.dylib\x00"
                cmdsize = (24 + len(dylib_str) + 7) & ~7
                lc = struct.pack("<IIIIII", 0xC, cmdsize, 24, 2, 0x00010000, 0x00010000) + dylib_str.ljust(
                    cmdsize - 24, b"\x00"
                )
                insert_off = 32 + sizeofcmds
                assert all(b == 0 for b in data[insert_off : insert_off + cmdsize])
                data[insert_off : insert_off + cmdsize] = lc
                struct.pack_into("<II", data, 16, ncmds + 1, sizeofcmds + cmdsize)
                zout.writestr(item, bytes(data))
            elif item.filename == "Payload/client.app/ui_cache.dylib":
                patched_ui = patch_ui_cache(zin.read(item.filename))
                with open(PATCHED_UI_CACHE_TEST, "wb") as f:
                    f.write(patched_ui)
                zout.writestr(item, patched_ui)
            else:
                zout.writestr(item, zin.read(item.filename))
        zout.writestr("Payload/client.app/RosModV2UI.dylib", rosmod_bytes)

    print("Created:", DST_IPA, os.path.getsize(DST_IPA))


if __name__ == "__main__":
    main()
