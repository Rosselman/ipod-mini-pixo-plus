#!/usr/bin/env python3
"""Modular builder for iPod Mini 2G (Pixo OS 1.4.1) firmware enhancements."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from dataclasses import dataclass, field
import hashlib
import io
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import zipfile

from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parent.parent
BASELINES_DIR = ROOT / "baselines"
EXTRACTED_DIR = ROOT / "extracted"
PATCHES_DIR = ROOT / "patches" / "enhanced_141"
BUILD_DIR = ROOT / "build"

DEFAULT_INPUT = BASELINES_DIR / "stock_mdfw.bin"
DEFAULT_OUTPUT = BUILD_DIR / "mini2g_141_enhanced_mdfw.bin"
DEFAULT_OSOS_OUTPUT = BUILD_DIR / "mini2g_141_enhanced_osos.bin"
DEFAULT_FEATURES = (
    "album_view,gapless,menu_scroll,artists_comp,hold_menu,volume_limit,perf_fixes,"
    "np_actions,sleep_shortcut,otg_actions,letters_scroll,disc_headings,scroll_hotpaths,"
    "lcd_serialization,timer_recovery,alarm_light,alarm_pattern,pomodoro,clock_shortcuts,"
    "media_filter,media_actions,skip_guard,about_battery,play_next,queue_actions,browse_actions,header_battery,sleep_eot,media_restart,jack_resume,np_spoken_meta,hw_tone,artist_chrono,browse_backstack,up_next,smart_scrobble,iem_audio,playlist_actions,bt_accessory,i18n,skip_shuffle,stopwatch,screen_lock,lyrics,search,screensaver,settings_submenus"
)

SECTOR = 0x200
HEADER_MAGIC_OFFSET = 0x100
HEADER_DIR_INFO_OFFSET = 0x104
DIR_BASE = 0x4200
DIR_SLOTS = 12
DIR_RECORD_SIZE = 40
EMPTY_DIR_SLOT = bytes(36) + b"\xff\xff\xff\xff"
OSOS_ENTRY = 0x4200
AUPD_ENTRY = 0x4228

OSOS_FILE_OFFSET = 0x4600
ORIG_OSOS_LEN = 0x33EC40
ORIG_OSOS_END = OSOS_FILE_OFFSET + ORIG_OSOS_LEN  # 0x343240
ORIG_AUPD_DEV_OFF = 0x343400
ORIG_AUPD_FILE_OFF = 0x343600
ORIG_AUPD_LEN = 0x109448
ORIG_AUPD_END = ORIG_AUPD_FILE_OFF + ORIG_AUPD_LEN  # 0x44CA48
MACPOD_32M_SIZE = 32 * 1024 * 1024
WINPOD_39M_SIZE = 41_094_144
FIXED_PARTITION_MIN_SIZE = 8 * 1024 * 1024
EXPECTED_MDFW_SIZE = MACPOD_32M_SIZE
EXPECTED_AUPD_STORED_CHK = 0x0843617B
EXPECTED_PRE_DPUA_TRAILER = 0x0033EE08

EXPECTED_STOCK_OSOS_SHA256 = (
    "346504450c5201a632cafa38312093fc04b402b4ca37c79d7ca4a4167bb8f34d"
)
EXPECTED_CLEAN_ALBUM_OSOS_SHA256 = (
    "2370c1305b6bef59882edf228508d7e5a6effd79dd09bbe4657732d13f36b726"
)
EXPECTED_STOCK_DPUA_SHA256 = (
    "62fab4bdca7c6645212f11d13152f8350c338c230bf2367ec807da98496437e9"
)
EXPECTED_STOCK_DPUA_SUM = 0x0843617B
EXPECTED_STOCK_DPUA_STORED_CHK = 0x0C13D674
EXPECTED_LEGACY_DPUA_SHA256 = (
    "78a86acdfa62a5121a6dcc4aa3a59e467d4b54940c5b4d604009465e0e91c469"
)
EXPECTED_LEGACY_DPUA_SUM = 0x0C13D674
EXPECTED_LEGACY_DPUA_STORED_CHK = 0x0843617B
EXPECTED_PRE_DPUA_HDR_SHA256 = (
    "3a2ee796f104895eac4cddf44d8263bda5e31d74bd21d97b5f5ed127b74600a0"
)

TEXT_BASE = 0x0033EC3C
TEXT_LIMIT = 0x00390000
BSS_BASE = 0x1452E670
END_MARKER = b"\x55\xaa\x55\xaa"

PIXO_ROOT = 0x1922C4
PIXO_DATA_BASE = 0x1951FC
PIXO_LOCALE_SIZES_OFF = 0x1699D8
PIXO_LOCALE_4CC_OFF = 0x169A20
PIXO_LOCALE_ROOTS_OFF = 0x317D30
PIXO_LOCALE_COUNT = 18
PIXO_TAG_EMIT_ORDER = ("BMap", "View", "Menu", "Str ", "TCmd")
CANONICAL_RESOURCE_STAGE_ORDER = (
    "album_view",
    "menu_scroll",
    "volume_limit",
    "np_actions",
    "sleep_shortcut",
    "otg_actions",
    "alarm_light",
    "pomodoro",
    "clock_shortcuts",
    "media_actions",
    "skip_guard",
    "about_battery",
    "play_next",
    "queue_actions",
    "browse_actions",
    "header_battery",
    "sleep_eot",
    "media_restart",
    "jack_resume",
    "np_spoken_meta",
    "hw_tone",
    "artist_chrono",
    "browse_backstack",
    "up_next",
    "iem_audio",
    "playlist_actions",
    "bt_accessory",
    "display_opts",
    "hold_menu",
    "stopwatch",
    "screen_lock",
    "lyrics",
    "search",
    "screensaver",
    "settings_submenus",
    "i18n",
)
FEATURE_DEPENDENCIES: dict[str, tuple[str, ...]] = {
    "album_view": (),
    "sleep_shortcut": ("np_actions",),
    "otg_actions": ("np_actions",),
    "disc_headings": ("letters_scroll",),
    "scroll_hotpaths": ("letters_scroll",),
    "timer_recovery": ("pomodoro",),
    "clock_shortcuts": ("pomodoro",),
    "alarm_pattern": ("alarm_light",),
    "media_actions": ("np_actions", "media_filter"),
    "skip_guard": ("media_filter",),
    "play_next": (),
    "queue_actions": ("play_next",),
    "browse_actions": ("queue_actions",),
    "header_battery": (),
    "sleep_eot": (),
    "media_restart": ("media_actions",),
    "jack_resume": (),
    "np_spoken_meta": ("media_filter",),
    "hw_tone": (),
    "artist_chrono": (),
    "browse_backstack": ("np_actions",),
    "up_next": ("np_actions", "play_next"),
    "smart_scrobble": (),
    "iem_audio": (),
    "playlist_actions": ("queue_actions",),
    "bt_accessory": (),
    "skip_shuffle": (),
    "stopwatch": (),
    "screen_lock": (),
    "lyrics": (),
    "search": (),
    "screensaver": (),
    "settings_submenus": (),
}

STARTUP_PATCHES = (
    (0x0000E8, 0x0033EC40, "osos_total_len"),
    (0x0002E8, 0x0433EC3C, "boot_end_marker_check"),
    (0x0004A8, 0x0433EC3C, "memmap_end_marker"),
    (0x0207A8, 0x000C8104, "scatter_bss_zero_len"),
    (0x0004B0, 0x1452E670, "startup_bss_end"),
)

# Album View UI resource regions in clean_album_osos.bin (must never be overwritten by hooks/inline edits)
ALBUM_VIEW_SPANS = (
    (0x1AEB74, 0x1AEE90),
    (0x1B07B4, 0x1B09EC),
    (0x1B0DB0, 0x1B0E74),
)

CFLAGS_COMMON = (
    "-march=armv4t",
    "-mcpu=arm7tdmi",
    "-marm",
    "-Os",
    "-ffreestanding",
    "-nostdlib",
    "-fno-builtin",
    "-fno-unwind-tables",
    "-fno-asynchronous-unwind-tables",
    "-fno-tree-loop-distribute-patterns",
    "-Wall",
    "-Wextra",
    "-Werror",
)


@dataclass(frozen=True)
class BranchHook:
    offset: int
    expected: int
    symbol: str
    mnemonic: str = "bl"


@dataclass(frozen=True)
class OverlayJump:
    offset: int
    expected_w0: int
    expected_w1: int
    symbol: str


@dataclass(frozen=True)
class InlineBlock:
    offset: int
    asm_path: Path
    expected_words: tuple[int, ...]


@dataclass(frozen=True)
class InsnEdit:
    offset: int
    expected: int
    asm_line: str


@dataclass(frozen=True)
class PtrEdit:
    offset: int
    expected: int
    symbol: str


@dataclass(frozen=True)
class RelVtableEdit:
    offset: int
    vtable_base: int
    expected: int
    symbol: str


@dataclass
class FeatureSpec:
    name: str
    c_sources: tuple[Path, ...] = ()
    asm_sources: tuple[Path, ...] = ()
    include_dirs: tuple[Path, ...] = ()
    defines: tuple[str, ...] = ()
    keep_symbols: tuple[str, ...] = ()
    branch_hooks: tuple[BranchHook, ...] = ()
    overlay_jumps: tuple[OverlayJump, ...] = ()
    inline_blocks: tuple[InlineBlock, ...] = ()
    insn_edits: tuple[InsnEdit, ...] = ()
    ptr_edits: tuple[PtrEdit, ...] = ()
    rel_vtable_edits: tuple[RelVtableEdit, ...] = ()
    defsyms: dict[str, int] = field(default_factory=dict)
    resource_mutator: Callable[["PixoResourceComposer"], dict] | None = None


@dataclass(frozen=True)
class TargetConfig:
    """Hardware, memory-map, Pixo resource, and container descriptor for a target iPod model."""

    name: str
    hw_ver: int
    cpp_define: str
    default_input: Path
    default_output: Path
    default_osos_output: Path
    default_elf: Path
    default_manifest: Path
    default_report: Path
    default_ipsw_member: str
    orig_osos_len: int
    text_base: int
    text_limit: int
    bss_base: int
    bss_heap_guard: int
    iram_base: int
    iram_end: int
    startup_patches: tuple[tuple[int, int, str], ...]
    scatter_bss_off: int
    pixo_root: int
    pixo_data_base: int
    pixo_locale_sizes_off: int
    pixo_locale_4cc_off: int
    pixo_locale_roots_off: int
    pixo_locale_sentinel_ptr: int
    tcmd_base_implicit_off: int
    album_view_spans: tuple[tuple[int, int], ...]
    stock_osos_sha256: str
    clean_album_osos_sha256: str | None
    dpua_variants: tuple[tuple[str, int, str, int, int], ...]
    pre_dpua_trailer: int
    symbol_map_path: Path | None = None


def _default_mini1g_input() -> Path:
    for candidate in (
        BASELINES_DIR / "mini1g" / "Firmware-3.2.6.1",
        BASELINES_DIR / "mini1g" / "3.1.4.1" / "Firmware-3.2.6.1",
        BASELINES_DIR / "mini1g" / "stock_mini1g_osos.bin",
    ):
        if candidate.exists():
            return candidate
    return BASELINES_DIR / "mini1g" / "3.1.4.1" / "Firmware-3.2.6.1"


MINI1G_SYMBOL_MAP_SHA256 = (
    "8098ad8d6ba0187ca1201d5601f16ca9e439585f1ac30c52d4c940691009cb1c"
)
MINI1G_BUILD_DIR = BUILD_DIR / "mini1g"

TARGETS: dict[str, TargetConfig] = {
    "mini2g": TargetConfig(
        name="mini2g",
        hw_ver=7,
        cpp_define="TARGET_MINI2G",
        default_input=DEFAULT_INPUT,
        default_output=DEFAULT_OUTPUT,
        default_osos_output=DEFAULT_OSOS_OUTPUT,
        default_elf=BUILD_DIR / "enhanced_141.elf",
        default_manifest=BUILD_DIR / "build_manifest.json",
        default_report=BUILD_DIR / "verification_report.md",
        default_ipsw_member="Firmware-7.1.4.1",
        orig_osos_len=ORIG_OSOS_LEN,
        text_base=TEXT_BASE,
        text_limit=TEXT_LIMIT,
        bss_base=BSS_BASE,
        bss_heap_guard=0x1453A000,
        iram_base=0x40000000,
        iram_end=0x40020000,
        startup_patches=STARTUP_PATCHES,
        scatter_bss_off=0x0207A8,
        pixo_root=PIXO_ROOT,
        pixo_data_base=PIXO_DATA_BASE,
        pixo_locale_sizes_off=PIXO_LOCALE_SIZES_OFF,
        pixo_locale_4cc_off=PIXO_LOCALE_4CC_OFF,
        pixo_locale_roots_off=PIXO_LOCALE_ROOTS_OFF,
        pixo_locale_sentinel_ptr=0x00192240,
        tcmd_base_implicit_off=0x1C7C32,
        album_view_spans=ALBUM_VIEW_SPANS,
        stock_osos_sha256=EXPECTED_STOCK_OSOS_SHA256,
        clean_album_osos_sha256=EXPECTED_CLEAN_ALBUM_OSOS_SHA256,
        dpua_variants=(
            (
                "stock_encrypted",
                ORIG_AUPD_LEN,
                EXPECTED_STOCK_DPUA_SHA256,
                EXPECTED_STOCK_DPUA_SUM,
                EXPECTED_STOCK_DPUA_STORED_CHK,
            ),
            (
                "legacy_decrypted",
                ORIG_AUPD_LEN,
                EXPECTED_LEGACY_DPUA_SHA256,
                EXPECTED_LEGACY_DPUA_SUM,
                EXPECTED_LEGACY_DPUA_STORED_CHK,
            ),
        ),
        pre_dpua_trailer=EXPECTED_PRE_DPUA_TRAILER,
        symbol_map_path=None,
    ),
    "mini1g": TargetConfig(
        name="mini1g",
        hw_ver=4,
        cpp_define="TARGET_MINI1G",
        default_input=_default_mini1g_input(),
        default_output=MINI1G_BUILD_DIR / "mini1g_141_enhanced_fw.bin",
        default_osos_output=MINI1G_BUILD_DIR / "mini1g_141_enhanced_osos.bin",
        default_elf=MINI1G_BUILD_DIR / "enhanced_141.elf",
        default_manifest=MINI1G_BUILD_DIR / "build_manifest.json",
        default_report=MINI1G_BUILD_DIR / "verification_report.md",
        default_ipsw_member="Firmware-3.2.6.1",
        orig_osos_len=0x33ECE8,
        text_base=0x0033ECE4,
        text_limit=0x00390000,
        bss_base=0x1452E6A8,
        bss_heap_guard=0x1453A000,
        iram_base=0x40000000,
        iram_end=0x40018000,
        startup_patches=(
            (0x0000E8, 0x0033ECE8, "osos_total_len"),
            (0x0002E8, 0x0433ECE4, "boot_end_marker_check"),
            (0x0004A8, 0x0433ECE4, "memmap_end_marker"),
            (0x020328, 0x000C8104, "scatter_bss_zero_len"),
            (0x0004B0, 0x1452E6A8, "startup_bss_end"),
        ),
        scatter_bss_off=0x020328,
        pixo_root=0x19260C,
        pixo_data_base=0x195544,
        pixo_locale_sizes_off=0x169D20,
        pixo_locale_4cc_off=0x169D68,
        pixo_locale_roots_off=0x318074,
        pixo_locale_sentinel_ptr=0x00192588,
        tcmd_base_implicit_off=0x1C7F62,
        album_view_spans=(
            (0x1AEEBC, 0x1AF1D8),
            (0x1B0AFC, 0x1B0D34),
            (0x1B10F8, 0x1B11BC),
            (0x1B11BC, 0x1B1280),
        ),
        stock_osos_sha256="2f844307acf62702fc247b19a148f35d497ce59d6ef7790b242200b5d64b09df",
        clean_album_osos_sha256=None,
        dpua_variants=(
            (
                "stock_encrypted",
                0x109448,
                "71a1c7a18453fe72783808bab092a2c2688e6244170fd2e5381a3a943d15d667",
                0x0842B04A,
                0x0C322350,
            ),
        ),
        pre_dpua_trailer=0x0033EE08,
        symbol_map_path=EXTRACTED_DIR / "mini1g_symbol_map.json",
    ),
}


def resolve_features_for_target(
    features: list[FeatureSpec], target: TargetConfig
) -> list[FeatureSpec]:
    """Translate Mini 2G FeatureSpec hook/edit/defsym offsets to the active target."""
    if target.symbol_map_path is None:
        return features

    raw_map = target.symbol_map_path.read_bytes()
    if target.name == "mini1g":
        map_sha = hashlib.sha256(raw_map).hexdigest()
        if map_sha != MINI1G_SYMBOL_MAP_SHA256:
            raise ValueError(
                f"Symbol map SHA-256 mismatch for {target.symbol_map_path}: "
                f"{map_sha} != {MINI1G_SYMBOL_MAP_SHA256}"
            )
    sym_map = json.loads(raw_map.decode("utf-8"))
    hooks_by_key = {
        (rec["kind"], int(rec["offset_2g"], 16)): rec
        for rec in sym_map["hook_records"]
    }
    defsyms_map = sym_map["defsyms"]

    def _lookup_hook(kind: str, off_2g: int, desc: str) -> dict:
        rec = hooks_by_key.get((kind, off_2g))
        if rec is None:
            raise ValueError(
                f"Missing {target.name} hook mapping for {kind} @ 0x{off_2g:06X} ({desc})"
            )
        return rec

    resolved: list[FeatureSpec] = []
    for feat in features:
        new_branch_hooks = []
        for h in feat.branch_hooks:
            rec = _lookup_hook("branch_hook", h.offset, h.symbol)
            if int(rec["expected_2g"], 16) != h.expected:
                raise ValueError(
                    f"Hook expected_2g mismatch at 0x{h.offset:06X} ({h.symbol}): "
                    f"spec=0x{h.expected:08X} map={rec['expected_2g']}"
                )
            new_branch_hooks.append(
                BranchHook(
                    offset=int(rec["offset_1g"], 16),
                    expected=int(rec["actual_1g"], 16),
                    symbol=h.symbol,
                    mnemonic=h.mnemonic,
                )
            )

        new_overlay_jumps = []
        for ov in feat.overlay_jumps:
            rec = _lookup_hook("overlay_jump", ov.offset, ov.symbol)
            exp2 = [int(x, 16) for x in rec["expected_2g"]]
            if exp2 != [ov.expected_w0, ov.expected_w1]:
                raise ValueError(
                    f"OverlayJump expected_2g mismatch at 0x{ov.offset:06X} ({ov.symbol})"
                )
            act1 = [int(x, 16) for x in rec["actual_1g"]]
            new_overlay_jumps.append(
                OverlayJump(
                    offset=int(rec["offset_1g"], 16),
                    expected_w0=act1[0],
                    expected_w1=act1[1],
                    symbol=ov.symbol,
                )
            )

        new_inline_blocks = []
        for blk in feat.inline_blocks:
            rec = _lookup_hook("inline_block", blk.offset, blk.asm_path.name)
            exp2 = tuple(int(x, 16) for x in rec["expected_2g"])
            if exp2 != blk.expected_words:
                raise ValueError(
                    f"InlineBlock expected_2g mismatch at 0x{blk.offset:06X} ({blk.asm_path.name})"
                )
            new_inline_blocks.append(
                InlineBlock(
                    offset=int(rec["offset_1g"], 16),
                    asm_path=blk.asm_path,
                    expected_words=tuple(int(x, 16) for x in rec["actual_1g"]),
                )
            )

        new_insn_edits = []
        for e in feat.insn_edits:
            rec = _lookup_hook("insn_edit", e.offset, e.asm_line)
            if int(rec["expected_2g"], 16) != e.expected:
                raise ValueError(
                    f"InsnEdit expected_2g mismatch at 0x{e.offset:06X} ({e.asm_line})"
                )
            off1 = int(rec["offset_1g"], 16)
            asm_line = e.asm_line
            m_br = re.match(
                r"^(b(?:eq|ne|hi|ls|cs|cc|lt|le|gt|ge|l)?)\s+0x([0-9a-fA-F]+)$",
                asm_line.strip(),
            )
            if m_br:
                tgt1 = int(m_br.group(2), 16) + (off1 - e.offset)
                asm_line = f"{m_br.group(1)} 0x{tgt1:08X}"
            new_insn_edits.append(
                InsnEdit(
                    offset=off1,
                    expected=int(rec["actual_1g"], 16),
                    asm_line=asm_line,
                )
            )

        new_ptr_edits = []
        for p in feat.ptr_edits:
            rec = _lookup_hook("ptr_edit", p.offset, p.symbol)
            if int(rec["expected_2g"], 16) != p.expected:
                raise ValueError(
                    f"PtrEdit expected_2g mismatch at 0x{p.offset:06X} ({p.symbol})"
                )
            new_ptr_edits.append(
                PtrEdit(
                    offset=int(rec["offset_1g"], 16),
                    expected=int(rec["actual_1g"], 16),
                    symbol=p.symbol,
                )
            )

        new_rel_vtables = []
        for rv in feat.rel_vtable_edits:
            rec = _lookup_hook("rel_vtable_edit", rv.offset, rv.symbol)
            if int(rec["expected_2g"], 16) != rv.expected or int(rec["vtable_base_2g"], 16) != rv.vtable_base:
                raise ValueError(
                    f"RelVtableEdit expected_2g mismatch at 0x{rv.offset:06X} ({rv.symbol})"
                )
            new_rel_vtables.append(
                RelVtableEdit(
                    offset=int(rec["offset_1g"], 16),
                    vtable_base=int(rec["vtable_base_1g"], 16),
                    expected=int(rec["actual_1g"], 16),
                    symbol=rv.symbol,
                )
            )

        new_defsyms: dict[str, int] = {}
        for k, v in feat.defsyms.items():
            drec = defsyms_map.get(k)
            if drec is None:
                raise ValueError(f"Missing {target.name} defsym mapping for {k}")
            if int(drec["addr_2g"], 16) != v:
                raise ValueError(
                    f"Defsym addr_2g mismatch for {k}: spec=0x{v:08X} map={drec['addr_2g']}"
                )
            new_defsyms[k] = int(drec["addr_1g"], 16)

        resolved.append(
            FeatureSpec(
                name=feat.name,
                c_sources=feat.c_sources,
                asm_sources=feat.asm_sources,
                include_dirs=feat.include_dirs,
                defines=feat.defines,
                keep_symbols=feat.keep_symbols,
                branch_hooks=tuple(new_branch_hooks),
                overlay_jumps=tuple(new_overlay_jumps),
                inline_blocks=tuple(new_inline_blocks),
                insn_edits=tuple(new_insn_edits),
                ptr_edits=tuple(new_ptr_edits),
                rel_vtable_edits=tuple(new_rel_vtables),
                defsyms=new_defsyms,
                resource_mutator=feat.resource_mutator,
            )
        )
    return resolved


def word(buf: bytes | bytearray, off: int) -> int:
    return struct.unpack_from("<I", buf, off)[0]


def pixo_records(blob: bytes) -> list[bytes]:
    """Split a Pixo count-prefixed View/Menu/Control resource into its child records."""
    count = word(blob, 0)
    out: list[bytes] = []
    cur = 4
    for _ in range(count):
        rec_size = 4 + word(blob, cur)
        if rec_size < 16 or rec_size % 4 != 0 or cur + rec_size > len(blob):
            raise ValueError(f"Malformed Pixo child record at +0x{cur:X} (size={rec_size})")
        out.append(blob[cur : cur + rec_size])
        cur += rec_size
    if cur != len(blob):
        raise ValueError(f"Trailing bytes in Pixo resource: parsed {cur} != {len(blob)}")
    return out


def tcmd_op(code: int, value: int) -> bytes:
    return bytes([code]) + struct.pack(">H", value)


def tcmd_int(value: int) -> bytes:
    return tcmd_op(0x58, abs(value)) + (b"\x22" if value < 0 else b"")


def tcmd_sym(value: int) -> bytes:
    return tcmd_op(0x3B, value)


def tcmd_call(command: int, *args: bytes, owner: int | None = None, keep: bool = False) -> bytes:
    target = tcmd_sym(command) if owner is None else (tcmd_sym(owner) + tcmd_op(0x35, command))
    return target + b"\x39" + b"".join(args) + tcmd_op(0x3A, len(args)) + (b"" if keep else b"\x02")


def tcmd_method(selector: int, *args: bytes, owner: int = 0x8A9, keep: bool = False) -> bytes:
    return tcmd_call(selector, *args, owner=owner, keep=keep)


def tcmd_parse(
    blob: bytes,
) -> tuple[int, int, int, int, tuple[int, ...], int, list[tuple[int, int, int, int, bytes]]]:
    """Parse a Pixo 1.4.1 TCmd 0x2380 ScriptVM table."""
    max_atom = word(blob, 0)
    head = 8 + 4 * struct.unpack_from("<H", blob, 6)[0]
    count, explicit = struct.unpack_from("<HH", blob, head)
    explicit_ids = struct.unpack_from(f"<{explicit}H", blob, head + 4)
    table = (head + 4 + explicit * 2 + 3) & ~3
    offsets = struct.unpack_from(f"<{count + 1}I", blob, table)
    body = table + 4 * (count + 1)
    footer = body + offsets[-1]
    if offsets[0] != 0 or footer + 4 > len(blob):
        raise ValueError("Invalid TCmd offset table bounds")
    funcs: list[tuple[int, int, int, int, bytes]] = []
    for begin, end in zip(offsets, offsets[1:]):
        if end - begin < 12 or body + end > len(blob):
            raise ValueError("Invalid TCmd function extent")
        atom, argc, local, stack, size = struct.unpack_from("<5H", blob, body + begin)
        if size % 2 != 0 or size + 12 > end - begin:
            raise ValueError(f"Unaligned/truncated TCmd function atom {atom}")
        funcs.append((atom, argc, local, stack, blob[body + begin + 10 : body + begin + 10 + size]))
    return max_atom, head, count, explicit, explicit_ids, footer, funcs


def tcmd_serialize(
    orig_blob: bytes,
    max_atom: int,
    head: int,
    explicit_ids: tuple[int, ...],
    footer: int,
    funcs: list[tuple[int, int, int, int, bytes]],
) -> bytes:
    """Serialize a modified TCmd 0x2380 blob with even-byte code padding and 4-byte table align."""
    body = bytearray()
    offsets = [0]
    for atom, argc, local, stack, code in funcs:
        padded = code + bytes(len(code) % 2)
        body.extend(struct.pack("<5H", atom, argc, local, stack, len(padded)) + padded + b"\x00\x00")
        offsets.append(len(body))
    header = bytearray(orig_blob[:head])
    struct.pack_into("<I", header, 0, max_atom)
    header.extend(struct.pack("<HH", len(funcs), len(explicit_ids)))
    header.extend(struct.pack(f"<{len(explicit_ids)}H", *explicit_ids))
    header.extend(bytes(-len(header) % 4))
    out = bytes(header) + struct.pack(f"<{len(offsets)}I", *offsets) + bytes(body) + orig_blob[footer:]
    if len(out) % 2 != 0:
        raise ValueError(f"TCmd 0x2380 length must remain even, got {len(out)}")
    return out


def _infer_target_from_osos(stock_osos: bytes) -> TargetConfig:
    for tgt in TARGETS.values():
        if len(stock_osos) == tgt.orig_osos_len:
            return tgt
    return TARGETS["mini2g"]


def validate_tcmd_profile(
    stock_osos: bytes, tcmd_blob: bytes, target: TargetConfig | None = None
) -> None:
    """Validate ScriptVM function/global ranges so script_globals never shadows explicit atoms."""
    tgt = target if target is not None else _infer_target_from_osos(stock_osos)
    base_implicit = struct.unpack_from("<H", stock_osos, tgt.tcmd_base_implicit_off)[0]
    if base_implicit != 1699:
        raise ValueError(
            f"Unexpected 1.4.1 implicit function base @0x{tgt.tcmd_base_implicit_off:X}: {base_implicit}"
        )
    max_atom, _, count, explicit, explicit_ids, footer, funcs = tcmd_parse(tcmd_blob)
    if count < explicit or base_implicit + (count - explicit) != 2217:
        raise ValueError(f"Unexpected TCmd implicit range: count={count}, explicit={explicit}")
    if any(2217 <= atom < 2287 for atom in explicit_ids):
        raise ValueError(f"Explicit ScriptVM function shadows implicit global 2217..2286: {explicit_ids}")
    num_globals, global_zero = struct.unpack_from("<HH", tcmd_blob, footer)
    if (num_globals, global_zero) != (70, 0):
        raise ValueError("Changed ScriptVM global declaration footer (expected (70, 0))")
    implicit_count = count - explicit
    for idx, (atom, _, _, _, code) in enumerate(funcs):
        expected = base_implicit + idx if idx < implicit_count else explicit_ids[idx - implicit_count]
        if atom != expected or len(code) % 2 != 0:
            raise ValueError(f"Invalid TCmd atom/alignment at index {idx}: atom={atom}, exp={expected}")
    expected_max = max([base_implicit + implicit_count + num_globals, *(a + 1 for a in explicit_ids)])
    if max_atom != expected_max:
        raise ValueError(f"Invalid TCmd max_atom={max_atom}, expected {expected_max}")


class PixoResourceComposer:
    """In-memory single-pass Pixo OS resource composer for 1.4.1 (MAIN + 18 locale bundles)."""

    def __init__(self, base_osos: bytes, target: TargetConfig | None = None) -> None:
        self.target = target if target is not None else _infer_target_from_osos(base_osos)
        tgt = self.target
        self.base_osos = base_osos
        data_base = tgt.pixo_root + word(base_osos, tgt.pixo_root + 4)
        if data_base != tgt.pixo_data_base:
            raise ValueError(
                f"Unexpected Pixo data_base 0x{data_base:X}, expected 0x{tgt.pixo_data_base:X}"
            )
        group_count = word(base_osos, tgt.pixo_root + 8)
        self.headers: dict[str, int] = {}
        self.orig_entries: dict[str, dict[int, tuple[int, int]]] = {}
        for i in range(group_count):
            hdr = tgt.pixo_root + 12 + 16 * i
            tag = base_osos[hdr : hdr + 4][::-1].decode("ascii")
            count = word(base_osos, hdr + 4)
            tbl = tgt.pixo_root + word(base_osos, hdr + 12)
            entries: dict[int, tuple[int, int]] = {}
            keys: list[int] = []
            for key, rel_off, size in struct.iter_unpack("<III", base_osos[tbl : tbl + 12 * count]):
                entries[key] = (tgt.pixo_data_base + rel_off, size)
                keys.append(key)
            if keys != sorted(set(keys)):
                raise ValueError(f"Unsorted or duplicate stock Pixo table for {tag!r}")
            self.headers[tag] = hdr
            self.orig_entries[tag] = entries
        self.overrides: dict[str, dict[int, bytes]] = {}
        self.in_place_overrides: dict[tuple[str, int], bytes] = {}
        self.locales: dict[str, dict] = {}
        self._parse_stock_locales(base_osos)
        self.locale_overrides: dict[str, dict[int, bytes]] = {}
        self.change_log: list[dict] = []
        self.meta: dict[str, object] = {}

    def _parse_stock_locales(self, base_osos: bytes) -> None:
        tgt = self.target
        sentinel_4cc = base_osos[
            tgt.pixo_locale_4cc_off + 4 * PIXO_LOCALE_COUNT : tgt.pixo_locale_4cc_off + 4 * (PIXO_LOCALE_COUNT + 1)
        ]
        if sentinel_4cc != b"nil\x00":
            raise ValueError(f"Unexpected locale 4CC terminator: {sentinel_4cc!r}")
        end_ptr = word(base_osos, tgt.pixo_locale_roots_off + 4 * PIXO_LOCALE_COUNT)
        nil_ptr = word(base_osos, tgt.pixo_locale_roots_off + 4 * (PIXO_LOCALE_COUNT + 1))
        if end_ptr != tgt.pixo_locale_sentinel_ptr or nil_ptr != 0:
            raise ValueError(
                f"Unexpected locale root pointer sentinel: (0x{end_ptr:08X}, 0x{nil_ptr:08X})"
            )

        for idx in range(PIXO_LOCALE_COUNT):
            code = base_osos[tgt.pixo_locale_4cc_off + 4 * idx : tgt.pixo_locale_4cc_off + 4 * (idx + 1)][::-1].decode("ascii")
            block_size = word(base_osos, tgt.pixo_locale_sizes_off + 4 * idx)
            lang_root = word(base_osos, tgt.pixo_locale_roots_off + 4 * idx)
            if word(base_osos, lang_root) != 3:
                raise ValueError(f"Unexpected Pixo locale version for {code!r} at 0x{lang_root:06X}")
            lang_data_base = lang_root + word(base_osos, lang_root + 4)
            gcnt = word(base_osos, lang_root + 8)
            str_hdr = None
            orig_entries: dict[int, tuple[int, int]] = {}
            for g in range(gcnt):
                hdr = lang_root + 12 + 16 * g
                tag = base_osos[hdr : hdr + 4][::-1].decode("ascii")
                if tag != "Str ":
                    continue
                count = word(base_osos, hdr + 4)
                sorted_flag = word(base_osos, hdr + 8)
                if sorted_flag != 0:
                    raise ValueError(f"Unexpected non-zero sorted_flag={sorted_flag} in {code!r} Str ")
                tbl = lang_root + word(base_osos, hdr + 12)
                keys: list[int] = []
                for key, rel_off, size in struct.iter_unpack("<III", base_osos[tbl : tbl + 12 * count]):
                    orig_entries[key] = (lang_data_base + rel_off, size)
                    keys.append(key)
                if keys != sorted(set(keys)):
                    raise ValueError(f"Unsorted or duplicate stock Str table in locale {code!r}")
                str_hdr = hdr
                break
            if str_hdr is None:
                raise ValueError(f"Missing Str group in locale {code!r}")
            self.locales[code] = {
                "index": idx,
                "root": lang_root,
                "size": block_size,
                "data_base": lang_data_base,
                "str_header": str_hdr,
                "orig_entries": orig_entries,
            }

    def has_key(self, tag: str, res_id: int) -> bool:
        return res_id in self.overrides.get(tag, {}) or res_id in self.orig_entries[tag]

    def get(self, tag: str, res_id: int) -> bytes:
        if tag in self.overrides and res_id in self.overrides[tag]:
            return self.overrides[tag][res_id]
        if (tag, res_id) in self.in_place_overrides:
            return self.in_place_overrides[(tag, res_id)]
        off, size = self.orig_entries[tag][res_id]
        return self.base_osos[off : off + size]

    def put(self, tag: str, res_id: int, blob: bytes, require_new: bool = False) -> None:
        if tag not in self.headers:
            raise ValueError(f"Unknown Pixo resource group {tag!r}")
        if (tag, res_id) in self.in_place_overrides:
            raise ValueError(f"Resource {tag} 0x{res_id:X} already modified in-place")
        if require_new and self.has_key(tag, res_id):
            raise ValueError(f"Resource {tag} 0x{res_id:X} already exists")
        self.overrides.setdefault(tag, {})[res_id] = bytes(blob)

    def put_in_place(self, tag: str, res_id: int, blob: bytes) -> None:
        """Register an exact-length in-place Pixo resource mutation (zero tail relocation)."""
        if tag not in self.headers:
            raise ValueError(f"Unknown Pixo resource group {tag!r}")
        if res_id not in self.orig_entries[tag]:
            raise ValueError(f"In-place mutation requires existing {tag} 0x{res_id:X}")
        if tag in self.overrides and res_id in self.overrides[tag]:
            raise ValueError(f"Resource {tag} 0x{res_id:X} already overridden in tail")
        _, orig_size = self.orig_entries[tag][res_id]
        if len(blob) != orig_size:
            raise ValueError(
                f"In-place {tag} 0x{res_id:X} size mismatch: {len(blob)} != {orig_size}"
            )
        self.in_place_overrides[(tag, res_id)] = bytes(blob)

    def has_locale(self, locale: str) -> bool:
        return locale in self.locales

    def has_locale_str(self, locale: str, res_id: int) -> bool:
        if locale not in self.locales:
            return False
        return res_id in self.locale_overrides.get(locale, {}) or res_id in self.locales[locale]["orig_entries"]

    def get_locale_str(self, locale: str, res_id: int) -> bytes:
        if locale not in self.locales:
            raise ValueError(f"Unknown locale {locale!r}")
        if locale in self.locale_overrides and res_id in self.locale_overrides[locale]:
            return self.locale_overrides[locale][res_id]
        off, size = self.locales[locale]["orig_entries"][res_id]
        return self.base_osos[off : off + size]

    def put_locale_str(self, locale: str, res_id: int, blob: bytes, require_new: bool = False) -> None:
        if locale not in self.locales:
            raise ValueError(f"Unknown locale {locale!r}")
        if not blob.endswith(b"\x00"):
            raise ValueError(f"Locale {locale!r} Str 0x{res_id:X} must be NUL-terminated")
        blob[:-1].decode("utf-8")
        if require_new and self.has_locale_str(locale, res_id):
            raise ValueError(f"Locale {locale!r} Str 0x{res_id:X} already exists")
        self.locale_overrides.setdefault(locale, {})[res_id] = bytes(blob)

    def has_changes(self) -> bool:
        return (
            any(bool(v) for v in self.overrides.values())
            or any(bool(v) for v in self.locale_overrides.values())
            or bool(self.in_place_overrides)
        )

    def emit(self, extended: bytearray) -> dict:
        """Apply in-place mutations and append mutated payloads/tables with 4-byte alignment."""
        if not self.has_changes():
            return {
                "resource_tail_bytes": 0,
                "in_place": [],
                "groups": {},
                "locales": {},
                "mutations": [],
            }

        tgt = self.target
        in_place_log: list[dict] = []
        for (tag, res_id), blob in sorted(self.in_place_overrides.items()):
            orig_off, orig_size = self.orig_entries[tag][res_id]
            if orig_off + orig_size > tgt.text_base or len(blob) != orig_size:
                raise ValueError(f"Invalid in-place target {tag} 0x{res_id:X} @0x{orig_off:X}")
            extended[orig_off : orig_off + orig_size] = blob
            in_place_log.append({
                "tag": tag,
                "id": f"0x{res_id:X}",
                "offset": f"0x{orig_off:06X}",
                "size": orig_size,
            })

        has_tail = any(bool(v) for v in self.overrides.values()) or any(
            bool(v) for v in self.locale_overrides.values()
        )
        if not has_tail:
            return {
                "resource_tail_bytes": 0,
                "in_place": in_place_log,
                "groups": {},
                "locales": {},
                "mutations": list(self.change_log),
            }

        tail_start = len(extended)
        groups_log: dict[str, dict] = {}
        for tag in PIXO_TAG_EMIT_ORDER:
            mutated = self.overrides.get(tag)
            if not mutated:
                continue
            hdr = self.headers[tag]
            check_album_view_non_collision(hdr, 16, target=tgt)
            entries = dict(self.orig_entries[tag])
            placed_info: dict[str, dict] = {}
            for key in sorted(mutated):
                blob = mutated[key]
                if tag == "TCmd" and len(blob) % 2 != 0:
                    raise ValueError(f"TCmd resource 0x{key:X} has odd length {len(blob)}")
                extended.extend(bytes(-len(extended) % 4))
                at = len(extended)
                if at % 4 != 0:
                    raise ValueError(f"Unaligned payload placement at 0x{at:X}")
                extended.extend(blob)
                entries[key] = (at, len(blob))
                placed_info[f"0x{key:X}"] = {"offset": f"0x{at:06X}", "size": len(blob)}

            extended.extend(bytes(-len(extended) % 4))
            tbl_at = len(extended)
            if tbl_at % 4 != 0:
                raise ValueError(f"Unaligned directory table placement at 0x{tbl_at:X}")
            table_bytes = b"".join(
                struct.pack("<III", key, off - tgt.pixo_data_base, size)
                for key, (off, size) in sorted(entries.items())
            )
            extended.extend(table_bytes)
            struct.pack_into("<I", extended, hdr + 4, len(entries))
            struct.pack_into("<I", extended, hdr + 12, tbl_at - tgt.pixo_root)
            groups_log[tag] = {
                "header": f"0x{hdr:06X}",
                "count": len(entries),
                "table_offset": f"0x{tbl_at:06X}",
                "resources": placed_info,
            }

        locales_log: dict[str, dict] = {}
        for code in sorted(self.locale_overrides, key=lambda c: self.locales[c]["index"]):
            mutated = self.locale_overrides[code]
            if not mutated:
                continue
            loc = self.locales[code]
            hdr = loc["str_header"]
            lang_root = loc["root"]
            lang_data_base = loc["data_base"]
            check_album_view_non_collision(hdr, 16, target=tgt)
            entries = dict(loc["orig_entries"])
            placed_info: dict[str, dict] = {}
            added_keys: list[str] = []
            for key in sorted(mutated):
                blob = mutated[key]
                extended.extend(bytes(-len(extended) % 4))
                at = len(extended)
                if at % 4 != 0:
                    raise ValueError(f"Unaligned locale payload placement at 0x{at:X}")
                extended.extend(blob)
                entries[key] = (at, len(blob))
                key_str = f"0x{key:04X}"
                placed_info[key_str] = {"offset": f"0x{at:06X}", "size": len(blob)}
                added_keys.append(key_str)

            extended.extend(bytes(-len(extended) % 4))
            tbl_at = len(extended)
            if tbl_at % 4 != 0:
                raise ValueError(f"Unaligned locale Str table placement at 0x{tbl_at:X}")
            table_bytes = b"".join(
                struct.pack("<III", key, off - lang_data_base, size)
                for key, (off, size) in sorted(entries.items())
            )
            extended.extend(table_bytes)
            struct.pack_into("<I", extended, hdr + 4, len(entries))
            struct.pack_into("<I", extended, hdr + 12, tbl_at - lang_root)
            locales_log[code] = {
                "index": loc["index"],
                "root": f"0x{lang_root:06X}",
                "data_base": f"0x{lang_data_base:06X}",
                "header": f"0x{hdr:06X}",
                "orig_count": len(loc["orig_entries"]),
                "count": len(entries),
                "table_offset": f"0x{tbl_at:06X}",
                "added_keys": added_keys,
                "resources": placed_info,
            }

        extended.extend(bytes(-len(extended) % 4))
        return {
            "resource_tail_bytes": len(extended) - tail_start,
            "in_place": in_place_log,
            "groups": groups_log,
            "locales": locales_log,
            "mutations": list(self.change_log),
        }


ALBUM_VIEW_SPECS: tuple[tuple[int, int, tuple[tuple[int, int, int, bytes, int, int, tuple[tuple[int, int, int], ...]], ...]], ...] = (
    (
        0x2634,
        2,
        (
            (0, 0x60, 0x3080, b"Cntl", 0x3325, 0x3325, ((0x24, 0x0000000F, 0x00000005),)),
        ),
    ),
    (
        0x2637,
        3,
        (
            (0, 0x4C, 0x1280, b"BMap", 0x25B4, 0x25B4, ((0x24, 0x0000000D, 0x00000003),)),
            (2, 0x4C, 0x1280, b"BMap", 0x25B5, 0x25B5, ((0x24, 0x0000000D, 0x00000003),)),
        ),
    ),
    (
        0x2639,
        3,
        (
            (1, 0x60, 0x3080, b"Cntl", 0x3325, 0x3325, ((0x24, 0x0000000F, 0x00000005),)),
        ),
    ),
    (
        0x263A,
        1,
        (
            (0, 0x5C, 0x4800, b"Cntl", 0x3327, 0x3327, ((0x24, 0x00000008, 0x00000003),)),
        ),
    ),
    (
        0x3308,
        7,
        (
            (
                2,
                0x58,
                0x1580,
                b"Str ",
                0x3366,
                0x3322,
                (
                    (0x0C, 0x00003366, 0x00003322),
                    (0x18, 0x00000200, 0x00000800),
                    (0x20, 0x00000100, 0x80000002),
                    (0x24, 0x00000000, 0x0000002A),
                    (0x2C, 0x00000400, 0x80000002),
                    (0x30, 0x00000001, 0x00000002),
                    (0x38, 0x80000008, 0x80000002),
                    (0x3C, 0x00000009, 0x0000000D),
                    (0x44, 0x80000014, 0x80000002),
                    (0x48, 0x00000000, 0xFFFFFFFE),
                    (0x4C, 0x25540000, 0x257D0000),
                    (0x54, 0x00000000, 0x00000004),
                ),
            ),
            (
                3,
                0x4C,
                0x1280,
                b"BMap",
                0x2624,
                0x2624,
                (
                    (0x20, 0x00000100, 0x80000002),
                    (0x24, 0x00000000, 0x00000004),
                ),
            ),
            (5, 0x50, 0x2F00, b"None", 0xFF3E, 0xFF3E, ((0x24, 0x00000029, 0x00000020),)),
            (6, 0x50, 0x1100, b"None", 0xFF3D, 0xFF3D, ((0x24, 0x00000014, 0x0000000E),)),
        ),
    ),
    (
        0x3312,
        2,
        (
            (0, 0x68, 0x3180, b"Str ", 0x3320, 0x3320, ((0x3C, 0x0000000F, 0x0000000D),)),
            (1, 0x58, 0x1580, b"Str ", 0x3321, 0x3321, ((0x3C, 0x0000000F, 0x0000000D),)),
        ),
    ),
)


def apply_album_view_to_views(
    get_view: Callable[[int], bytes],
    put_view: Callable[[int, bytes], None],
    *,
    revert: bool = False,
) -> list[str]:
    """Apply or revert the 32-byte Now Playing Album View layout across 6 Pixo Views."""
    touched: list[str] = []
    for vid, exp_count, child_specs in ALBUM_VIEW_SPECS:
        blob = get_view(vid)
        recs = [bytearray(r) for r in pixo_records(blob)]
        if len(recs) != exp_count:
            raise ValueError(f"Unexpected View 0x{vid:04X} child count: {len(recs)} != {exp_count}")
        for idx, exp_len, exp_cls, exp_tag, stock_prop, clean_prop, field_edits in child_specs:
            child = recs[idx]
            exp_prop = clean_prop if revert else stock_prop
            if (
                len(child) != exp_len
                or word(child, 4) != exp_cls
                or child[8:12][::-1] != exp_tag
                or word(child, 12) != exp_prop
            ):
                raise ValueError(
                    f"Unexpected View 0x{vid:04X}[{idx}] structure "
                    f"(len=0x{len(child):X}, cls=0x{word(child, 4):X}, "
                    f"tag={child[8:12][::-1]!r}, prop=0x{word(child, 12):X})"
                )
            for off, stock_w, clean_w in field_edits:
                src_w = clean_w if revert else stock_w
                dst_w = stock_w if revert else clean_w
                got_w = word(child, off)
                if got_w != src_w:
                    raise ValueError(
                        f"Unexpected View 0x{vid:04X}[{idx}]+0x{off:02X}: "
                        f"got 0x{got_w:08X}, expected 0x{src_w:08X}"
                    )
                struct.pack_into("<I", child, off, dst_w)
        new_blob = struct.pack("<I", len(recs)) + b"".join(recs)
        if len(new_blob) != len(blob):
            raise ValueError(f"Album View 0x{vid:04X} mutated length changed")
        put_view(vid, new_blob)
        touched.append(f"0x{vid:04X}")
    return touched


def mutate_album_view_resources(composer: PixoResourceComposer) -> dict:
    """Apply the 32-byte Now Playing Line 3 Album View patch in-place (plus HW-34 View 0x3313 alignment)."""
    views = apply_album_view_to_views(
        lambda vid: composer.get("View", vid),
        lambda vid, blob: composer.put_in_place("View", vid, blob),
        revert=False,
    )
    v3313_aligned = False
    if "enabled_features" in composer.meta:
        v3313 = composer.get("View", 0x3313)
        v3313_recs = [bytearray(r) for r in pixo_records(v3313)]
        if (
            len(v3313_recs) != 2
            or len(v3313_recs[0]) != 0x68
            or word(v3313_recs[0], 4) != 0x3180
            or word(v3313_recs[0], 12) != 0x5001
            or word(v3313_recs[0], 0x3C) != 15
            or len(v3313_recs[1]) != 0x58
            or word(v3313_recs[1], 4) != 0x1580
            or word(v3313_recs[1], 12) != 0x5006
            or word(v3313_recs[1], 0x3C) != 15
        ):
            raise ValueError("Unexpected stock View 0x3313 layout for HW-34 alignment")
        struct.pack_into("<I", v3313_recs[0], 0x3C, 13)
        struct.pack_into("<I", v3313_recs[1], 0x3C, 13)
        composer.put_in_place("View", 0x3313, struct.pack("<I", 2) + bytes(v3313_recs[0]) + bytes(v3313_recs[1]))
        views.append("0x3313")
        v3313_aligned = True
    info = {
        "feature": "album_view",
        "views": views,
        "in_place_bytes": 40 if v3313_aligned else 32,
        "view_3313_aligned": v3313_aligned,
    }
    composer.change_log.append(info)
    return info


def _apply_hw34_atom_1867_fix(composer: PixoResourceComposer) -> None:
    """Patch TCmd Atom 1867 (post-np_actions) to unconditionally select View 0x3312 for Podcast frame-0 alignment."""
    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, orig_funcs = tcmd_parse(tcmd_blob)
    call_3313 = tcmd_method(0x88, tcmd_int(0x3313), owner=0x8AA)
    call_3312 = tcmd_method(0x88, tcmd_int(0x3312), owner=0x8AA)
    old_branch = (
        tcmd_method(0x137, owner=0x8B9, keep=True)
        + tcmd_op(0x07, 3 + len(call_3313) + 3)
        + call_3313
        + tcmd_op(0x06, 3 + len(call_3312))
        + call_3312
    )
    updated_funcs: list[tuple[int, int, int, int, bytes]] = []
    found = False
    for atom, argc, local, stack, code in orig_funcs:
        if atom == 1867:
            if code.count(old_branch) != 1:
                raise ValueError(f"Unexpected TCmd Atom 1867 0x3313/0x3312 branch count {code.count(old_branch)}")
            code = code.replace(old_branch, call_3312, 1)
            found = True
        updated_funcs.append((atom, argc, local, stack, code))
    if not found:
        raise ValueError("Missing TCmd Atom 1867 for HW-34 fix")
    new_tcmd = tcmd_serialize(tcmd_blob, max_atom, head, explicit_ids, footer, updated_funcs)
    validate_tcmd_profile(composer.base_osos, new_tcmd, target=composer.target)
    composer.put("TCmd", 0x2380, new_tcmd)
    composer.change_log.append({"feature": "hw34_atom1867", "tcmd_rewrites": [1867]})


def mutate_menu_scroll_resources(composer: PixoResourceComposer) -> dict:
    """Promote 7 missing 1.4.1 music-list Views to 2-child scrolling selected rows."""
    targets = (
        (0x3301, 0xFFFFFF4D, 0x3367),
        (0x3302, 0xFFFFFF4B, 0x336A),
        (0x3303, 0xFFFFFF41, 0x336B),
        (0x3304, 0xFFFFFF43, 0x336C),
        (0x3305, 0xFFFFFF3F, 0x336D),
        (0x3307, 0xFFFFFF4F, 0x336F),
        (0x330F, 0xFFFFFF55, 0x3374),
    )
    created: list[str] = []
    for idx, (list_id, row_id, label_id) in enumerate(targets):
        new_id = 0x6000 + idx
        parent = composer.get("View", list_id)
        row = composer.get("View", row_id)
        if (len(parent), word(parent, 0), word(parent, 8), word(parent, 16)) != (
            84, 1, 0x1780, row_id & 0xFFFF
        ):
            raise ValueError(f"Unexpected 1.4.1 list View 0x{list_id:04X}")
        children = pixo_records(row)
        selected = bytearray(row[:4])
        promoted = 0
        for child_raw in children:
            child = bytearray(child_raw)
            if word(child, 12) == label_id:
                if (len(child), word(child, 4), word(child, 8)) != (0x58, 0x1580, 0x53747220):
                    raise ValueError(f"Unexpected label 0x{label_id:04X} in View 0x{row_id:08X}")
                struct.pack_into("<II", child, 0, 0x64, 0x3180)
                child.extend(struct.pack("<4I", 140, 1250, 8, 25))
                promoted += 1
            selected.extend(child)
        if promoted != 1:
            raise ValueError(f"Unexpected promoted label count ({promoted}) in 0x{row_id:08X}")
        composer.put("View", new_id, bytes(selected), require_new=True)
        clone = bytearray(parent[4:])
        struct.pack_into("<I", clone, 12, new_id)
        composer.put("View", list_id, struct.pack("<I", 2) + parent[4:] + bytes(clone))
        created.append(f"0x{list_id:04X}->0x{new_id:04X}")
    info = {"feature": "menu_scroll", "lists": created}
    composer.change_log.append(info)
    return info


def mutate_hold_menu_resources(composer: PixoResourceComposer) -> dict:
    """Patch TCmd 0x2380 atom 1972 (0x07B4) and add Settings -> Hold Menu (Home / Light) toggle row."""
    for key in (0x610B, 0x610C, 0x610D):
        for tag in ("View", "Menu", "Str "):
            if composer.has_key(tag, key):
                raise ValueError(f"hold_menu key {tag} 0x{key:04X} already allocated")
        for code in composer.locales:
            if composer.has_locale_str(code, key):
                raise ValueError(f"hold_menu locale {code!r} Str 0x{key:04X} already allocated")

    old_code = bytes.fromhex("3b08b83500cb395400003a0001024305")
    backlight_branch = tcmd_method(0xCB, tcmd_op(0x54, 0), owner=0x8B8) + b"\x43\x05"
    go_home_branch = tcmd_call(1720, tcmd_sym(1707)) + b"\x43\x05"
    check_main = (
        tcmd_method(0x7F, tcmd_sym(1734), owner=0x8A9, keep=True)
        + tcmd_op(0x07, 3 + len(backlight_branch))
    )
    new_code = (
        tcmd_method(0x13F, tcmd_int(0x610B), tcmd_int(0x2780), owner=0x8C6, keep=True)
        + tcmd_int(0x610C)
        + b"\x12"
        + tcmd_op(0x07, 3 + len(check_main))
        + check_main
        + backlight_branch
        + go_home_branch
    )
    if len(new_code) != 68:
        raise ValueError(f"Unexpected hold_menu atom 1972 len {len(new_code)}")

    blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, funcs = tcmd_parse(blob)
    patched = False
    new_funcs: list[tuple[int, int, int, int, bytes]] = []
    for atom, argc, local, stack, code in funcs:
        if atom == 1972:
            if code != old_code:
                raise ValueError(f"Unexpected 1.4.1 atom 1972 bytecode: {code.hex()}")
            new_funcs.append((atom, argc, local, max(stack, 4), new_code))
            patched = True
        else:
            new_funcs.append((atom, argc, local, stack, code))
    if not patched:
        raise ValueError("Missing TCmd 0x2380 atom 1972")
    new_tcmd = tcmd_serialize(blob, max_atom, head, explicit_ids, footer, new_funcs)
    validate_tcmd_profile(composer.base_osos, new_tcmd, target=composer.target)
    composer.put("TCmd", 0x2380, new_tcmd)

    # Prepend Hold Menu (0x610B) inline toggle row at index [0] of Settings -> Main Menu (0x278F)
    rows_278d = pixo_records(composer.get("Menu", 0x278D))
    repeat_matches = [r for r in rows_278d if len(r) == 40 and word(r, 24) == 0x27B9]
    if len(repeat_matches) != 1:
        raise ValueError(f"Unexpected Settings Menu 0x278D Repeat count ({len(repeat_matches)})")
    template = repeat_matches[0]
    if (word(template, 4), word(template, 8), word(template, 12), word(template, 28)) != (
        0x26,
        0x1B42,
        2007 * 4 + 2,
        0x2780,
    ):
        raise ValueError("Unexpected Settings Menu 0x278D Repeat template row")
    hm_row = bytearray(template)
    for off, val in ((16, 0), (20, 0x610B), (24, 0x610B), (32, 0x610B)):
        struct.pack_into("<I", hm_row, off, val)
    rows_278f = pixo_records(composer.get("Menu", 0x278F))
    new_rows_278f = [bytes(hm_row)] + rows_278f
    composer.put("Menu", 0x278F, struct.pack("<I", len(new_rows_278f)) + b"".join(new_rows_278f))

    for key, txt in ((0x610B, b"Hold Menu\x00"), (0x610C, b"Home\x00"), (0x610D, b"Light\x00")):
        composer.put("Str ", key, txt, require_new=True)

    info = {
        "feature": "hold_menu",
        "tcmd_atom": 1972,
        "menu": "0x278F",
        "insert_at": 0,
        "menu_278f_rows": len(new_rows_278f),
        "prop_id": "0x610B",
        "str_ids": ["0x610B", "0x610C", "0x610D"],
    }
    composer.change_log.append(info)
    return info


def mutate_lyrics_resources(composer: PixoResourceComposer) -> dict:
    """Compose Phase 34B Now Playing Embedded Lyrics View 0x616A, BitmapView 0x616C, Settings 0x6169 & TCmd 0x2380."""
    prop_id = 0x6169
    view_id = 0x616A
    bmp_id = 0x616C
    for k in (prop_id, view_id, bmp_id):
        for tag in composer.headers:
            if composer.has_key(tag, k):
                raise ValueError(f"lyrics key {tag} 0x{k:04X} already allocated")
        for code in composer.locales:
            if composer.has_locale_str(code, k):
                raise ValueError(f"lyrics locale {code!r} Str 0x{k:04X} already allocated")

    # 1. Root View 0x250D row & full-pane 138x91 View 0x616A -> BitmapView 0x616C
    root_rows = _append_root_view_row(composer, 0x2790, view_id)
    v4583_recs = pixo_records(composer.get("View", 0x4583))
    if not v4583_recs or word(v4583_recs[0], 4) != 0x1280:
        raise ValueError("Unexpected stock View 0x4583[0] bitmap template for lyrics")
    bmp_rec = bytearray(v4583_recs[0])
    struct.pack_into("<II", bmp_rec, 12, bmp_id, 0x2500)
    for at, triple in (
        (28, (0, 0x80000002, 0)),
        (40, (0, 0x80000002, 0)),
        (52, (0, 0x80000008, 91)),
        (64, (0, 0x80000004, 138)),
    ):
        struct.pack_into("<3I", bmp_rec, at, *triple)
    composer.put("View", view_id, struct.pack("<I", 1) + bytes(bmp_rec), require_new=True)

    # 2. Insert Settings -> Lyrics (0x6169) inline On/Off row into Menu 0x278D
    rows = pixo_records(composer.get("Menu", 0x278D))
    anchor_idx = None
    for anchor_key in (0x61BF, 0x61BE, 0x6150, 0x27A3):
        matches = [i for i, r in enumerate(rows) if len(r) == 40 and word(r, 24) == anchor_key]
        if len(matches) == 1:
            anchor_idx = matches[0]
            break
        if len(matches) > 1:
            raise ValueError(f"Duplicate anchor 0x{anchor_key:04X} in Menu 0x278D for lyrics")
    if anchor_idx is None:
        raise ValueError("Missing anchor in Menu 0x278D for lyrics")
    repeat_matches = [r for r in rows if len(r) == 40 and word(r, 24) == 0x27B9]
    if len(repeat_matches) != 1:
        raise ValueError(f"Unexpected Settings Menu 0x278D Repeat count ({len(repeat_matches)})")
    template = repeat_matches[0]
    if (word(template, 4), word(template, 8), word(template, 12), word(template, 28)) != (
        0x26,
        0x1B42,
        2007 * 4 + 2,
        0x2780,
    ):
        raise ValueError("Unexpected Settings Menu 0x278D Repeat template row for lyrics")
    lyr_row = bytearray(template)
    for off, val in ((16, 0), (20, prop_id), (24, prop_id), (32, prop_id)):
        struct.pack_into("<I", lyr_row, off, val)
    insert_at = anchor_idx + 1
    new_rows = rows[:insert_at] + [bytes(lyr_row)] + rows[insert_at:]
    composer.put("Menu", 0x278D, struct.pack("<I", len(new_rows)) + b"".join(new_rows))
    composer.put("Str ", prop_id, b"Lyrics\x00", require_new=True)

    # 3. TCmd 0x2380: allocate 13 lyrics atoms & patch 1868, 1893, 1894, 1900
    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, orig_funcs = tcmd_parse(tcmd_blob)
    lyr_base = max(max_atom, 2287)
    (
        lyr_open,
        lyr_screen,
        lyr_leave,
        lyr_try_enter,
        lyr_push_instant,
        lyr_skip_to_np,
        lyr_wheel,
        lyr_exit_np,
        lyr_exit_menu,
        lyr_hold_select,
        lyr_rating_timeout,
        lyr_from_rating,
        lyr_from_speed,
    ) = range(lyr_base, lyr_base + 13)
    composer.meta["lyr_open_atom"] = lyr_open
    composer.meta["lyr_atoms"] = (
        lyr_open,
        lyr_screen,
        lyr_leave,
        lyr_try_enter,
        lyr_push_instant,
        lyr_skip_to_np,
        lyr_wheel,
        lyr_exit_np,
        lyr_exit_menu,
        lyr_hold_select,
        lyr_rating_timeout,
        lyr_from_rating,
        lyr_from_speed,
    )

    np_atoms = composer.meta.get("np_atoms")
    np_open = int(np_atoms[0]) if np_atoms else None

    old_1868 = bytes.fromhex(
        "3b08a9350076393a0000570000515600003b074b1244000a5600003b07c0120700084305060005420500"
    )
    new_1868 = (
        bytes.fromhex("3b08a9350076393a0000570000515600003b074b124400145600003b07c01244000a560000")
        + tcmd_sym(lyr_screen)
        + bytes.fromhex("1207000543054205")
    )
    old_1894_sel = b"\x3b\x06\xcb\x39\x3b\x07\x67\x3a\x00\x01\x02"
    old_1900_sel = b"\x3b\x06\xcb\x39\x3b\x07\x6d\x3a\x00\x01\x02"

    patched_atoms: set[int] = set()
    updated_funcs: list[tuple[int, int, int, int, bytes]] = []
    for atom, argc, local, stack, code in orig_funcs:
        if atom == 1708:
            if not code.endswith(b"\x43\x05") and code.endswith(b"\x43\x05\x00"):
                code = code[:-1]
            if not code.endswith(b"\x43\x05"):
                raise ValueError(f"Unexpected TCmd atom 1708 bytecode tail: {code.hex()}")
            guard_1708_lyr = (
                tcmd_method(0x7F, tcmd_sym(lyr_screen), owner=0x8A9, keep=True)
                + tcmd_op(0x07, 5)
                + b"\x42\x05"
            )
            updated_funcs.append((atom, argc, local, max(stack, 3), guard_1708_lyr + code))
            patched_atoms.add(1708)
        elif atom == 1855:
            if (
                len(code) != 138
                or code[3:6] != bytes.fromhex("070085")
                or code[47:50] != bytes.fromhex("06002f")
                or code[71:74] != bytes.fromhex("060017")
                or code[74:82] != bytes.fromhex("3b06ab393a000002")
            ):
                raise ValueError(f"Unexpected TCmd atom 1855 bytecode: {code.hex()}")
            keep_then = (
                b"\x6c\x08\xac\x43\x6d\x08\xac\x02"
                + tcmd_method(0x195, b"\x43", owner=0x8EC)
                + b"\x43\x05"
            )
            guard_1855_lyr = (
                tcmd_method(0x13F, tcmd_int(0x616D), tcmd_int(0x2780), owner=0x8C6, keep=True)
                + tcmd_int(0x27A1)
                + b"\x12"
                + tcmd_op(0x07, 3 + len(keep_then))
                + keep_then
            )
            delta = len(guard_1855_lyr)
            patched_1855 = bytearray(code)
            for joff in (3, 47, 71):
                old_rel = (patched_1855[joff + 1] << 8) | patched_1855[joff + 2]
                new_rel = old_rel + delta
                patched_1855[joff + 1] = (new_rel >> 8) & 0xFF
                patched_1855[joff + 2] = new_rel & 0xFF
            new_1855 = bytes(patched_1855[:74]) + guard_1855_lyr + bytes(patched_1855[74:])
            if len(new_1855) % 2:
                new_1855 += b"\x00"
            updated_funcs.append((atom, argc, local, max(stack, 4), new_1855))
            patched_atoms.add(1855)
        elif atom == 1868:
            if code != old_1868:
                raise ValueError(f"Unexpected TCmd atom 1868 bytecode: {code.hex()}")
            updated_funcs.append((atom, argc, local, stack, new_1868))
            patched_atoms.add(1868)
        elif atom == 1893:
            if code.count(b"\x3b\x07\x67") != 1:
                raise ValueError(f"Unexpected TCmd atom 1893 bytecode: {code.hex()}")
            updated_funcs.append((atom, argc, local, stack, code.replace(b"\x3b\x07\x67", tcmd_sym(lyr_rating_timeout), 1)))
            patched_atoms.add(1893)
        elif atom == 1894:
            if code.count(old_1894_sel) != 1:
                raise ValueError(f"Unexpected TCmd atom 1894 bytecode: {code.hex()}")
            updated_funcs.append(
                (atom, argc, local, stack, code.replace(old_1894_sel, tcmd_call(1739, tcmd_sym(lyr_from_rating)), 1))
            )
            patched_atoms.add(1894)
        elif atom == 1900:
            if code.count(old_1900_sel) != 1:
                raise ValueError(f"Unexpected TCmd atom 1900 bytecode: {code.hex()}")
            updated_funcs.append(
                (atom, argc, local, stack, code.replace(old_1900_sel, tcmd_call(1739, tcmd_sym(lyr_from_speed)), 1))
            )
            patched_atoms.add(1900)
        else:
            updated_funcs.append((atom, argc, local, stack, code))
    if patched_atoms != {1708, 1855, 1868, 1893, 1894, 1900}:
        raise ValueError(f"Missing expected TCmd 0x2380 atoms for lyrics: {sorted(patched_atoms)}")
    updated_funcs = _prepend_atom_1776_guard(updated_funcs, lyr_screen, ())
    patched_atoms.add(1776)

    finish = b"\x43\x05"
    open_push = tcmd_method(0x74, tcmd_sym(lyr_screen), owner=0x8A9)
    open_refresh = tcmd_call(lyr_screen)
    code_open = (
        tcmd_call(1751, tcmd_int(0x80), tcmd_int(prop_id))
        + tcmd_method(0x76, owner=0x8A9, keep=True)
        + tcmd_sym(lyr_screen)
        + b"\x12\x20"
        + tcmd_op(0x07, 3 + len(open_push) + 3)
        + open_push
        + tcmd_op(0x06, 3 + len(open_refresh))
        + open_refresh
        + finish
    )
    do_push_lyr = (
        b"\x6c\x08\xac\x42\x6d\x08\xac\x02"
        + tcmd_method(0x74, tcmd_sym(lyr_screen), owner=0x8A9)
        + b"\x6c\x08\xac\x43\x6d\x08\xac\x02"
    )
    push_inline = (
        tcmd_call(1751, tcmd_int(0x80), tcmd_int(prop_id))
        + tcmd_method(0x76, owner=0x8A9, keep=True)
        + tcmd_sym(lyr_screen)
        + b"\x12\x20"
        + tcmd_op(0x07, 3 + len(do_push_lyr) + 3)
        + do_push_lyr
        + tcmd_op(0x06, 3 + len(open_refresh))
        + open_refresh
    )
    code_screen = (
        tcmd_call(1842)
        + tcmd_method(0x63, tcmd_sym(lyr_rating_timeout), owner=0x8A9)
        + tcmd_method(0x63, tcmd_sym(1895), owner=0x8A9)
        + tcmd_method(0x63, tcmd_sym(1901), owner=0x8A9)
        + b"\x6c\x08\xaf" + tcmd_sym(lyr_exit_menu) + b"\x6d\x08\xaf\x02"
        + b"\x6c\x08\xb0" + tcmd_sym(lyr_exit_np) + b"\x6d\x08\xb0\x02"
        + b"\x6c\x08\xb1" + tcmd_sym(lyr_wheel) + b"\x6d\x08\xb1\x02"
        + b"\x6c\x08\xbe" + tcmd_sym(1800) + b"\x6d\x08\xbe\x02"
        + tcmd_method(0x88, tcmd_int(0x261D), owner=0x8AA)
        + tcmd_call(1718, tcmd_int(view_id))
        + tcmd_method(0x6B, tcmd_op(0x3C, 9), tcmd_sym(lyr_wheel), owner=0x8A9)
        + tcmd_method(0x68, tcmd_int(3), tcmd_int(0x10), tcmd_sym(1800), owner=0x8A9)
        + tcmd_method(0x68, tcmd_int(2), tcmd_int(0x10), tcmd_sym(1979), owner=0x8A9)
        + tcmd_method(0x68, tcmd_int(3), tcmd_int(0x5A), tcmd_sym(1783), owner=0x8A9)
        + tcmd_method(0x68, tcmd_int(3), tcmd_int(0x59), tcmd_sym(1784), owner=0x8A9)
        + tcmd_method(0x68, tcmd_int(2), tcmd_int(0x5A), tcmd_sym(1787), owner=0x8A9)
        + tcmd_method(0x68, tcmd_int(2), tcmd_int(0x59), tcmd_sym(1788), owner=0x8A9)
        + tcmd_method(0x68, tcmd_int(3), tcmd_int(0x6F), tcmd_sym(lyr_exit_np), owner=0x8A9)
        + tcmd_method(0x68, tcmd_int(3), tcmd_int(0x6E), tcmd_sym(lyr_exit_menu), owner=0x8A9)
        + tcmd_method(0x68, tcmd_int(2), tcmd_int(0x6E), tcmd_sym(1972), owner=0x8A9)
        + (tcmd_method(0x68, tcmd_int(2), tcmd_int(0x6F), tcmd_sym(lyr_hold_select), owner=0x8A9) if np_open is not None else b"")
        + tcmd_method(0x77, tcmd_sym(lyr_leave), owner=0x8A9)
        + tcmd_method(0x78, tcmd_sym(lyr_leave), owner=0x8A9)
        + finish
    )
    code_leave = (
        tcmd_method(0x69, tcmd_int(2), tcmd_int(0x6F), owner=0x8A9)
        + tcmd_method(0x6D, tcmd_int(9), owner=0x8A9)
        + tcmd_call(1775)
        + tcmd_call(1802)
        + tcmd_method(0x68, tcmd_int(2), tcmd_int(0x6E), tcmd_sym(1972), owner=0x8A9)
        + tcmd_call(1779)
        + tcmd_call(1744)
        + finish
    )
    code_push_instant = push_inline + finish
    code_skip_to_np = tcmd_call(1882, b"\x43") + finish
    te_else = tcmd_call(1882, b"\x43")
    try_enter_body = (
        tcmd_method(0x13F, tcmd_int(0x616B), tcmd_int(0x2780), owner=0x8C6, keep=True)
        + tcmd_int(0x27A1)
        + b"\x12"
        + tcmd_op(0x07, 3 + len(push_inline) + 3)
        + push_inline
        + tcmd_op(0x06, 3 + len(te_else))
        + te_else
    )
    code_try_enter = try_enter_body + finish
    pop_sync = tcmd_call(1720, tcmd_sym(1712))
    code_exit_np = (
        tcmd_method(0x76, owner=0x8A9, keep=True)
        + tcmd_sym(1867)
        + b"\x12\x20"
        + tcmd_op(0x07, 3 + len(pop_sync))
        + pop_sync
        + tcmd_call(1882, b"\x42")
        + (tcmd_method(0x68, tcmd_int(2), tcmd_int(0x6F), tcmd_sym(np_open), owner=0x8A9) if np_open is not None else b"")
        + finish
    )
    code_exit_menu = tcmd_call(1720, tcmd_sym(1712)) + tcmd_call(1712, b"\x42") + finish
    code_hold_select = (
        tcmd_call(1720, tcmd_sym(1712))
        + tcmd_call(1882, b"\x42")
        + (
            (tcmd_method(0x68, tcmd_int(2), tcmd_int(0x6F), tcmd_sym(np_open), owner=0x8A9) + tcmd_call(np_open))
            if np_open is not None
            else b""
        )
        + finish
    )
    rt_body = tcmd_method(0x63, tcmd_sym(lyr_rating_timeout), owner=0x8A9) + tcmd_method(0x116, owner=0x8B9) + tcmd_call(1882, b"\x43")
    code_rating_timeout = tcmd_method(0x7F, tcmd_sym(1867), owner=0x8A9, keep=True) + tcmd_op(0x07, 3 + len(rt_body)) + rt_body + finish
    ab_then = tcmd_call(1900)
    not_changed_branch = (
        tcmd_method(0x136, owner=0x8B9, keep=True)
        + tcmd_op(0x07, 3 + len(ab_then) + 3)
        + ab_then
        + tcmd_op(0x06, 3 + len(try_enter_body))
        + try_enter_body
    )
    changed_branch = tcmd_call(1882, b"\x43")
    fr_body = (
        tcmd_method(0x63, tcmd_sym(lyr_rating_timeout), owner=0x8A9)
        + tcmd_method(0x63, tcmd_sym(1895), owner=0x8A9)
        + tcmd_method(0x116, owner=0x8B9, keep=True)
        + tcmd_op(0x07, 3 + len(changed_branch) + 3)
        + changed_branch
        + tcmd_op(0x06, 3 + len(not_changed_branch))
        + not_changed_branch
    )
    code_from_rating = tcmd_method(0x7F, tcmd_sym(1867), owner=0x8A9, keep=True) + tcmd_op(0x07, 3 + len(fr_body)) + fr_body + finish
    code_from_speed = tcmd_method(0x63, tcmd_sym(1901), owner=0x8A9) + try_enter_body + finish

    added = [
        (lyr_open, 1, 0, 6, code_open),
        (lyr_screen, 1, 0, 6, code_screen),
        (lyr_leave, 1, 0, 6, code_leave),
        (lyr_try_enter, 1, 0, 6, code_try_enter),
        (lyr_push_instant, 1, 0, 6, code_push_instant),
        (lyr_skip_to_np, 1, 0, 6, code_skip_to_np),
        (lyr_wheel, 1, 0, 6, finish),
        (lyr_exit_np, 1, 0, 6, code_exit_np),
        (lyr_exit_menu, 1, 0, 6, code_exit_menu),
        (lyr_hold_select, 1, 0, 6, code_hold_select),
        (lyr_rating_timeout, 1, 0, 6, code_rating_timeout),
        (lyr_from_rating, 1, 0, 6, code_from_rating),
        (lyr_from_speed, 1, 0, 6, code_from_speed),
    ]
    new_explicit = explicit_ids + tuple(range(lyr_base, lyr_base + 13))
    new_tcmd = tcmd_serialize(
        tcmd_blob,
        lyr_base + 13,
        head,
        new_explicit,
        footer,
        updated_funcs + added,
    )
    validate_tcmd_profile(composer.base_osos, new_tcmd, target=composer.target)
    composer.put("TCmd", 0x2380, new_tcmd)

    info = {
        "feature": "lyrics",
        "view_250d_rows": root_rows,
        "views": [f"0x{view_id:04X}", f"0x{bmp_id:04X}"],
        "menu": "0x278D",
        "menu_rows": len(new_rows),
        "menu_index": insert_at,
        "str_ids": [f"0x{prop_id:04X}"],
        "tcmd_atoms": list(range(lyr_base, lyr_base + 13)),
    }
    composer.change_log.append(info)
    return info


def mutate_search_resources(composer: PixoResourceComposer) -> dict:
    """Compose Phase 35B Music -> Search (0x6123..0x612B & Main Menu child Str 0x6116) resources."""
    view_id, bmp_id, pin_prop, child_str_id = 0x6123, 0x6129, 0x612B, 0x6116

    for k in (*range(0x6123, 0x612C), child_str_id):
        for tag in composer.headers:
            if composer.has_key(tag, k):
                raise ValueError(f"search key {tag} 0x{k:04X} already allocated")
        for code in composer.locales:
            if composer.has_locale_str(code, k):
                raise ValueError(f"search locale {code!r} Str 0x{k:04X} already allocated")

    # 1. Root View 0x250D row & unified 138x91 View 0x6123 -> BitmapView 0x6129 (cls 0x1280)
    root_rows = _append_root_view_row(composer, 0x2790, view_id)
    v4583_recs = pixo_records(composer.get("View", 0x4583))
    if not v4583_recs or word(v4583_recs[0], 4) != 0x1280:
        raise ValueError("Unexpected stock View 0x4583[0] bitmap template for search")
    bmp_rec = bytearray(v4583_recs[0])
    struct.pack_into("<II", bmp_rec, 12, bmp_id, 0x2500)
    for at, triple in (
        (28, (0, 0x80000002, 0)),
        (40, (0, 0x80000002, 0)),
        (52, (0, 0x80000008, 91)),
        (64, (0, 0x80000004, 138)),
    ):
        struct.pack_into("<3I", bmp_rec, at, *triple)
    composer.put("View", view_id, struct.pack("<I", 1) + bytes(bmp_rec), require_new=True)

    # 2. TCmd 0x2380: 12 Search atoms (0..11) & Atom 1731 Main Menu visibility extension
    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, orig_funcs = tcmd_parse(tcmd_blob)
    srch_base = max(max_atom, 2287)
    (
        srch_open,
        srch_screen,
        srch_leave,
        srch_select,
        srch_hold_select,
        srch_next,
        srch_prev,
        srch_hold_next,
        srch_hold_prev,
        srch_menu,
        srch_wheel,
        srch_noop,
    ) = range(srch_base, srch_base + 12)
    composer.meta["srch_open_atom"] = srch_open
    composer.meta["srch_atoms"] = tuple(range(srch_base, srch_base + 12))

    finish = b"\x43\x05"
    vm_call = lambda prop, keep=False: tcmd_method(
        0x13F, tcmd_int(prop), tcmd_int(0x2780), owner=0x8C6, keep=keep
    )
    if_local0_eq = lambda val, body: (
        tcmd_op(0x56, 0) + tcmd_int(val) + b"\x12" + tcmd_op(0x07, 3 + len(body)) + body
    )
    if_vm_then = lambda prop, body: (
        vm_call(prop, keep=True) + tcmd_int(1) + b"\x12" + tcmd_op(0x07, 3 + len(body)) + body + finish
    )

    opening = (
        vm_call(0x612A)
        + tcmd_call(1751, tcmd_int(0x80), tcmd_int(0x6124))
        + tcmd_method(0x74, tcmd_sym(srch_screen), owner=0x8A9)
        + tcmd_call(1802)
        + finish
    )
    binds = (
        (3, 0x6F, srch_select),
        (2, 0x6F, srch_hold_select),
        (3, 0x5A, srch_next),
        (0, 0x57, srch_noop),
        (2, 0x5A, srch_hold_next),
        (3, 0x59, srch_prev),
        (0, 0x58, srch_noop),
        (2, 0x59, srch_hold_prev),
        (3, 0x6E, srch_menu),
        (2, 0x6E, 1972),
    )
    screen = (
        tcmd_call(1842)
        + tcmd_call(1744)
        + tcmd_method(0x88, tcmd_int(0x261D), owner=0x8AA)
        + tcmd_call(1751, tcmd_int(0x80), tcmd_int(0x6124))
        + vm_call(0x6129)
        + tcmd_call(1718, tcmd_int(view_id))
        + tcmd_call(1802)
        + tcmd_call(1739, tcmd_sym(srch_select))
        + tcmd_call(1737, tcmd_sym(srch_menu))
        + b"".join(
            tcmd_method(0x68, tcmd_int(t), tcmd_int(k), tcmd_sym(a), owner=0x8A9)
            for t, k, a in binds
        )
        + tcmd_call(1741, tcmd_sym(srch_wheel))
        + tcmd_method(0x77, tcmd_sym(srch_leave), owner=0x8A9)
        + tcmd_method(0x78, tcmd_sym(srch_leave), owner=0x8A9)
        + finish
    )
    rearm_1843 = tcmd_call(1843)
    leave_code = (
        vm_call(0x6126)
        + b"".join(
            tcmd_method(0x69, tcmd_int(t), tcmd_int(k), owner=0x8A9)
            for t, k in ((2, 0x6F), (0, 0x57), (0, 0x58))
        )
        + tcmd_method(0x6D, tcmd_int(9), owner=0x8A9)
        + tcmd_call(1775)
        + tcmd_call(1802)
        + tcmd_method(0x68, tcmd_int(2), tcmd_int(0x6E), tcmd_sym(1972), owner=0x8A9)
        + tcmd_call(1779)
        + tcmd_call(1744)
        + tcmd_method(0x10A, owner=0x8B9, keep=True)
        + tcmd_op(0x07, 3 + len(rearm_1843))
        + rearm_1843
        + finish
    )
    release_noop = tcmd_method(0x68, tcmd_int(3), tcmd_int(0x6F), tcmd_sym(1740), owner=0x8A9)
    act_artist_core = tcmd_call(1751, tcmd_int(0x3300), tcmd_int(0x331C)) + tcmd_call(1942)
    act_songs_core = tcmd_call(1751, tcmd_int(0x3300), tcmd_int(0x331D)) + tcmd_call(1926)
    act_artist_songs_core = tcmd_call(1751, tcmd_int(0x3300), tcmd_int(0x331C)) + tcmd_call(1926)
    act_np_core = (
        tcmd_call(1751, tcmd_int(0x3300), tcmd_int(0x332B))
        + tcmd_method(0x75, tcmd_sym(1867), b"\x3f", owner=0x8A9)
        + tcmd_call(1737, tcmd_sym(1712))
        + tcmd_call(1739, tcmd_sym(1881))
        + tcmd_call(1775)
        + tcmd_method(0x68, b"\x3e", tcmd_int(0x57), tcmd_sym(1877), owner=0x8A9)
        + tcmd_method(0x68, b"\x3e", tcmd_int(0x58), tcmd_sym(1877), owner=0x8A9)
        + tcmd_call(1741, tcmd_sym(1865))
        + tcmd_method(0x78, tcmd_sym(1871), owner=0x8A9)
        + tcmd_method(0x77, tcmd_sym(1872), owner=0x8A9)
    )

    act_artist = act_artist_core + finish
    act_songs = act_songs_core + finish
    act_artist_songs = act_artist_songs_core + finish
    act_np = act_np_core + finish
    select_code = (
        vm_call(0x612D, keep=True)
        + tcmd_op(0x57, 0)
        + b"\x51"
        + if_local0_eq(1, act_artist)
        + if_local0_eq(2, act_songs)
        + if_local0_eq(3, act_np)
        + if_local0_eq(5, act_artist_songs)
        + finish
    )
    act_artist_hold = act_artist_core + release_noop + finish
    act_artist_songs_hold = act_artist_songs_core + release_noop + finish
    pn_atoms = composer.meta.get("play_next_atoms")
    if pn_atoms is not None:
        pn_screen = pn_atoms[0]
        act_pn = (
            tcmd_call(1751, tcmd_int(0x80), tcmd_int(0x6190))
            + tcmd_method(0x74, tcmd_sym(pn_screen), owner=0x8A9)
            + tcmd_call(1802)
            + release_noop
            + finish
        )
    else:
        act_pn = b""
    act_songs_hold = act_songs_core + release_noop + finish
    act_np_hold = act_np_core + release_noop + finish
    hold_select_code = (
        vm_call(0x6127, keep=True)
        + tcmd_op(0x57, 0)
        + b"\x51"
        + if_local0_eq(1, act_artist_hold)
        + if_local0_eq(5, act_artist_songs_hold)
        + (if_local0_eq(4, act_pn) if act_pn else (if_local0_eq(2, act_songs_hold) + if_local0_eq(3, act_np_hold)))
        + finish
    )
    next_code = if_vm_then(0x612E, tcmd_call(1783) + finish)
    prev_code = if_vm_then(0x612F, tcmd_call(1784) + finish)
    hold_next_code = if_vm_then(0x6128, tcmd_call(1783) + finish)
    hold_prev_code = if_vm_then(0x6128, tcmd_call(1784) + finish)
    menu_code = if_vm_then(0x612C, tcmd_call(1712, b"\x42") + finish)

    extra_1731 = tcmd_call(1730, tcmd_int(0x6124))
    guard_1708_srch = (
        tcmd_method(0x7F, tcmd_sym(srch_screen), owner=0x8A9, keep=True)
        + tcmd_op(0x07, 5)
        + b"\x42\x05"
    )
    updated_funcs: list[tuple[int, int, int, int, bytes]] = []
    patched_1708 = False
    patched_1731 = False
    atom_1731_len = 0
    for atom, argc, local, stack, code in orig_funcs:
        if atom == 1708:
            if not code.endswith(finish) and code.endswith(finish + b"\x00"):
                code = code[:-1]
            if not code.endswith(finish):
                raise ValueError(f"Unexpected TCmd atom 1708 bytecode tail for search: {code.hex()}")
            code = guard_1708_srch + code
            stack = max(stack, 3)
            patched_1708 = True
        elif atom == 1731:
            anchor = None
            for cand_id in (0x6151, 0x6133, 0x25FB):
                cand = tcmd_call(1730, tcmd_int(cand_id))
                if cand in code:
                    anchor = cand
                    break
            if not code.endswith(finish) and code.endswith(finish + b"\x00"):
                code = code[:-1]
            if anchor is None or len(code) < 22 or code.count(anchor) != 1 or code[14] != 7 or code[-2:] != finish:
                raise ValueError(f"Unexpected TCmd atom 1731 layout for search ({len(code)}B)")
            disp = struct.unpack_from(">H", code, 15)[0]
            patched = bytearray(code.replace(anchor, anchor + extra_1731, 1))
            struct.pack_into(">H", patched, 15, disp + len(extra_1731))
            code = bytes(patched)
            stack = max(stack, 3)
            atom_1731_len = len(code) + (len(code) % 2)
            patched_1731 = True
        updated_funcs.append((atom, argc, local, stack, code))
    if not (patched_1708 and patched_1731):
        raise ValueError(f"Missing stock TCmd atoms for search (1708={patched_1708}, 1731={patched_1731})")
    updated_funcs = _prepend_atom_1776_guard(
        updated_funcs,
        srch_screen,
        ((3, 0x5A, srch_next), (3, 0x59, srch_prev), (2, 0x5A, srch_hold_next), (2, 0x59, srch_hold_prev)),
    )

    added = [
        (srch_open, 1, 0, 5, opening),
        (srch_screen, 1, 0, 6, screen),
        (srch_leave, 1, 0, 5, leave_code),
        (srch_select, 1, 1, 6, select_code),
        (srch_hold_select, 1, 1, 6, hold_select_code),
        (srch_next, 1, 0, 5, next_code),
        (srch_prev, 1, 0, 5, prev_code),
        (srch_hold_next, 1, 0, 5, hold_next_code),
        (srch_hold_prev, 1, 0, 5, hold_prev_code),
        (srch_menu, 1, 0, 5, menu_code),
        (srch_wheel, 1, 0, 2, finish),
        (srch_noop, 1, 0, 2, finish),
    ]
    new_explicit = explicit_ids + tuple(a for a, *_ in added)
    new_tcmd = tcmd_serialize(
        tcmd_blob,
        srch_base + 12,
        head,
        new_explicit,
        footer,
        updated_funcs + added,
    )
    validate_tcmd_profile(composer.base_osos, new_tcmd, target=composer.target)
    composer.put("TCmd", 0x2380, new_tcmd)

    # 3. Menus: Music (0x25EE), Main Menu (0x2512) & Settings -> Main Menu (0x278F)
    music_rows = pixo_records(composer.get("Menu", 0x25EE))
    ab_idx = [i for i, r in enumerate(music_rows) if len(r) == 40 and word(r, 12) == 1918 * 4 + 2]
    if len(ab_idx) != 1:
        raise ValueError(f"Expected 1 Audiobooks row in Menu 0x25EE, found {ab_idx}")
    ins_25ee = ab_idx[0] + 1
    search_music_row = _make_action_row(music_rows[ab_idx[0]], srch_open, 0x6124)
    new_25ee = music_rows[:ins_25ee] + [search_music_row] + music_rows[ins_25ee:]
    composer.put("Menu", 0x25EE, struct.pack("<I", len(new_25ee)) + b"".join(new_25ee))

    menu_counts: dict[str, int] = {"0x25EE": len(new_25ee)}
    menu_indices: dict[str, int] = {"0x25EE": ins_25ee}
    for menu_key, field in ((0x2512, 20), (0x278F, 24)):
        orig_rows = pixo_records(composer.get("Menu", menu_key))
        matches = [
            i for i, r in enumerate(orig_rows) if len(r) == 40 and (word(r, field) & 0xFFFF) == 0x2606
        ]
        if len(matches) != 1:
            raise ValueError(
                f"Expected 1 Audiobooks anchor (0x2606) in Menu 0x{menu_key:04X}, found {matches}"
            )
        at = matches[0]
        row = bytearray(orig_rows[at])
        if menu_key == 0x2512:
            for off, val in ((4, 0x22), (12, srch_open * 4 + 2), (20, 0x6124), (32, 0x6124)):
                struct.pack_into("<I", row, off, val)
        else:
            for off, val in ((4, 0x22), (20, child_str_id), (24, pin_prop), (32, child_str_id)):
                struct.pack_into("<I", row, off, val)
        ins_at = at + 1
        new_rows = orig_rows[:ins_at] + [bytes(row)] + orig_rows[ins_at:]
        composer.put("Menu", menu_key, struct.pack("<I", len(new_rows)) + b"".join(new_rows))
        menu_counts[f"0x{menu_key:04X}"] = len(new_rows)
        menu_indices[f"0x{menu_key:04X}"] = ins_at

    # 4. MAIN Str resources 0x6124..0x6128 + Settings -> Main Menu child Str 0x6116
    str_entries = (
        (child_str_id, "\u00a0Search".encode("utf-8") + b"\x00"),
        (0x6124, b"Search\x00"),
        (0x6125, b"Matches\x00"),
        (0x6126, b"No Matches\x00"),
        (0x6127, b"Clear\x00"),
        (0x6128, b"Done\x00"),
    )
    for key, blob in str_entries:
        composer.put("Str ", key, blob, require_new=True)

    info = {
        "feature": "search",
        "view_250d_rows": root_rows,
        "views": [f"0x{view_id:04X}"],
        "bmp_view_id": f"0x{bmp_id:04X}",
        "menus": menu_counts,
        "menu_indices": menu_indices,
        "tcmd_atoms": list(range(srch_base, srch_base + 12)),
        "tcmd_1731_len": atom_1731_len,
        "str_ids": [f"0x{key:04X}" for key, _ in str_entries],
    }
    composer.change_log.append(info)
    return info


def mutate_volume_limit_resources(composer: PixoResourceComposer) -> dict:
    """Compose Option-A Volume Limit View/Menu/Str/TCmd resources + EU Volume Cap row (0x6201)."""
    view_id, slider_id, err_id, eu_cap_id = 0x6120, 0x6121, 0x6122, 0x6201
    open_atom, screen_atom, wheel_atom, up_atom, down_atom, save_atom = range(2287, 2293)
    for tag in composer.headers:
        if composer.has_key(tag, eu_cap_id):
            raise ValueError(f"volume_limit key {tag} 0x{eu_cap_id:04X} already allocated")
    for code in composer.locales:
        if composer.has_locale_str(code, eu_cap_id):
            raise ValueError(f"volume_limit locale {code!r} Str 0x{eu_cap_id:04X} already allocated")

    # 1. Root View 0x250D: append row cloned from 0x27B4 with prop = 0x6120
    root_blob = composer.get("View", 0x250D)
    root_rows = pixo_records(root_blob)
    matches = [row for row in root_rows if word(row, 12) == 0x27B4]
    if len(root_rows) != 74 or len(matches) != 1:
        raise ValueError(f"Unexpected 1.4.1 View 0x250D layout (rows={len(root_rows)}, matches={len(matches)})")
    new_root_row = bytearray(matches[0])
    struct.pack_into("<I", new_root_row, 12, view_id)
    composer.put(
        "View",
        0x250D,
        struct.pack("<I", len(root_rows) + 1) + b"".join(root_rows) + bytes(new_root_row),
    )

    # 2. View 0x6120 (Option A: native speaker-icon layout for 138x91 content area)
    v2637_recs = pixo_records(composer.get("View", 0x2637))
    if len(v2637_recs) != 3:
        raise ValueError(f"Unexpected View 0x2637 child count: {len(v2637_recs)}")
    small = bytearray(v2637_recs[0])
    large = bytearray(v2637_recs[2])
    if word(small, 12) != 0x25B4 or word(large, 12) != 0x25B5:
        raise ValueError("Unexpected speaker icon IDs in View 0x2637")
    for icon in (small, large):
        struct.pack_into("<3I", icon, 0x1C, 1, 2, 0xFFFFFFFA)  # center - 6 -> [39, 52]

    v27b4_recs = pixo_records(composer.get("View", 0x27B4))
    slider_matches = [rec for rec in v27b4_recs if word(rec, 4) == 0x3080]
    if len(slider_matches) != 1 or len(slider_matches[0]) != 96 or word(slider_matches[0], 12) != 0x333F:
        raise ValueError("Unexpected slider control layout in View 0x27B4")
    slider = bytearray(slider_matches[0])
    struct.pack_into("<II", slider, 12, slider_id, 0xFFFFFFFF)
    struct.pack_into("<3I", slider, 0x1C, 0, 0x100, 2)           # prev icon top + 2 -> 41
    struct.pack_into("<3I", slider, 0x28, 0, 0x400, 4)           # prev icon right + 4 -> 20
    struct.pack_into("<3I", slider, 0x34, 0, 0x80000008, 9)      # height 9 -> 50
    struct.pack_into("<3I", slider, 0x40, 0, 0x80000002, 0xFFFFFFE8)  # right - 24 -> 114
    struct.pack_into("<4I", slider, 80, 256, 0, 256, 0)          # initial=256, min=0, max=256, dyn=0
    composer.put("View", view_id, struct.pack("<I", 3) + bytes(small) + bytes(slider) + bytes(large), require_new=True)

    # 3. Settings Menu 0x278D: clone Contrast row [8] (Volume Limit) + Repeat row [3] (EU Volume Cap 0x6201)
    menu = composer.get("Menu", 0x278D)
    if len(menu) != 604 or word(menu, 0) != 15:
        raise ValueError(f"Unexpected 1.4.1 Menu 0x278D layout (len={len(menu)}, count={word(menu, 0)})")
    contrast_row = bytearray(menu[4 + 8 * 40 : 4 + 9 * 40])
    if (word(contrast_row, 12) - 2) // 4 != 2042 or word(contrast_row, 24) != 0x27B3:
        raise ValueError("Unexpected Contrast entry at Menu 0x278D[8]")
    for off, val in ((4, 0x22), (12, open_atom * 4 + 2), (20, view_id), (32, view_id)):
        struct.pack_into("<I", contrast_row, off, val)
    repeat_row = bytearray(menu[4 + 3 * 40 : 4 + 4 * 40])
    if (word(repeat_row, 4), word(repeat_row, 8), word(repeat_row, 12), word(repeat_row, 24), word(repeat_row, 28)) != (
        0x26,
        0x1B42,
        2007 * 4 + 2,
        0x27B9,
        0x2780,
    ):
        raise ValueError("Unexpected Repeat entry at Menu 0x278D[3]")
    for off, val in ((16, 0), (20, eu_cap_id), (24, eu_cap_id), (32, eu_cap_id)):
        struct.pack_into("<I", repeat_row, off, val)
    composer.put(
        "Menu",
        0x278D,
        struct.pack("<I", 17) + menu[4:164] + bytes(contrast_row) + bytes(repeat_row) + menu[164:],
    )

    # 4. Str resources
    composer.put("Str ", view_id, b"Volume Limit\x00", require_new=True)
    composer.put("Str ", err_id, b"Couldn't Set Limit\x00", require_new=True)
    composer.put("Str ", eu_cap_id, b"EU Volume Cap\x00", require_new=True)

    # 5. TCmd 0x2380: extend (reading any prior hold_menu edit already in composer)
    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, count, explicit, explicit_ids, footer, orig_funcs = tcmd_parse(tcmd_blob)
    if (max_atom, count, explicit, explicit_ids) != (2287, 520, 2, (152, 351)):
        raise ValueError(
            f"Unexpected 1.4.1 TCmd 0x2380 header: max={max_atom}, count={count}, exp={explicit}, ids={explicit_ids}"
        )

    finish = b"\x43\x05"
    title = lambda key: tcmd_call(1751, tcmd_int(0x80), tcmd_int(key))
    control = lambda op_val, keep=False: tcmd_method(0xA5, tcmd_int(op_val), owner=0x8AA, keep=keep)

    opening = title(view_id) + tcmd_method(0x74, tcmd_sym(screen_atom), owner=0x8A9) + finish
    screen = (
        tcmd_method(0x88, tcmd_int(0x261D), owner=0x8AA)
        + tcmd_call(1718, tcmd_int(view_id))
        + control(-1)
        + tcmd_call(1741, tcmd_sym(wheel_atom))
        + tcmd_call(1739, tcmd_sym(save_atom))
        + tcmd_method(0x78, tcmd_sym(1989), owner=0x8A9)
        + tcmd_method(0x77, tcmd_sym(1989), owner=0x8A9)
        + finish
    )
    wheel = next(code for atom, _, _, _, code in orig_funcs if atom == 2046)
    if wheel.count(tcmd_sym(2044)) != 1 or wheel.count(tcmd_sym(2047)) != 1:
        raise ValueError("Unexpected 1.4.1 Contrast wheel dispatch (atom 2046)")
    wheel = wheel.replace(tcmd_sym(2044), tcmd_sym(up_atom)).replace(tcmd_sym(2047), tcmd_sym(down_atom))

    def step(base_op: int) -> bytes:
        encoded = tcmd_int(base_op) + tcmd_op(0x54, 0) + tcmd_int(2) + b"\x1d\x1c"
        return title(view_id) + tcmd_method(0xA5, encoded, owner=0x8AA) + finish

    success = tcmd_call(1712, tcmd_op(0x54, 0)) + finish
    save = control(-4, keep=True) + tcmd_op(0x07, 3 + len(success)) + success + title(err_id) + finish

    added = [
        (open_atom, 1, 0, 6, opening),
        (screen_atom, 1, 0, 6, screen),
        (wheel_atom, 1, 1, 6, wheel),
        (up_atom, 2, 0, 8, step(-16)),
        (down_atom, 2, 0, 8, step(-17)),
        (save_atom, 1, 0, 6, save),
    ]
    new_explicit_ids = explicit_ids + tuple(range(open_atom, save_atom + 1))
    composer.put(
        "TCmd",
        0x2380,
        tcmd_serialize(tcmd_blob, save_atom + 1, head, new_explicit_ids, footer, orig_funcs + added),
    )

    info = {
        "feature": "volume_limit",
        "view": f"0x{view_id:04X}",
        "menu": "0x278D",
        "tcmd_atoms": [open_atom, save_atom],
    }
    composer.change_log.append(info)
    return info


def _append_root_view_row(composer: PixoResourceComposer, template_id: int, new_view_id: int) -> int:
    """Append a row cloned from template_id inside View 0x250D with prop=new_view_id."""
    root_rows = pixo_records(composer.get("View", 0x250D))
    matches = [row for row in root_rows if word(row, 12) == template_id]
    if len(matches) != 1:
        raise ValueError(
            f"Expected 1 View 0x250D row matching 0x{template_id:04X}, found {len(matches)}"
        )
    row = bytearray(matches[0])
    struct.pack_into("<I", row, 12, new_view_id)
    new_count = len(root_rows) + 1
    composer.put("View", 0x250D, struct.pack("<I", new_count) + b"".join(root_rows) + bytes(row))
    return new_count


def _prepend_atom_1776_guard(
    funcs_list: list[tuple[int, int, int, int, bytes]],
    screen_atom: int,
    binds: tuple[tuple[int, int, int], ...],
) -> list[tuple[int, int, int, int, bytes]]:
    """Prepend an isTopScreen(screen_atom) Prev/Next binding guard to stock TCmd Atom 1776 (wake restore)."""
    finish = b"\x43\x05"
    cond = tcmd_method(0x7F, tcmd_sym(screen_atom), owner=0x8A9, keep=True)
    body = b"".join(
        tcmd_method(0x68, tcmd_int(t), tcmd_int(k), tcmd_sym(a), owner=0x8A9)
        for t, k, a in binds
    ) + finish
    guard = cond + tcmd_op(0x07, 3 + len(body)) + body
    out: list[tuple[int, int, int, int, bytes]] = []
    found = False
    for atom, argc, local, stack, code in funcs_list:
        if atom == 1776:
            raw = code[:-1] if (not code.endswith(finish) and code.endswith(finish + b"\x00")) else code
            merged = guard + raw
            if len(merged) % 2:
                merged += b"\x00"
            out.append((atom, argc, local, max(stack, 6), merged))
            found = True
        else:
            out.append((atom, argc, local, stack, code))
    if not found:
        raise ValueError("Missing stock TCmd Atom 1776")
    return out


def _add_menu_screen_views(
    composer: PixoResourceComposer, view_id: int, list_id: int, menu_id: int
) -> None:
    """Clone stock 1.4.1 View 0x2790 + View 0xFFFFFF26 into a new menu screen pair."""
    container = bytearray(composer.get("View", 0x2790))
    if len(container) != 184:
        raise ValueError(f"Unexpected stock View 0x2790 length {len(container)}")
    for at, expected in ((96, 0xFFFFFF24), (116, 0x0000FF24), (124, 0xFFFFFF24)):
        if word(container, at) != expected:
            raise ValueError(
                f"Unexpected stock View 0x2790 word @+{at}: 0x{word(container, at):08X}"
            )
        struct.pack_into("<I", container, at, list_id)
    composer.put("View", view_id, bytes(container), require_new=True)

    list_view = bytearray(composer.get("View", 0xFFFFFF26))
    if (
        len(list_view) != 96
        or word(list_view, 0) != 1
        or word(list_view, 16) != 0x278D
        or word(list_view, 20) != 0x2B00
    ):
        raise ValueError("Unexpected stock View 0xFFFFFF26 layout")
    struct.pack_into("<II", list_view, 16, menu_id, 0xFFFFFFFF)
    composer.put("View", list_id, bytes(list_view), require_new=True)


def _make_action_row(template_row: bytes, atom: int, label_id: int) -> bytes:
    """Clone a 40-byte Pixo Menu row into a plain visible action item."""
    row = bytearray(template_row)
    if len(row) != 40:
        raise ValueError(f"Unexpected Menu row length {len(row)}")
    struct.pack_into("<I", row, 4, 0x20)
    struct.pack_into("<I", row, 12, atom * 4 + 2)
    struct.pack_into("<I", row, 20, label_id)
    struct.pack_into("<I", row, 32, label_id)
    return bytes(row)


def _np_screen_bytecode(target_atom: int, *, call_atom: bool, arm_ctx_timeout: bool = False) -> bytes:
    """Build NP_SCREEN bytecode presenting either View 0x6100 directly or OTG_SHOW."""
    present = (
        tcmd_call(target_atom)
        if call_atom
        else tcmd_call(1718, tcmd_int(target_atom))
    )
    arm_ctx = tcmd_method(0xE8, tcmd_int(-10), owner=0x8B9) if arm_ctx_timeout else b""
    return (
        tcmd_call(1744)
        + tcmd_call(1802)
        + tcmd_method(0x88, tcmd_int(0x261D), owner=0x8AA)
        + present
        + arm_ctx
        + b"\x43\x05"
    )


def mutate_np_actions_resources(composer: PixoResourceComposer) -> dict:
    """Compose Hold-Center Now Playing action sheet View/Menu/Str/TCmd resources."""
    root_rows = _append_root_view_row(composer, 0x2790, 0x6100)
    _add_menu_screen_views(composer, 0x6100, 0x6101, 0x6102)

    v278d = composer.get("View", 0x278D)
    v278d_recs = pixo_records(v278d)
    if (
        len(v278d) != 84
        or len(v278d_recs) != 1
        or word(v278d_recs[0], 4) != 0x1780
        or word(v278d_recs[0], 12) != 0xFF1E
    ):
        raise ValueError("Unexpected stock View 0x278D layout")
    composer.put("View", 0x6102, v278d, require_new=True)

    # TCmd 0x2380: dynamically allocate 5 explicit atoms starting at max(max_atom, 2287)
    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, orig_funcs = tcmd_parse(tcmd_blob)
    base = max(max_atom, 2287)
    np_open, np_screen, np_album, np_artist, np_parents = range(base, base + 5)
    composer.meta["np_screen_atom"] = np_screen
    composer.meta["np_atoms"] = (np_open, np_screen, np_album, np_artist, np_parents)

    updated_funcs: list[tuple[int, int, int, int, bytes]] = []
    patched: set[int] = set()
    for atom, argc, local, stack, code in orig_funcs:
        if atom == 1867:
            if (argc, local, stack, len(code)) != (1, 0, 3, 90):
                raise ValueError(
                    f"Unexpected stock TCmd atom 1867 header/size: {(argc, local, stack, len(code))}"
                )
            prepend = tcmd_method(0x68, tcmd_int(2), tcmd_int(0x6F), tcmd_sym(np_open), owner=0x8A9)
            code = prepend + code
            stack = max(stack, 5)
            patched.add(atom)
        elif atom == 1871:
            if (argc, local, stack, len(code)) != (0, 0, 5, 160):
                raise ValueError(
                    f"Unexpected stock TCmd atom 1871 header/size: {(argc, local, stack, len(code))}"
                )
            prepend = tcmd_method(0x69, tcmd_int(2), tcmd_int(0x6F), owner=0x8A9)
            code = prepend + code
            stack = max(stack, 5)
            patched.add(atom)
        updated_funcs.append((atom, argc, local, stack, code))
    if patched != {1867, 1871}:
        raise ValueError(f"Missing expected stock Now Playing TCmd atoms: {sorted(patched)}")

    finish = b"\x43\x05"
    title = lambda key: tcmd_call(1751, tcmd_int(0x80), tcmd_int(key))
    opening = (
        tcmd_call(1882, b"\x42")
        + title(0x6100)
        + tcmd_method(0x74, tcmd_sym(np_screen), owner=0x8A9)
        + tcmd_call(1802)
        + tcmd_method(0x68, tcmd_int(3), tcmd_int(0x6F), tcmd_sym(1740), owner=0x8A9)
        + finish
    )
    screen = _np_screen_bytecode(0x6100, call_atom=False, arm_ctx_timeout=True)
    parents = (
        tcmd_call(1707)
        + tcmd_call(1864)
        + title(0x6100)
        + tcmd_method(0x74, tcmd_sym(np_screen), owner=0x8A9)
        + finish
    )

    def browse(selector: int, heading: int, destination: int) -> bytes:
        apply_op = tcmd_method(selector, tcmd_int(-3), owner=0x8B9, keep=True)
        show = title(heading) + tcmd_call(destination)
        body = tcmd_call(1720, tcmd_sym(np_parents)) + apply_op + tcmd_op(0x07, 3 + len(show)) + show
        return (
            tcmd_method(selector, tcmd_int(-2), owner=0x8B9, keep=True)
            + tcmd_op(0x07, 3 + len(body))
            + body
            + finish
        )

    added = [
        (np_open, 1, 0, 6, opening),
        (np_screen, 1, 0, 6, screen),
        (np_album, 1, 0, 6, browse(0xE8, 0x6105, 1926)),
        (np_artist, 1, 0, 6, browse(0xE6, 0x6106, 1942)),
        (np_parents, 0, 0, 6, parents),
    ]
    new_explicit = explicit_ids + tuple(range(base, base + 5))
    composer.put(
        "TCmd",
        0x2380,
        tcmd_serialize(tcmd_blob, np_parents + 1, head, new_explicit, footer, updated_funcs + added),
    )

    # Menu 0x6102: Browse Album, Browse Artist, stock Settings Shuffle & Repeat
    music_rows = pixo_records(composer.get("Menu", 0x25EE))
    if not music_rows:
        raise ValueError("Empty stock Menu 0x25EE")
    settings_rows = pixo_records(composer.get("Menu", 0x278D))

    def clone_settings_toggle(prop_id: int) -> bytes:
        matches = [r for r in settings_rows if len(r) == 40 and word(r, 24) == prop_id]
        if len(matches) != 1:
            raise ValueError(
                f"Expected 1 Menu 0x278D row with prop 0x{prop_id:04X}, found {len(matches)}"
            )
        row = bytearray(matches[0])
        if word(row, 4) != 0x26 or word(row, 12) != 2007 * 4 + 2 or word(row, 28) != 0x2780:
            raise ValueError(f"Unexpected Menu 0x278D toggle row for prop 0x{prop_id:04X}")
        struct.pack_into("<I", row, 4, 0x22)
        struct.pack_into("<H", row, 22, 0)
        return bytes(row)

    menu_rows = [
        _make_action_row(music_rows[0], np_album, 0x6103),
        _make_action_row(music_rows[0], np_artist, 0x6104),
        clone_settings_toggle(0x27B5),
        clone_settings_toggle(0x27B9),
    ]
    composer.put(
        "Menu", 0x6102, struct.pack("<I", len(menu_rows)) + b"".join(menu_rows), require_new=True
    )

    for key, text in (
        (0x6100, b"Now Playing\x00"),
        (0x6103, b"Browse Album\x00"),
        (0x6104, b"Browse Artist\x00"),
        (0x6105, b"Album Songs\x00"),
        (0x6106, b"Artist Albums\x00"),
    ):
        composer.put("Str ", key, text, require_new=True)

    info = {
        "feature": "np_actions",
        "root_view_rows": root_rows,
        "views": ["0x6100", "0x6101", "0x6102"],
        "menu": "0x6102",
        "tcmd_prepends": [1867, 1871],
        "tcmd_atoms": [np_open, np_parents],
    }
    composer.change_log.append(info)
    return info


def mutate_sleep_shortcut_resources(composer: PixoResourceComposer) -> dict:
    """Clone stock Clock Sleep Timer row (Menu 0x4581[1]) onto Menu 0x6102."""
    actions_rows = pixo_records(composer.get("Menu", 0x6102))
    if len(actions_rows) != 4:
        raise ValueError(f"Expected 4 rows in Menu 0x6102 before sleep_shortcut, got {len(actions_rows)}")
    clock_rows = pixo_records(composer.get("Menu", 0x4581))
    if len(clock_rows) != 3:
        raise ValueError(f"Unexpected Clock Menu 0x4581 row count {len(clock_rows)}")
    row = bytearray(clock_rows[1])
    if struct.unpack("<10I", row) != (
        0x24,
        0x26,
        0x1B42,
        2012 * 4 + 2,
        0x0000FF72,
        0x0308FF73,
        0x27D9,
        0x2780,
        0xFF73,
        0x0,
    ):
        raise ValueError("Unexpected stock 1.4.1 Clock Sleep Timer row in Menu 0x4581[1]")
    struct.pack_into("<I", row, 4, 0x22)
    struct.pack_into("<H", row, 22, 0)
    composer.put(
        "Menu",
        0x6102,
        struct.pack("<I", len(actions_rows) + 1) + b"".join(actions_rows) + bytes(row),
    )
    info = {
        "feature": "sleep_shortcut",
        "menu": "0x6102",
        "row_index": len(actions_rows),
    }
    composer.change_log.append(info)
    return info


def mutate_otg_actions_resources(composer: PixoResourceComposer) -> dict:
    """Compose contextual Add/Remove On-The-Go View/Menu/Str/TCmd resources."""
    root_rows = _append_root_view_row(composer, 0x2790, 0x6107)
    _add_menu_screen_views(composer, 0x6107, 0x6108, 0x6109)

    # Selected row marquee View 0x610A so "Remove from On-The-Go" (140 px) scrolls cleanly
    vff1e_recs = pixo_records(composer.get("View", 0xFFFFFF1E))
    if len(vff1e_recs) != 3:
        raise ValueError(f"Unexpected stock View 0xFFFFFF1E child count {len(vff1e_recs)}")
    label = bytearray(vff1e_recs[2])
    if (
        len(label) != 0x58
        or word(label, 0) != 0x54
        or word(label, 4) != 0x1580
        or word(label, 8) != 0x53747220
        or word(label, 12) != 0x301
    ):
        raise ValueError("Unexpected View 0xFFFFFF1E child[2] layout")
    struct.pack_into("<II", label, 0, 0x64, 0x3180)
    label.extend(struct.pack("<4I", 140, 1250, 8, 25))
    v610a = struct.pack("<I", 3) + vff1e_recs[0] + vff1e_recs[1] + bytes(label)
    if len(v610a) != 272:
        raise ValueError(f"Unexpected View 0x610A size {len(v610a)}")
    composer.put("View", 0x610A, v610a, require_new=True)

    # Wire 2-child scrolling list view onto both View 0x6109 and View 0x6102
    v278d_recs = pixo_records(composer.get("View", 0x278D))
    if len(v278d_recs) != 1 or len(v278d_recs[0]) != 80 or word(v278d_recs[0], 12) != 0xFF1E:
        raise ValueError("Unexpected stock View 0x278D child layout")
    selected_child = bytearray(v278d_recs[0])
    struct.pack_into("<I", selected_child, 12, 0x610A)
    list_2child = struct.pack("<I", 2) + v278d_recs[0] + bytes(selected_child)
    composer.put("View", 0x6109, list_2child, require_new=True)
    composer.put("View", 0x6102, list_2child)

    # TCmd 0x2380: dynamically allocate OTG_EXEC..OTG_SHOW and rewrite NP_SCREEN
    if "np_screen_atom" not in composer.meta:
        raise ValueError("otg_actions requires np_actions resource state (np_screen_atom)")
    np_screen = int(composer.meta["np_screen_atom"])

    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, orig_funcs = tcmd_parse(tcmd_blob)
    otg_base = max(max_atom, 2287)
    otg_exec, otg_add, otg_remove, otg_show = range(otg_base, otg_base + 4)
    composer.meta["otg_atoms"] = (otg_exec, otg_add, otg_remove, otg_show)

    rewritten_screen = _np_screen_bytecode(otg_show, call_atom=True, arm_ctx_timeout=True)
    updated_funcs: list[tuple[int, int, int, int, bytes]] = []
    rewrote_screen = False
    for atom, argc, local, stack, code in orig_funcs:
        if atom == np_screen:
            code = rewritten_screen
            rewrote_screen = True
        updated_funcs.append((atom, argc, local, stack, code))
    if not rewrote_screen:
        raise ValueError(f"Missing NP_SCREEN atom {np_screen} in TCmd 0x2380")

    finish = b"\x43\x05"
    control = lambda arg, keep=False: tcmd_method(0xE8, arg, owner=0x8B9, keep=keep)
    success = tcmd_call(1712, b"\x42") + finish
    exec_code = (
        control(tcmd_op(0x54, 0), keep=True)
        + tcmd_op(0x07, 3 + len(success))
        + success
        + tcmd_call(1751, tcmd_int(0x80), tcmd_int(0x6132))
        + finish
    )
    add_code = tcmd_call(otg_exec, tcmd_int(-6)) + finish
    remove_code = tcmd_call(otg_exec, tcmd_int(-7)) + finish
    show_code = tcmd_call(1718, control(tcmd_int(-5), keep=True), keep=True) + b"\x05"

    added = [
        (otg_exec, 1, 0, 6, exec_code),
        (otg_add, 1, 0, 6, add_code),
        (otg_remove, 1, 0, 6, remove_code),
        (otg_show, 0, 0, 6, show_code),
    ]
    new_explicit = explicit_ids + tuple(range(otg_base, otg_base + 4))
    composer.put(
        "TCmd",
        0x2380,
        tcmd_serialize(tcmd_blob, otg_show + 1, head, new_explicit, footer, updated_funcs + added),
    )

    # Menu 0x6102 (+ Add to On-The-Go) and Menu 0x6109 (+ Remove from On-The-Go)
    base_rows = pixo_records(composer.get("Menu", 0x6102))
    if len(base_rows) not in (4, 5):
        raise ValueError(f"Unexpected Menu 0x6102 row count {len(base_rows)} before otg_actions")
    add_row = _make_action_row(base_rows[0], otg_add, 0x6130)
    rem_row = _make_action_row(base_rows[0], otg_remove, 0x6131)
    composer.put("Menu", 0x6102, struct.pack("<I", len(base_rows) + 1) + b"".join(base_rows) + add_row)
    composer.put(
        "Menu",
        0x6109,
        struct.pack("<I", len(base_rows) + 1) + b"".join(base_rows) + rem_row,
        require_new=True,
    )

    for key, text in (
        (0x6130, b"Add to On-The-Go\x00"),
        (0x6131, b"Remove from On-The-Go\x00"),
        (0x6132, b"On-The-Go Unavailable\x00"),
    ):
        composer.put("Str ", key, text, require_new=True)

    info = {
        "feature": "otg_actions",
        "root_view_rows": root_rows,
        "views": ["0x6107", "0x6108", "0x6109", "0x610A"],
        "menus": ["0x6102", "0x6109"],
        "tcmd_atoms": [otg_exec, otg_show],
    }
    composer.change_log.append(info)
    return info


def mutate_alarm_light_resources(composer: PixoResourceComposer) -> dict:
    """Insert Str 0x6150 ('Alarm Backlight') toggle row into Settings Menu 0x278D after Backlight Timer."""
    if any(composer.has_key(tag, 0x6150) for tag in ("View", "Menu", "Str ")):
        raise ValueError("Alarm Backlight key 0x6150 already allocated")
    rows = pixo_records(composer.get("Menu", 0x278D))
    backlight_idxs = [i for i, r in enumerate(rows) if len(r) == 40 and word(r, 24) == 0x27A3]
    repeat_matches = [r for r in rows if len(r) == 40 and word(r, 24) == 0x27B9]
    if len(backlight_idxs) != 1 or len(repeat_matches) != 1:
        raise ValueError(
            f"Unexpected Settings Menu 0x278D layout (backlight={backlight_idxs}, repeat={len(repeat_matches)})"
        )
    insert_at = backlight_idxs[0] + 1
    row = bytearray(repeat_matches[0])
    if (word(row, 4), word(row, 8), word(row, 12), word(row, 28)) != (
        0x26,
        0x1B42,
        2007 * 4 + 2,
        0x2780,
    ):
        raise ValueError("Unexpected Settings Menu 0x278D Repeat template row")
    for off, val in ((16, 0), (20, 0x6150), (24, 0x6150), (32, 0x6150)):
        struct.pack_into("<I", row, off, val)
    new_rows = rows[:insert_at] + [bytes(row)] + rows[insert_at:]
    composer.put("Menu", 0x278D, struct.pack("<I", len(new_rows)) + b"".join(new_rows))
    composer.put("Str ", 0x6150, b"Alarm Backlight\x00", require_new=True)
    info = {
        "feature": "alarm_light",
        "menu": "0x278D",
        "row_index": insert_at,
        "menu_rows": len(new_rows),
        "str_id": "0x6150",
    }
    composer.change_log.append(info)
    return info


def mutate_pomodoro_resources(composer: PixoResourceComposer) -> dict:
    """Compose Pomodoro timer View/Menu/Str/TCmd resources and Clock scroll viewport for 138x91 LCD."""
    view_id, menu_id, phase_id, countdown_id, action_id, reset_id = range(0x6140, 0x6146)
    clock_viewport_id = 0x6146
    for tag, keys in (
        ("View", (view_id, menu_id, clock_viewport_id)),
        ("Menu", (menu_id,)),
        ("Str ", (view_id, phase_id, countdown_id, action_id, reset_id)),
    ):
        for k in keys:
            if composer.has_key(tag, k):
                raise ValueError(f"Pomodoro resource {tag} 0x{k:04X} already exists")

    # Validate stock 1.4.1 Clock digits (24x3 colon, 24x16 digits, stride=4, 2bpp)
    for key in range(0x25B9, 0x25C4):
        glyph = composer.get("BMap", key)
        exp_w = 3 if key == 0x25B9 else 16
        exp_hdr = struct.pack("<4I2H2I", 0, 0, 24, exp_w, 4, 2, 0, 96)
        if len(glyph) != 124 or glyph[:28] != exp_hdr:
            raise ValueError(f"Unexpected stock 1.4.1 BMap 0x{key:04X} header/len ({len(glyph)}B)")

    # TCmd 0x2380: dynamically allocate POMO_OPEN..POMO_RESET starting at max(max_atom, 2287)
    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, orig_funcs = tcmd_parse(tcmd_blob)
    pomo_base = max(max_atom, 2287)
    pomo_open, pomo_screen, pomo_leave, pomo_toggle, pomo_reset = range(pomo_base, pomo_base + 5)
    composer.meta["pomo_open_atom"] = pomo_open
    composer.meta["pomo_atoms"] = (pomo_open, pomo_screen, pomo_leave, pomo_toggle, pomo_reset)

    finish = b"\x43\x05"
    opening = (
        tcmd_call(1751, tcmd_int(0x80), tcmd_int(view_id))
        + tcmd_method(0x74, tcmd_sym(pomo_screen), owner=0x8A9)
        + finish
    )
    screen = (
        tcmd_call(1744)
        + tcmd_call(1802)
        + tcmd_method(0x88, tcmd_int(0x261D), owner=0x8AA)
        + tcmd_call(1718, tcmd_int(view_id))
        + tcmd_method(0x77, tcmd_sym(pomo_leave), owner=0x8A9)
        + tcmd_method(0x78, tcmd_sym(pomo_leave), owner=0x8A9)
        + finish
    )
    added = [
        (pomo_open, 1, 0, 6, opening),
        (pomo_screen, 1, 0, 6, screen),
        (pomo_leave, 1, 0, 2, finish),
        (pomo_toggle, 1, 0, 2, finish),
        (pomo_reset, 1, 0, 2, finish),
    ]
    new_explicit = explicit_ids + tuple(range(pomo_base, pomo_base + 5))
    composer.put(
        "TCmd",
        0x2380,
        tcmd_serialize(tcmd_blob, pomo_reset + 1, head, new_explicit, footer, orig_funcs + added),
    )

    # 1. Root View 0x250D: append row cloned from View 0x2790 with id=0x6140
    root_rows = _append_root_view_row(composer, 0x2790, view_id)

    # 2. View 0x6140: 138x91 content-area Pomodoro screen (View 0x3308[0] read-only template!)
    v3308_recs = pixo_records(composer.get("View", 0x3308))
    if not v3308_recs or word(v3308_recs[0], 4) != 0x1580:
        raise ValueError("Unexpected stock View 0x3308[0] text template")
    phase_rec = bytearray(v3308_recs[0])
    struct.pack_into("<II", phase_rec, 12, phase_id, 0x2500)
    for at, triple in (
        (0x1C, (0, 0x80000002, 4)),
        (0x28, (0, 0x80000002, 4)),
        (0x34, (0, 0x80000008, 18)),
        (0x40, (0, 0x80000002, 0xFFFFFFFC)),
    ):
        struct.pack_into("<3I", phase_rec, at, *triple)
    struct.pack_into("<I", phase_rec, 0x4C, 0x2577 << 16)

    v4583_recs = pixo_records(composer.get("View", 0x4583))
    if not v4583_recs or word(v4583_recs[0], 4) != 0x1280:
        raise ValueError("Unexpected stock View 0x4583[0] bitmap template")
    countdown_rec = bytearray(v4583_recs[0])
    struct.pack_into("<II", countdown_rec, 12, countdown_id, 0x2500)
    for at, triple in (
        (0x1C, (0, 0x80000002, 26)),
        (0x28, (0, 0x80000022, 0)),
        (0x34, (0, 0x80000008, 24)),
        (0x40, (0, 0x80000004, 73)),
    ):
        struct.pack_into("<3I", countdown_rec, at, *triple)

    clock_view_recs = pixo_records(composer.get("View", 0x4582))
    if len(clock_view_recs) != 3 or word(clock_view_recs[0], 4) != 0x1800 or word(clock_view_recs[0], 12) != 0x4581:
        raise ValueError("Unexpected stock Clock View 0x4582 layout")
    menu_rec = bytearray(clock_view_recs[0])
    struct.pack_into("<II", menu_rec, 12, menu_id, 0x2500)
    struct.pack_into("<3I", menu_rec, 0x1C, 0, 0x80000002, 55)

    composer.put(
        "View",
        view_id,
        struct.pack("<I", 3) + bytes(phase_rec) + bytes(countdown_rec) + bytes(menu_rec),
        require_new=True,
    )

    # 3. View 0x6141 (decoupled clone of stock View 0x278D) & Menu 0x6141 (2 rows from Menu 0x25EE[0])
    v278d = composer.get("View", 0x278D)
    v278d_recs = pixo_records(v278d)
    if len(v278d) != 84 or len(v278d_recs) != 1 or word(v278d_recs[0], 12) != 0xFF1E:
        raise ValueError("Unexpected stock View 0x278D layout for Pomodoro Menu")
    composer.put("View", menu_id, v278d, require_new=True)

    music_rows = pixo_records(composer.get("Menu", 0x25EE))
    if not music_rows:
        raise ValueError("Empty stock Menu 0x25EE")
    menu_rows = [
        _make_action_row(music_rows[0], pomo_toggle, action_id),
        _make_action_row(music_rows[0], pomo_reset, reset_id),
    ]
    composer.put("Menu", menu_id, struct.pack("<I", 2) + b"".join(menu_rows), require_new=True)

    # 4. Clock Menu 0x4581[3] = Pomodoro (cloned from stock Contrast row prop=0x27B3, cmd=2042)
    clock_rows = pixo_records(composer.get("Menu", 0x4581))
    if len(clock_rows) != 3:
        raise ValueError(f"Expected 3 stock Clock rows in Menu 0x4581 before pomodoro, got {len(clock_rows)}")
    settings_rows = pixo_records(composer.get("Menu", 0x278D))
    contrast_matches = [
        r
        for r in settings_rows
        if len(r) == 40 and word(r, 12) == 2042 * 4 + 2 and word(r, 24) == 0x27B3
    ]
    if len(contrast_matches) != 1:
        raise ValueError(f"Expected 1 Contrast template row in Menu 0x278D, found {len(contrast_matches)}")
    clock_entry = bytearray(contrast_matches[0])
    for off, val in ((4, 0x22), (12, pomo_open * 4 + 2), (20, view_id), (32, view_id)):
        struct.pack_into("<I", clock_entry, off, val)
    composer.put("Menu", 0x4581, struct.pack("<I", 4) + b"".join(clock_rows) + bytes(clock_entry))

    # 5. Clock ScrollViewport in View 0x4582[0] + View 0x6146
    v2790_recs = pixo_records(composer.get("View", 0x2790))
    if len(v2790_recs) != 2 or word(v2790_recs[1], 4) != 0x1180:
        raise ValueError("Unexpected stock View 0x2790[1] ScrollViewport template")
    viewport = bytearray(v2790_recs[1])
    viewport[0x1C:0x4C] = clock_view_recs[0][0x1C:0x4C]
    struct.pack_into("<I", viewport, 12, clock_viewport_id)
    struct.pack_into("<I", viewport, 20, clock_viewport_id)
    composer.put(
        "View",
        0x4582,
        struct.pack("<I", len(clock_view_recs)) + bytes(viewport) + b"".join(clock_view_recs[1:]),
    )

    vff26 = bytearray(composer.get("View", 0xFFFFFF26))
    if len(vff26) != 96 or word(vff26, 0) != 1 or word(vff26, 16) != 0x278D:
        raise ValueError("Unexpected stock View 0xFFFFFF26 template")
    struct.pack_into("<II", vff26, 16, 0x4581, 0xFFFFFFFF)
    composer.put("View", clock_viewport_id, bytes(vff26), require_new=True)

    # 6. Str resources
    for key, text in (
        (view_id, b"Pomodoro\x00"),
        (phase_id, b"Focus\x00"),
        (countdown_id, b"25:00\x00"),
        (action_id, b"Start\x00"),
        (reset_id, b"Reset\x00"),
    ):
        composer.put("Str ", key, text, require_new=True)

    info = {
        "feature": "pomodoro",
        "root_view_rows": root_rows,
        "views": ["0x6140", "0x6141", "0x6146", "0x4582"],
        "menus": ["0x6141", "0x4581"],
        "tcmd_atoms": [pomo_open, pomo_reset],
    }
    composer.change_log.append(info)
    return info


def mutate_clock_shortcuts_resources(composer: PixoResourceComposer) -> dict:
    """Insert Alarm Clock, Sleep Timer, Date & Time, and Pomodoro shortcuts into Menu 0x2512 & 0x278F and TCmd atom 1731."""
    if "pomo_open_atom" not in composer.meta:
        raise ValueError("clock_shortcuts requires pomodoro resource state (pomo_open_atom)")
    pomo_open = int(composer.meta["pomo_open_atom"])
    home_key = 0x25F4
    home_items = (
        (0x2607, 0x6147, 0xFF74, 2200, "Alarm Clock"),
        (0x2608, 0x6148, 0xFF73, 2012, "Sleep Timer"),
        (0x2609, 0x6149, 0xFF6B, 1994, "Date & Time"),
        (home_key, 0x614A, home_key, pomo_open, "Pomodoro"),
    )

    for tag in ("View", "Menu", "Str "):
        for key in (0x6147, 0x6148, 0x6149, 0x614A, home_key):
            if composer.has_key(tag, key):
                raise ValueError(f"Clock shortcut key {tag} 0x{key:04X} already allocated")

    clock_rows = pixo_records(composer.get("Menu", 0x4581))
    sleep_matches = [r for r in clock_rows if word(r, 12) == 2012 * 4 + 2]
    if len(sleep_matches) != 1:
        raise ValueError(f"Expected 1 Sleep Timer row in Menu 0x4581, found {len(sleep_matches)}")
    sleep_template = sleep_matches[0]

    menu_counts: dict[str, int] = {}
    for menu_key, field in ((0x2512, 20), (0x278F, 24)):
        orig_rows = pixo_records(composer.get("Menu", menu_key))
        clock_idxs = [i for i, r in enumerate(orig_rows) if (word(r, field) & 0xFFFF) == 0x25F8]
        if len(clock_idxs) != 1:
            raise ValueError(f"Expected 1 Clock row (0x25F8) in Menu 0x{menu_key:04X}, found {clock_idxs}")
        at = clock_idxs[0]
        shortcuts: list[bytes] = []
        for key, caption, home_caption, cmd, _ in home_items:
            row = bytearray(sleep_template if (menu_key == 0x2512 and cmd == 2012) else orig_rows[at])
            if menu_key == 0x2512:
                for off, val in ((4, 0x22), (12, cmd * 4 + 2), (20, home_caption), (32, key)):
                    struct.pack_into("<I", row, off, val)
            else:
                for off, val in ((20, caption), (24, key), (32, caption)):
                    struct.pack_into("<I", row, off, val)
            shortcuts.append(bytes(row))
        new_rows = orig_rows[: at + 1] + shortcuts + orig_rows[at + 1 :]
        composer.put("Menu", menu_key, struct.pack("<I", len(new_rows)) + b"".join(new_rows))
        menu_counts[f"0x{menu_key:04X}"] = len(new_rows)

    composer.put("Str ", home_key, b"Pomodoro\x00", require_new=True)
    for _, caption, _, _, label in home_items:
        composer.put("Str ", caption, ("\u00a0" + label).encode("utf-8") + b"\x00", require_new=True)

    # TCmd 0x2380 atom 1731: extend Clock visibility update (+86 B -> 308 B, disp 0x00CE -> 0x0124, stack=6)
    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, funcs = tcmd_parse(tcmd_blob)
    anchor = tcmd_call(1730, tcmd_int(0x25F8))
    extra = b"".join(
        tcmd_call(
            1729,
            tcmd_int(home_caption - 0x10000),
            tcmd_method(0x151, tcmd_int(key), owner=0x8C6, keep=True),
        )
        for key, _, home_caption, _, _ in home_items[:-1]
    ) + tcmd_call(1730, tcmd_int(home_key))
    if len(extra) != 86:
        raise ValueError(f"Unexpected atom 1731 extra length {len(extra)} (expected 86)")

    updated_funcs: list[tuple[int, int, int, int, bytes]] = []
    patched_1731 = False
    for atom, argc, local, stack, code in funcs:
        if atom == 1731:
            if (
                (argc, local, stack, len(code)) != (0, 0, 3, 222)
                or code.count(anchor) != 1
                or code[14:17] != b"\x07\x00\xce"
                or code[220:] != b"\x43\x05"
            ):
                raise ValueError(
                    f"Unexpected stock 1.4.1 TCmd atom 1731: hdr={(argc, local, stack, len(code))}, "
                    f"hdr14={code[14:17].hex()}, tail={code[220:].hex()}"
                )
            patched_code = bytearray(code.replace(anchor, anchor + extra, 1))
            struct.pack_into(">H", patched_code, 15, 206 + len(extra))
            if len(patched_code) != 308:
                raise ValueError(f"Unexpected patched atom 1731 length {len(patched_code)}")
            code = bytes(patched_code)
            stack = 6
            patched_1731 = True
        updated_funcs.append((atom, argc, local, stack, code))
    if not patched_1731:
        raise ValueError("Missing stock TCmd atom 1731")

    composer.put(
        "TCmd",
        0x2380,
        tcmd_serialize(tcmd_blob, max_atom, head, explicit_ids, footer, updated_funcs),
    )

    info = {
        "feature": "clock_shortcuts",
        "menus": menu_counts,
        "tcmd_1731_len": 308,
    }
    composer.change_log.append(info)
    return info


def mutate_stopwatch_resources(composer: PixoResourceComposer) -> dict:
    """Compose Phase 32A Extras -> Stopwatch View/Menu/Str/TCmd resources (0x6133..0x613F & Str 0x6117)."""
    view_id = 0x6133
    pin_prop = 0x613E
    child_str_id = 0x6117
    if composer.has_key("View", view_id):
        raise ValueError(f"Stopwatch resource View 0x{view_id:04X} already exists")
    for key in (*range(0x6133, 0x613E), child_str_id):
        for tag in ("View", "Menu", "Str "):
            if key != view_id and composer.has_key(tag, key):
                raise ValueError(f"Stopwatch resource {tag} 0x{key:04X} already exists")
        for code in composer.locales:
            if composer.has_locale_str(code, key):
                raise ValueError(f"Stopwatch locale {code!r} Str 0x{key:04X} already allocated")

    # Validate stock 1.4.1 Clock digits (24x3 colon, 24x16 digits, stride=4, 2bpp)
    for key in range(0x25B9, 0x25C4):
        glyph = composer.get("BMap", key)
        exp_w = 3 if key == 0x25B9 else 16
        exp_hdr = struct.pack("<4I2H2I", 0, 0, 24, exp_w, 4, 2, 0, 96)
        if len(glyph) != 124 or glyph[:28] != exp_hdr:
            raise ValueError(f"Unexpected stock 1.4.1 BMap 0x{key:04X} header/len ({len(glyph)}B)")

    # 1. TCmd 0x2380: dynamically allocate 8 stopwatch atoms + extend Atom 1731 for Main Menu visibility
    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, funcs = tcmd_parse(tcmd_blob)
    sw_base = max(max_atom, 2287)
    (
        sw_open,
        sw_screen,
        sw_leave,
        sw_select,
        sw_play,
        sw_reset,
        sw_hold_reset,
        sw_wheel,
    ) = range(sw_base, sw_base + 8)
    composer.meta["sw_open_atom"] = sw_open
    composer.meta["sw_atoms"] = (
        sw_open,
        sw_screen,
        sw_leave,
        sw_select,
        sw_play,
        sw_reset,
        sw_hold_reset,
        sw_wheel,
    )

    finish = b"\x43\x05"
    opening = (
        tcmd_call(1751, tcmd_int(0x80), tcmd_int(view_id))
        + tcmd_method(0x74, tcmd_sym(sw_screen), owner=0x8A9)
        + finish
    )
    binds = (
        (3, 0x6F, sw_select),
        (2, 0x6F, sw_hold_reset),
        (3, 0x10, sw_play),
        (3, 0x5A, sw_reset),
        (0, 0x57, sw_reset),
        (3, 0x59, sw_reset),
        (0, 0x58, sw_reset),
    )
    screen = (
        tcmd_call(1744)
        + tcmd_call(1802)
        + tcmd_call(1739, tcmd_sym(sw_select))
        + b"\x6c\x08\xbe" + tcmd_sym(sw_play) + b"\x6d\x08\xbe\x02"
        + tcmd_method(0x88, tcmd_int(0x261D), owner=0x8AA)
        + tcmd_call(1718, tcmd_int(view_id))
        + b"".join(
            tcmd_method(0x68, tcmd_int(t), tcmd_int(k), tcmd_sym(a), owner=0x8A9)
            for t, k, a in binds
        )
        + tcmd_call(1741, tcmd_sym(sw_wheel))
        + tcmd_method(0x77, tcmd_sym(sw_leave), owner=0x8A9)
        + tcmd_method(0x78, tcmd_sym(sw_leave), owner=0x8A9)
        + finish
    )
    leave = (
        b"".join(
            tcmd_method(0x69, tcmd_int(t), tcmd_int(k), owner=0x8A9)
            for t, k in ((2, 0x6F), (0, 0x57), (0, 0x58))
        )
        + tcmd_method(0x6D, tcmd_int(9), owner=0x8A9)
        + tcmd_call(1775)
        + tcmd_call(1802)
        + tcmd_call(1779)
        + tcmd_call(1744)
        + finish
    )

    anchor = tcmd_call(1730, tcmd_int(0x25FB))
    extra = tcmd_call(1730, tcmd_int(view_id))
    updated_funcs: list[tuple[int, int, int, int, bytes]] = []
    patched_1731 = False
    atom_1731_len = 0
    for atom, argc, local, stack, code in funcs:
        if atom == 1731:
            if len(code) < 22 or code.count(anchor) != 1 or code[14] != 7 or code[-2:] != finish:
                raise ValueError(f"Unexpected TCmd atom 1731 layout for stopwatch ({len(code)}B)")
            disp = struct.unpack_from(">H", code, 15)[0]
            patched = bytearray(code.replace(anchor, anchor + extra, 1))
            struct.pack_into(">H", patched, 15, disp + len(extra))
            code = bytes(patched)
            stack = max(stack, 3)
            atom_1731_len = len(code)
            patched_1731 = True
        updated_funcs.append((atom, argc, local, stack, code))
    if not patched_1731:
        raise ValueError("Missing stock TCmd atom 1731 for stopwatch")
    updated_funcs = _prepend_atom_1776_guard(
        updated_funcs,
        sw_screen,
        ((3, 0x5A, sw_reset), (3, 0x59, sw_reset), (2, 0x5A, sw_reset), (2, 0x59, sw_reset)),
    )

    added = [
        (sw_open, 1, 0, 6, opening),
        (sw_screen, 1, 0, 6, screen),
        (sw_leave, 1, 0, 6, leave),
    ] + [
        (atom, 1, 0, 2, finish)
        for atom in (sw_select, sw_play, sw_reset, sw_hold_reset, sw_wheel)
    ]
    new_explicit = explicit_ids + tuple(range(sw_base, sw_base + 8))
    composer.put(
        "TCmd",
        0x2380,
        tcmd_serialize(
            tcmd_blob,
            sw_wheel + 1,
            head,
            new_explicit,
            footer,
            updated_funcs + added,
        ),
    )

    root_rows = _append_root_view_row(composer, 0x2790, view_id)
    v4583_recs = pixo_records(composer.get("View", 0x4583))
    if not v4583_recs or word(v4583_recs[0], 4) != 0x1280:
        raise ValueError("Unexpected stock View 0x4583[0] bitmap template for stopwatch")
    bmp_rec = bytearray(v4583_recs[0])
    struct.pack_into("<II", bmp_rec, 12, 0x613F, 0x2500)
    for at, triple in (
        (28, (0, 0x80000002, 0)),
        (40, (0, 0x80000002, 0)),
        (52, (0, 0x80000008, 91)),
        (64, (0, 0x80000004, 138)),
    ):
        struct.pack_into("<3I", bmp_rec, at, *triple)
    composer.put("View", view_id, struct.pack("<I", 1) + bytes(bmp_rec), require_new=True)

    extras_rows = pixo_records(composer.get("Menu", 0x25EB))
    if len(extras_rows) != 7:
        raise ValueError(f"Expected 7 stock Extras rows in Menu 0x25EB, got {len(extras_rows)}")
    sw_extras_row = bytearray(extras_rows[0])
    for off, val in ((4, 0x22), (12, sw_open * 4 + 2), (20, view_id), (32, view_id)):
        struct.pack_into("<I", sw_extras_row, off, val)
    composer.put("Menu", 0x25EB, struct.pack("<I", 8) + b"".join(extras_rows) + bytes(sw_extras_row))

    menu_counts: dict[str, int] = {"0x25EB": 8}
    for menu_key, field in ((0x2512, 20), (0x278F, 24)):
        orig_rows = pixo_records(composer.get("Menu", menu_key))
        matches = [i for i, r in enumerate(orig_rows) if (word(r, field) & 0xFFFF) == 0x25FB]
        if len(matches) != 1:
            raise ValueError(f"Expected 1 Games row (0x25FB) in Menu 0x{menu_key:04X}, found {matches}")
        at = matches[0]
        row = bytearray(orig_rows[at])
        if menu_key == 0x2512:
            for off, val in ((4, 0x22), (12, sw_open * 4 + 2), (20, view_id), (32, view_id)):
                struct.pack_into("<I", row, off, val)
        else:
            for off, val in ((20, child_str_id), (24, pin_prop), (32, child_str_id)):
                struct.pack_into("<I", row, off, val)
        new_rows = orig_rows[: at + 1] + [bytes(row)] + orig_rows[at + 1 :]
        composer.put("Menu", menu_key, struct.pack("<I", len(new_rows)) + b"".join(new_rows))
        menu_counts[f"0x{menu_key:04X}"] = len(new_rows)

    for key, text in (
        (child_str_id, "\u00a0Stopwatch".encode("utf-8") + b"\x00"),
        (0x6133, b"Stopwatch\x00"),
        (0x6134, b"Start\x00"),
        (0x6135, b"Lap\x00"),
        (0x6136, b"Pause\x00"),
        (0x6137, b"Reset\x00"),
        (0x6138, b"Shortest\x00"),
        (0x6139, b"Longest\x00"),
        (0x613A, b"Average\x00"),
        (0x613B, b"Lap\x00"),
        (0x613C, b"Clear\x00"),
        (0x613D, b"Total\x00"),
    ):
        composer.put("Str ", key, text, require_new=True)

    info = {
        "feature": "stopwatch",
        "root_view_rows": root_rows,
        "views": ["0x6133"],
        "menus": menu_counts,
        "tcmd_atoms": [sw_open, sw_wheel],
        "tcmd_1731_len": atom_1731_len,
    }
    composer.change_log.append(info)
    return info


def mutate_media_actions_resources(composer: PixoResourceComposer) -> dict:
    """Compose Podcast & Audiobook Hold-Center View/Menu/Str/TCmd resources (0x6160..0x6168)."""
    for tag, keys in (
        ("View", range(0x6160, 0x6166)),
        ("Menu", (0x6162, 0x6165)),
        ("Str ", (0x6166, 0x6167, 0x6168)),
    ):
        for k in keys:
            if composer.has_key(tag, k):
                raise ValueError(f"media_actions resource {tag} 0x{k:04X} already allocated")
    if "np_atoms" not in composer.meta or "np_screen_atom" not in composer.meta:
        raise ValueError("media_actions requires np_actions resource state (np_atoms, np_screen_atom)")
    np_parents = int(composer.meta["np_atoms"][4])
    np_screen = int(composer.meta["np_screen_atom"])
    with_otg = "otg_atoms" in composer.meta

    # 1. Root View 0x250D + decoupled View 0x6160..0x6165
    _append_root_view_row(composer, 0x2790, 0x6160)
    root_rows = _append_root_view_row(composer, 0x2790, 0x6163)
    _add_menu_screen_views(composer, 0x6160, 0x6161, 0x6162)
    _add_menu_screen_views(composer, 0x6163, 0x6164, 0x6165)

    v278d = composer.get("View", 0x278D)
    v278d_recs = pixo_records(v278d)
    if (
        len(v278d) != 84
        or len(v278d_recs) != 1
        or word(v278d_recs[0], 4) != 0x1780
        or word(v278d_recs[0], 12) != 0xFF1E
    ):
        raise ValueError("Unexpected stock View 0x278D layout for media_actions")
    composer.put("View", 0x6162, v278d, require_new=True)
    composer.put("View", 0x6165, v278d, require_new=True)

    # 2. TCmd 0x2380: dynamically allocate NP_BROWSE_PODCAST & NP_BROWSE_AUDIOBOOKS (+ MEDIA_SHOW if no otg_actions)
    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, orig_funcs = tcmd_parse(tcmd_blob)
    base = max(max_atom, 2287)
    np_browse_podcast = base
    np_browse_audiobooks = base + 1

    finish = b"\x43\x05"
    cond_1 = tcmd_op(0x56, 0) + tcmd_int(1) + b"\x12"
    then_1 = (
        tcmd_call(1751, tcmd_int(0x80), tcmd_int(0x260C))
        + tcmd_method(0x6A, tcmd_int(3), tcmd_int(0x10), owner=0x8A9)
        + tcmd_method(0x74, tcmd_sym(1951), owner=0x8A9)
        + tcmd_method(0x78, tcmd_sym(1802), owner=0x8A9)
    )
    else_branch = cond_1 + tcmd_op(0x07, 3 + len(then_1)) + then_1

    cond_2 = tcmd_op(0x56, 0) + tcmd_int(2) + b"\x12"
    then_2 = (
        tcmd_call(1751, tcmd_int(0x3300), tcmd_int(0x331F))
        + tcmd_call(1953)
        + tcmd_op(0x06, 3 + len(else_branch))
    )
    if_2_else_1 = cond_2 + tcmd_op(0x07, 3 + len(then_2)) + then_2 + else_branch

    pod_body = (
        tcmd_call(1720, tcmd_sym(np_parents))
        + tcmd_method(0xE8, tcmd_int(-9), owner=0x8B9, keep=True)
        + tcmd_op(0x57, 0)
        + b"\x51"
        + if_2_else_1
    )
    pod_code = (
        tcmd_method(0xE8, tcmd_int(-8), owner=0x8B9, keep=True)
        + tcmd_op(0x07, 3 + len(pod_body))
        + pod_body
        + finish
    )
    ab_code = (
        tcmd_call(1720, tcmd_sym(np_parents))
        + tcmd_method(0xE0, owner=0x8B9)
        + tcmd_call(1918)
        + finish
    )

    updated_funcs = list(orig_funcs)
    added = [
        (np_browse_podcast, 1, 1, 6, pod_code),
        (np_browse_audiobooks, 1, 0, 6, ab_code),
    ]
    if not with_otg:
        media_show = base + 2
        rewritten_screen = _np_screen_bytecode(media_show, call_atom=True, arm_ctx_timeout=True)
        new_updated: list[tuple[int, int, int, int, bytes]] = []
        rewrote_screen = False
        for atom, argc, local, stack, code in updated_funcs:
            if atom == np_screen:
                code = rewritten_screen
                rewrote_screen = True
            new_updated.append((atom, argc, local, stack, code))
        if not rewrote_screen:
            raise ValueError(f"Missing NP_SCREEN atom {np_screen} in TCmd 0x2380")
        updated_funcs = new_updated
        show_code = (
            tcmd_call(1718, tcmd_method(0xE8, tcmd_int(-5), owner=0x8B9, keep=True), keep=True)
            + b"\x05"
        )
        added.append((media_show, 0, 0, 6, show_code))
        media_atoms: tuple[int, ...] = (np_browse_podcast, np_browse_audiobooks, media_show)
    else:
        media_atoms = (np_browse_podcast, np_browse_audiobooks)

    composer.meta["media_atoms"] = media_atoms
    new_max_atom = media_atoms[-1] + 1
    new_explicit = explicit_ids + media_atoms
    composer.put(
        "TCmd",
        0x2380,
        tcmd_serialize(tcmd_blob, new_max_atom, head, new_explicit, footer, updated_funcs + added),
    )

    # 3. Menu 0x6162 (Podcast) & Menu 0x6165 (Audiobook) via dynamic word(row, 24) lookup
    music_rows = pixo_records(composer.get("Menu", 0x25EE))
    if not music_rows:
        raise ValueError("Empty stock Menu 0x25EE")
    settings_rows = pixo_records(composer.get("Menu", 0x278D))
    clock_rows = pixo_records(composer.get("Menu", 0x4581))

    def find_row_by_prop(rows: list[bytes], prop_id: int, label: str) -> bytes:
        matches = [r for r in rows if len(r) == 40 and word(r, 24) == prop_id]
        if len(matches) != 1:
            raise ValueError(f"Expected 1 {label} row with prop 0x{prop_id:04X}, found {len(matches)}")
        return matches[0]

    rep_src = bytearray(find_row_by_prop(settings_rows, 0x27B9, "Menu 0x278D Repeat"))
    if (word(rep_src, 4), word(rep_src, 12), word(rep_src, 28)) != (0x26, 2007 * 4 + 2, 0x2780):
        raise ValueError("Unexpected Menu 0x278D Repeat template row")
    for off, val in ((4, 0x22), (16, 0), (20, 0x6168), (24, 0x6168), (32, 0x6168)):
        struct.pack_into("<I", rep_src, off, val)
    rep_one_row = bytes(rep_src)

    ab_speed_src = bytearray(find_row_by_prop(settings_rows, 0x27AB, "Menu 0x278D Audiobooks"))
    if (word(ab_speed_src, 4), word(ab_speed_src, 12), word(ab_speed_src, 16), word(ab_speed_src, 28)) != (
        0x26,
        2011 * 4 + 2,
        0xFFA3,
        0x2780,
    ):
        raise ValueError("Unexpected Menu 0x278D Audiobooks speed row")
    struct.pack_into("<I", ab_speed_src, 4, 0x22)
    struct.pack_into("<H", ab_speed_src, 22, 0)
    ab_speed_row = bytes(ab_speed_src)

    sleep_src = bytearray(find_row_by_prop(clock_rows, 0x27D9, "Menu 0x4581 Sleep Timer"))
    if (word(sleep_src, 4), word(sleep_src, 12), word(sleep_src, 16), word(sleep_src, 28)) != (
        0x26,
        2012 * 4 + 2,
        0xFF72,
        0x2780,
    ):
        raise ValueError("Unexpected Menu 0x4581 Sleep Timer row")
    struct.pack_into("<I", sleep_src, 4, 0x22)
    struct.pack_into("<H", sleep_src, 22, 0)
    sleep_row = bytes(sleep_src)

    m6162_rows = [
        _make_action_row(music_rows[0], np_browse_podcast, 0x6166),
        rep_one_row,
        sleep_row,
    ]
    m6165_rows = [
        _make_action_row(music_rows[0], np_browse_audiobooks, 0x6167),
        ab_speed_row,
        rep_one_row,
        sleep_row,
    ]
    composer.put("Menu", 0x6162, struct.pack("<I", len(m6162_rows)) + b"".join(m6162_rows), require_new=True)
    composer.put("Menu", 0x6165, struct.pack("<I", len(m6165_rows)) + b"".join(m6165_rows), require_new=True)

    for key, text in (
        (0x6166, b"Browse Podcast\x00"),
        (0x6167, b"Browse Audiobooks\x00"),
        (0x6168, b"Repeat One\x00"),
    ):
        composer.put("Str ", key, text, require_new=True)

    info = {
        "feature": "media_actions",
        "root_view_rows": root_rows,
        "views": ["0x6160", "0x6161", "0x6162", "0x6163", "0x6164", "0x6165"],
        "menus": ["0x6162", "0x6165"],
        "tcmd_atoms": list(media_atoms),
    }
    composer.change_log.append(info)
    return info


def mutate_skip_guard_resources(composer: PixoResourceComposer) -> dict:
    """Compose Podcast Skip submenu (0x617E/0x617F) and optional Hold-Center skip rows."""
    for k in range(0x6178, 0x6180):
        if any(composer.has_key(tag, k) for tag in ("View", "Menu", "Str ")):
            raise ValueError(f"skip_guard key 0x{k:04X} already allocated")

    # 1. Root View 0x250D + View 0x617F (screen container from View 0x261A) + View 0x617E
    root_rows = _append_root_view_row(composer, 0x2790, 0x617F)
    v261a = bytearray(composer.get("View", 0x261A))
    if (
        len(v261a) != 96
        or word(v261a, 0) != 1
        or word(v261a, 8) != 0x1800
        or struct.unpack_from("<3I", v261a, 32) != (0, 0x80000002, 1)
    ):
        raise ValueError("Unexpected stock View 0x261A layout for skip_guard")
    struct.pack_into("<II", v261a, 16, 0x617E, 0xFFFFFFFF)
    composer.put("View", 0x617F, bytes(v261a), require_new=True)

    v278d = composer.get("View", 0x278D)
    v278d_recs = pixo_records(v278d)
    if (
        len(v278d) != 84
        or len(v278d_recs) != 1
        or word(v278d_recs[0], 4) != 0x1780
        or word(v278d_recs[0], 12) != 0xFF1E
    ):
        raise ValueError("Unexpected stock View 0x278D layout for skip_guard")
    composer.put("View", 0x617E, v278d, require_new=True)

    # 2. TCmd 0x2380: dynamically allocate skip_open / skip_screen after max_atom (>= 2287)
    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, orig_funcs = tcmd_parse(tcmd_blob)
    skip_base = max(max_atom, 2287)
    skip_open, skip_screen = skip_base, skip_base + 1
    composer.meta["skip_atoms"] = (skip_open, skip_screen)

    opening = (
        tcmd_call(1751, tcmd_int(0x80), tcmd_int(0x617E))
        + tcmd_method(0x74, tcmd_sym(skip_screen), owner=0x8A9)
        + tcmd_call(1802)
        + b"\x43\x05"
    )
    screen = (
        tcmd_call(1744)
        + tcmd_method(0x88, tcmd_int(0x261D), owner=0x8AA)
        + tcmd_call(1718, tcmd_int(0x617F))
        + b"\x43\x05"
    )
    added = [
        (skip_open, 1, 0, 4, opening),
        (skip_screen, 1, 0, 4, screen),
    ]
    composer.put(
        "TCmd",
        0x2380,
        tcmd_serialize(
            tcmd_blob,
            skip_screen + 1,
            head,
            explicit_ids + (skip_open, skip_screen),
            footer,
            list(orig_funcs) + added,
        ),
    )

    # 3. Menu 0x617E (2 inline-cycling rows) + Settings Menu 0x278D chevron row after Audiobooks
    rows = pixo_records(composer.get("Menu", 0x278D))
    ab_idxs = [i for i, r in enumerate(rows) if len(r) == 40 and word(r, 24) == 0x27AB]
    repeat_matches = [r for r in rows if len(r) == 40 and word(r, 24) == 0x27B9]
    mainmenu_matches = [
        r for r in rows
        if len(r) == 40 and word(r, 24) == 0x278F and word(r, 28) == 0x2780 and word(r, 32) == 0xFFAE
    ]
    if len(ab_idxs) != 1 or len(repeat_matches) != 1 or len(mainmenu_matches) != 1:
        raise ValueError(
            f"Unexpected Settings Menu 0x278D layout (audiobooks={ab_idxs}, repeat={len(repeat_matches)}, main={len(mainmenu_matches)})"
        )
    template = repeat_matches[0]
    if (word(template, 4), word(template, 8), word(template, 12), word(template, 28)) != (
        0x26,
        0x1B42,
        2007 * 4 + 2,
        0x2780,
    ):
        raise ValueError("Unexpected Settings Menu 0x278D Repeat template row")

    sub_rows = []
    for key in (0x6178, 0x6179):
        row = bytearray(template)
        for off, val in ((16, 0), (20, key), (24, key), (32, key)):
            struct.pack_into("<I", row, off, val)
        sub_rows.append(bytes(row))
    composer.put("Menu", 0x617E, struct.pack("<I", len(sub_rows)) + b"".join(sub_rows), require_new=True)

    chev_row = bytearray(mainmenu_matches[0])
    for off, val in ((4, 0x22), (12, skip_open * 4 + 2), (16, 0), (20, 0x617E), (32, 0x617E)):
        struct.pack_into("<I", chev_row, off, val)
    insert_at = ab_idxs[0] + 1
    new_rows = rows[:insert_at] + [bytes(chev_row)] + rows[insert_at:]
    composer.put("Menu", 0x278D, struct.pack("<I", len(new_rows)) + b"".join(new_rows))

    # 4. Conditional Hold-Center integration (Menu 0x6162 Podcast & Menu 0x6165 Audiobook)
    hc_menus: dict[str, int] = {}
    if "media_actions" in composer.meta.get("enabled_features", ()):
        for mid in (0x6162, 0x6165):
            mrows = pixo_records(composer.get("Menu", mid))
            rep_idxs = [i for i, r in enumerate(mrows) if len(r) == 40 and word(r, 24) == 0x6168]
            if len(rep_idxs) != 1:
                raise ValueError(f"Expected 1 Repeat One row (0x6168) in Menu 0x{mid:04X}, found {rep_idxs}")
            rep_tpl = mrows[rep_idxs[0]]
            if (word(rep_tpl, 4), word(rep_tpl, 8), word(rep_tpl, 12), word(rep_tpl, 28)) != (
                0x22,
                0x1B42,
                2007 * 4 + 2,
                0x2780,
            ):
                raise ValueError(f"Unexpected Repeat One template row in Menu 0x{mid:04X}")
            ins = []
            for key in (0x6178, 0x6179):
                r = bytearray(rep_tpl)
                for off, val in ((16, 0), (20, key), (24, key), (32, key)):
                    struct.pack_into("<I", r, off, val)
                ins.append(bytes(r))
            ri = rep_idxs[0] + 1
            mrows2 = mrows[:ri] + ins + mrows[ri:]
            composer.put("Menu", mid, struct.pack("<I", len(mrows2)) + b"".join(mrows2))
            hc_menus[f"0x{mid:04X}"] = len(mrows2)

    # 5. MAIN Str resources 0x6178..0x617E
    for key, text in (
        (0x6178, b"Skip Back\x00"),
        (0x6179, b"Skip Forward\x00"),
        (0x617A, b"10s\x00"),
        (0x617B, b"15s\x00"),
        (0x617C, b"30s\x00"),
        (0x617D, b"60s\x00"),
        (0x617E, b"Podcast Skip\x00"),
    ):
        composer.put("Str ", key, text, require_new=True)

    info = {
        "feature": "skip_guard",
        "root_view_rows": root_rows,
        "views": ["0x617E", "0x617F"],
        "menus": ["0x278D", "0x617E"] + list(hc_menus),
        "menu_278d_row_index": insert_at,
        "menu_278d_rows": len(new_rows),
        "hold_center_menus": hc_menus,
        "tcmd_atoms": [skip_open, skip_screen],
        "str_ids": ["0x6178", "0x6179", "0x617A", "0x617B", "0x617C", "0x617D", "0x617E"],
    }
    composer.change_log.append(info)
    return info


def mutate_about_battery_resources(composer: PixoResourceComposer) -> dict:
    """Compose Str 0x6180 ('Battery') and splice live Battery row [7, 8] into View 0x2633."""
    for k in range(0x6180, 0x6188):
        if any(composer.has_key(tag, k) for tag in ("View", "Menu", "Str ")):
            raise ValueError(f"about_battery key 0x{k:04X} already allocated")

    composer.put("Str ", 0x6180, b"Battery\x00", require_new=True)

    v2633 = composer.get("View", 0x2633)
    recs = pixo_records(v2633)
    if len(v2633) != 1148 or len(recs) != 13:
        raise ValueError(f"Unexpected stock View 0x2633 layout (len={len(v2633)}, count={len(recs)})")
    if len(recs[5]) != 88 or (
        word(recs[5], 0),
        word(recs[5], 4),
        word(recs[5], 8),
        word(recs[5], 12),
        word(recs[5], 16),
        word(recs[5], 24),
        word(recs[5], 0x4C),
    ) != (0x54, 0x1580, 0x53747220, 0x00003343, 0x00003300, 0x01000A00, 0x257E0000):
        raise ValueError("Unexpected stock View 0x2633[5] (Available value) layout")
    if len(recs[6]) != 88 or (
        word(recs[6], 0),
        word(recs[6], 4),
        word(recs[6], 8),
        word(recs[6], 12),
        word(recs[6], 16),
        word(recs[6], 24),
        word(recs[6], 0x4C),
    ) != (0x54, 0x1580, 0x53747220, 0x00000000, 0xFFFFFFFF, 0x01000A00, 0x257CFF2F):
        raise ValueError("Unexpected stock View 0x2633[6] (Available label) layout")

    val_rec = bytearray(recs[5])
    struct.pack_into("<I", val_rec, 12, 0x00006181)
    lbl_rec = bytearray(recs[6])
    struct.pack_into("<I", lbl_rec, 0x4C, 0x257C6180)

    new_recs = recs[:7] + [bytes(val_rec), bytes(lbl_rec)] + recs[7:]
    new_v2633 = struct.pack("<I", len(new_recs)) + b"".join(new_recs)
    if len(new_v2633) != 1324 or len(new_recs) != 15:
        raise ValueError(f"Unexpected mutated View 0x2633 size {len(new_v2633)}")
    composer.put("View", 0x2633, new_v2633)

    info = {
        "feature": "about_battery",
        "view": "0x2633",
        "view_children": len(new_recs),
        "str_id": "0x6180",
        "prop_id": "0x6181",
    }
    composer.change_log.append(info)
    return info


def mutate_play_next_resources(composer: PixoResourceComposer) -> dict:
    """Compose track-list Hold-Center Play Next action sheets (0x6190..0x619A) & TCmd hooks."""
    for k in range(0x6190, 0x61A0):
        if any(composer.has_key(tag, k) for tag in ("View", "Menu", "Str ")):
            raise ValueError(f"play_next resource key 0x{k:04X} already allocated")

    # 1. Root View 0x250D + Views 0x6190..0x6195 + marquee View 0x6199
    _append_root_view_row(composer, 0x2790, 0x6190)
    root_rows = _append_root_view_row(composer, 0x2790, 0x6193)
    _add_menu_screen_views(composer, 0x6190, 0x6191, 0x6192)
    _add_menu_screen_views(composer, 0x6193, 0x6194, 0x6195)

    v278d = composer.get("View", 0x278D)
    v278d_recs = pixo_records(v278d)
    if (
        len(v278d) != 84
        or len(v278d_recs) != 1
        or len(v278d_recs[0]) != 80
        or word(v278d_recs[0], 4) != 0x1780
        or word(v278d_recs[0], 12) != 0xFF1E
    ):
        raise ValueError("Unexpected stock View 0x278D layout for play_next")
    composer.put("View", 0x6192, v278d, require_new=True)

    vff1e_recs = pixo_records(composer.get("View", 0xFFFFFF1E))
    if len(vff1e_recs) != 3:
        raise ValueError(f"Unexpected stock View 0xFFFFFF1E child count {len(vff1e_recs)}")
    label = bytearray(vff1e_recs[2])
    if (
        len(label) != 0x58
        or word(label, 0) != 0x54
        or word(label, 4) != 0x1580
        or word(label, 8) != 0x53747220
        or word(label, 12) != 0x301
    ):
        raise ValueError("Unexpected View 0xFFFFFF1E child[2] layout for play_next")
    struct.pack_into("<II", label, 0, 0x64, 0x3180)
    label.extend(struct.pack("<4I", 140, 1250, 8, 25))
    v6199 = struct.pack("<I", 3) + vff1e_recs[0] + vff1e_recs[1] + bytes(label)
    if len(v6199) != 272:
        raise ValueError(f"Unexpected View 0x6199 size {len(v6199)}")
    composer.put("View", 0x6199, v6199, require_new=True)

    selected_child = bytearray(v278d_recs[0])
    struct.pack_into("<I", selected_child, 12, 0x6199)
    list_2child = struct.pack("<I", 2) + v278d_recs[0] + bytes(selected_child)
    composer.put("View", 0x6195, list_2child, require_new=True)

    # 2. TCmd 0x2380: allocate 6 explicit atoms and rewrite Hold-Center Atoms 1917, 1930, 1931
    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, orig_funcs = tcmd_parse(tcmd_blob)
    base = max(max_atom, 2287)
    pn_screen, pn_otg_screen, pn_exec, pn_play, pn_add, pn_remove = range(base, base + 6)
    composer.meta["play_next_atoms"] = (
        pn_screen,
        pn_otg_screen,
        pn_exec,
        pn_play,
        pn_add,
        pn_remove,
    )

    finish = b"\x43\x05"
    title = lambda key: tcmd_call(1751, tcmd_int(0x80), tcmd_int(key))
    sel_ee = lambda arg, keep=False: tcmd_method(0xEE, arg, owner=0x8B9, keep=keep)
    cond_ge0 = tcmd_op(0x56, 0) + b"\x3e\x17"

    def stage_and_open(kind: int, screen_atom: int) -> bytes:
        encoded = tcmd_int(-16 - kind) + tcmd_op(0x56, 0) + tcmd_int(2) + b"\x18\x1c"
        open_seq = (
            title(0x6190)
            + tcmd_method(0x74, tcmd_sym(screen_atom), owner=0x8A9)
            + tcmd_call(1802)
        )
        return sel_ee(encoded, keep=True) + tcmd_op(0x07, 3 + len(open_seq)) + open_seq

    bind_release_noop = tcmd_method(0x68, tcmd_int(3), tcmd_int(0x6F), tcmd_sym(1740), owner=0x8A9)
    read_selected_row = (
        tcmd_method(0xA8, owner=0x8AA, keep=True) + tcmd_op(0x57, 0) + b"\x51"
    )
    f4_check = tcmd_method(0xF4, tcmd_op(0x56, 0), owner=0x8B9, keep=True)

    b0 = stage_and_open(0, pn_screen)
    b1 = stage_and_open(1, pn_screen)
    b2 = stage_and_open(2, pn_otg_screen)

    new_1917 = (
        read_selected_row
        + cond_ge0
        + tcmd_op(0x45, 3 + len(f4_check))
        + f4_check
        + tcmd_op(0x07, 3 + len(b2))
        + b2
        + bind_release_noop
        + finish
    )
    inner_1930 = (
        read_selected_row
        + cond_ge0
        + tcmd_op(0x07, 3 + len(b0))
        + b0
    )
    new_1930 = (
        tcmd_method(0x11D, owner=0x8B9, keep=True)
        + tcmd_op(0x07, 3 + len(inner_1930))
        + inner_1930
        + bind_release_noop
        + finish
    )
    new_1931 = (
        read_selected_row
        + cond_ge0
        + tcmd_op(0x07, 3 + len(b1))
        + b1
        + bind_release_noop
        + finish
    )

    updated_funcs: list[tuple[int, int, int, int, bytes]] = []
    rewritten: set[int] = set()
    for atom, argc, local, stack, code in orig_funcs:
        if atom == 1917:
            if (argc, local, stack, len(code)) != (1, 1, 5, 76):
                raise ValueError(
                    f"Unexpected stock TCmd atom 1917 header/size: {(argc, local, stack, len(code))}"
                )
            updated_funcs.append((atom, 1, 1, 6, new_1917))
            rewritten.add(atom)
        elif atom == 1930:
            if (argc, local, stack, len(code)) != (1, 1, 5, 90):
                raise ValueError(
                    f"Unexpected stock TCmd atom 1930 header/size: {(argc, local, stack, len(code))}"
                )
            updated_funcs.append((atom, 1, 1, 6, new_1930))
            rewritten.add(atom)
        elif atom == 1931:
            if (argc, local, stack, len(code)) != (1, 1, 5, 76):
                raise ValueError(
                    f"Unexpected stock TCmd atom 1931 header/size: {(argc, local, stack, len(code))}"
                )
            updated_funcs.append((atom, 1, 1, 6, new_1931))
            rewritten.add(atom)
        else:
            updated_funcs.append((atom, argc, local, stack, code))
    if rewritten != {1917, 1930, 1931}:
        raise ValueError(f"Missing expected stock Track-List TCmd atoms: {sorted(rewritten)}")

    ok_pop = tcmd_call(1712, b"\x42") + finish
    exec_code = (
        sel_ee(tcmd_op(0x54, 0), keep=True)
        + tcmd_op(0x07, 3 + len(ok_pop))
        + ok_pop
        + title(0x619A)
        + finish
    )
    play_code = tcmd_call(pn_exec, tcmd_int(-2)) + finish
    add_code = tcmd_call(pn_exec, tcmd_int(-3)) + finish
    rem_ok = (
        tcmd_sym(0x08AC)
        + tcmd_op(0x57, 0)
        + b"\x51"
        + b"\x6c\x08\xac\x42\x6d\x08\xac\x02"
        + tcmd_method(0x79, owner=0x8A9)
        + tcmd_method(0x79, owner=0x8A9)
        + tcmd_call(1751, tcmd_int(0x3300), tcmd_int(0x331A))
        + tcmd_call(1911)
        + b"\x6c\x08\xac"
        + tcmd_op(0x56, 0)
        + b"\x6d\x08\xac\x02"
        + finish
    )
    remove_code = (
        sel_ee(tcmd_int(-4), keep=True)
        + tcmd_op(0x07, 3 + len(rem_ok))
        + rem_ok
        + title(0x619A)
        + finish
    )

    added = [
        (pn_screen, 1, 0, 6, _np_screen_bytecode(0x6190, call_atom=False)),
        (pn_otg_screen, 1, 0, 6, _np_screen_bytecode(0x6193, call_atom=False)),
        (pn_exec, 1, 0, 6, exec_code),
        (pn_play, 1, 0, 6, play_code),
        (pn_add, 1, 0, 6, add_code),
        (pn_remove, 1, 1, 6, remove_code),
    ]
    new_explicit = explicit_ids + tuple(range(base, base + 6))
    composer.put(
        "TCmd",
        0x2380,
        tcmd_serialize(tcmd_blob, pn_remove + 1, head, new_explicit, footer, updated_funcs + added),
    )

    # 3. Menus 0x6192 & 0x6195
    music_rows = pixo_records(composer.get("Menu", 0x25EE))
    if not music_rows:
        raise ValueError("Empty stock Menu 0x25EE")
    m6192_rows = [
        _make_action_row(music_rows[0], pn_play, 0x6196),
        _make_action_row(music_rows[0], pn_add, 0x6197),
    ]
    m6195_rows = [
        _make_action_row(music_rows[0], pn_play, 0x6196),
        _make_action_row(music_rows[0], pn_remove, 0x6198),
    ]
    composer.put("Menu", 0x6192, struct.pack("<I", 2) + b"".join(m6192_rows), require_new=True)
    composer.put("Menu", 0x6195, struct.pack("<I", 2) + b"".join(m6195_rows), require_new=True)

    # 4. MAIN Str entries
    for key, text in (
        (0x6190, b"Options\x00"),
        (0x6196, b"Play Next\x00"),
        (0x6197, b"Add to On-The-Go\x00"),
        (0x6198, b"Remove from On-The-Go\x00"),
        (0x619A, b"Unavailable\x00"),
    ):
        composer.put("Str ", key, text, require_new=True)

    info = {
        "feature": "play_next",
        "root_view_rows": root_rows,
        "views": ["0x6190", "0x6191", "0x6192", "0x6193", "0x6194", "0x6195", "0x6199"],
        "menus": ["0x6192", "0x6195"],
        "tcmd_rewrites": [1917, 1930, 1931],
        "tcmd_atoms": [pn_screen, pn_remove],
    }
    composer.change_log.append(info)
    return info

def mutate_queue_actions_resources(composer: PixoResourceComposer) -> dict:
    """Compose Play Last & Album-list Hold-Center action sheet (0x61A0..0x61A5) & TCmd Atom 1946."""
    for k in range(0x61A0, 0x61A6):
        if any(composer.has_key(tag, k) for tag in ("View", "Menu", "Str ")):
            raise ValueError(f"queue_actions resource key 0x{k:04X} already allocated")
    if "play_next_atoms" not in composer.meta:
        raise ValueError("queue_actions requires play_next resource state (play_next_atoms)")
    _, _, pn_exec, pn_play, pn_add, pn_remove = composer.meta["play_next_atoms"]

    # 1. Root View 0x250D + Album Options Views 0x61A0..0x61A2
    root_rows = _append_root_view_row(composer, 0x2790, 0x61A0)
    _add_menu_screen_views(composer, 0x61A0, 0x61A1, 0x61A2)
    v278d = composer.get("View", 0x278D)
    v278d_recs = pixo_records(v278d)
    if (
        len(v278d) != 84
        or len(v278d_recs) != 1
        or len(v278d_recs[0]) != 80
        or word(v278d_recs[0], 4) != 0x1780
        or word(v278d_recs[0], 12) != 0xFF1E
    ):
        raise ValueError("Unexpected stock View 0x278D layout for queue_actions")
    composer.put("View", 0x61A2, v278d, require_new=True)

    # 2. TCmd 0x2380: allocate qa_album_screen & qa_play_last; rewrite Album-list Atom 1946
    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, orig_funcs = tcmd_parse(tcmd_blob)
    base = max(max_atom, 2287)
    qa_album_screen, qa_play_last = base, base + 1
    composer.meta["queue_actions_atoms"] = (qa_album_screen, qa_play_last)

    finish = b"\x43\x05"
    title = lambda key: tcmd_call(1751, tcmd_int(0x80), tcmd_int(key))
    sel_ee = lambda arg, keep=False: tcmd_method(0xEE, arg, owner=0x8B9, keep=keep)
    cond_ge0 = tcmd_op(0x56, 0) + b"\x3e\x17"
    cond_eq0 = tcmd_op(0x56, 0) + b"\x3e\x12"
    read_selected_row = (
        tcmd_method(0xA8, owner=0x8AA, keep=True) + tcmd_op(0x57, 0) + b"\x51"
    )
    bind_release_noop = tcmd_method(0x68, tcmd_int(3), tcmd_int(0x6F), tcmd_sym(1740), owner=0x8A9)

    encoded = tcmd_int(-16 - 3) + tcmd_op(0x56, 0) + tcmd_int(2) + b"\x18\x1c"
    open_seq = (
        title(0x6190)
        + tcmd_method(0x74, tcmd_sym(qa_album_screen), owner=0x8A9)
        + tcmd_call(1802)
    )
    b3 = sel_ee(encoded, keep=True) + tcmd_op(0x07, 3 + len(open_seq)) + open_seq

    updated_funcs: list[tuple[int, int, int, int, bytes]] = []
    rewrote_1946 = False
    for atom, argc, local, stack, code in orig_funcs:
        if atom == 1946:
            if (argc, local, stack, len(code)) != (1, 2, 5, 112) or code[110:] != finish:
                raise ValueError(
                    f"Unexpected stock TCmd atom 1946 header/size: {(argc, local, stack, len(code))}"
                )
            stock_all_otg = code[57:110]
            composer.meta["qa_stock_all_otg"] = stock_all_otg
            then_all = stock_all_otg + tcmd_op(0x06, 3 + len(b3))
            if_all_else_album = cond_eq0 + tcmd_op(0x07, 3 + len(then_all)) + then_all + b3
            inner_ge0 = (
                read_selected_row
                + cond_ge0
                + tcmd_op(0x07, 3 + len(if_all_else_album))
                + if_all_else_album
            )
            new_1946 = (
                tcmd_method(0x11D, owner=0x8B9, keep=True)
                + tcmd_op(0x07, 3 + len(inner_ge0))
                + inner_ge0
                + bind_release_noop
                + finish
            )
            updated_funcs.append((atom, 1, 2, 6, new_1946))
            rewrote_1946 = True
        else:
            updated_funcs.append((atom, argc, local, stack, code))
    if not rewrote_1946:
        raise ValueError("Missing stock Album-list TCmd atom 1946")

    added = [
        (qa_album_screen, 1, 0, 6, _np_screen_bytecode(0x61A0, call_atom=False)),
        (qa_play_last, 1, 0, 6, tcmd_call(pn_exec, tcmd_int(-5)) + finish),
    ]
    new_explicit = explicit_ids + (qa_album_screen, qa_play_last)
    composer.put(
        "TCmd",
        0x2380,
        tcmd_serialize(tcmd_blob, qa_play_last + 1, head, new_explicit, footer, updated_funcs + added),
    )

    # 3. Expand Menu 0x6192 & 0x6195 to 3 rows (Play Next, Play Last, Add/Remove OTG) & create Menu 0x61A2
    music_rows = pixo_records(composer.get("Menu", 0x25EE))
    if not music_rows:
        raise ValueError("Empty stock Menu 0x25EE")
    m6192_rows = [
        _make_action_row(music_rows[0], pn_play, 0x6196),
        _make_action_row(music_rows[0], qa_play_last, 0x61A3),
        _make_action_row(music_rows[0], pn_add, 0x6197),
    ]
    m6195_rows = [
        _make_action_row(music_rows[0], pn_play, 0x6196),
        _make_action_row(music_rows[0], qa_play_last, 0x61A3),
        _make_action_row(music_rows[0], pn_remove, 0x6198),
    ]
    m61a2_rows = [
        _make_action_row(music_rows[0], pn_play, 0x61A4),
        _make_action_row(music_rows[0], qa_play_last, 0x61A5),
        _make_action_row(music_rows[0], pn_add, 0x6197),
    ]
    composer.put("Menu", 0x6192, struct.pack("<I", 3) + b"".join(m6192_rows))
    composer.put("Menu", 0x6195, struct.pack("<I", 3) + b"".join(m6195_rows))
    composer.put("Menu", 0x61A2, struct.pack("<I", 3) + b"".join(m61a2_rows), require_new=True)

    # 4. MAIN Str entries
    for key, text in (
        (0x61A3, b"Play Last\x00"),
        (0x61A4, b"Play Album Next\x00"),
        (0x61A5, b"Play Album Last\x00"),
    ):
        composer.put("Str ", key, text, require_new=True)

    info = {
        "feature": "queue_actions",
        "root_view_rows": root_rows,
        "views": ["0x61A0", "0x61A1", "0x61A2"],
        "menus": ["0x6192", "0x6195", "0x61A2"],
        "tcmd_rewrites": [1946],
        "tcmd_atoms": [qa_album_screen, qa_play_last],
    }
    composer.change_log.append(info)
    return info


def mutate_browse_actions_resources(composer: PixoResourceComposer) -> dict:
    """Compose Track/OTG/Album Browse Album & Browse Artist sheets (0x61A6..0x61AC) & TCmd atoms."""
    for k in range(0x61A6, 0x61B0):
        if any(composer.has_key(tag, k) for tag in ("View", "Menu", "Str ")):
            raise ValueError(f"browse_actions resource key 0x{k:04X} already allocated")

    # Dynamically resolve play_next / queue_actions atoms from existing Menu & TCmd resources
    m6192_rows = pixo_records(composer.get("Menu", 0x6192))
    m6195_rows = pixo_records(composer.get("Menu", 0x6195))
    if len(m6192_rows) != 3 or len(m6195_rows) != 3:
        raise ValueError(
            f"Unexpected Menu 0x6192 ({len(m6192_rows)}) or 0x6195 ({len(m6195_rows)}) row count for browse_actions"
        )
    def _row_atom(row_blob: bytes) -> int:
        val = word(row_blob, 12)
        if (val & 3) != 2:
            raise ValueError(f"Unexpected encoded Menu row atom value 0x{val:X}")
        return (val - 2) // 4

    pn_play = _row_atom(m6192_rows[0])
    qa_play_last = _row_atom(m6192_rows[1])
    pn_add = _row_atom(m6192_rows[2])
    pn_remove = _row_atom(m6195_rows[2])

    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, orig_funcs = tcmd_parse(tcmd_blob)
    func_map = {atom: (argc, local, stack, code) for atom, argc, local, stack, code in orig_funcs}
    if 1931 not in func_map:
        raise ValueError("Missing TCmd atom 1931 for browse_actions")
    code_1931 = func_map[1931][3]
    push_prefix = tcmd_sym(0x8A9) + tcmd_op(0x35, 0x74) + b"\x39\x3b"
    p_idx = code_1931.find(push_prefix)
    if p_idx < 0 or p_idx + len(push_prefix) + 2 > len(code_1931):
        raise ValueError("Could not resolve pn_screen from TCmd atom 1931")
    pn_screen = struct.unpack_from(">H", code_1931, p_idx + len(push_prefix))[0]

    # 1. Root View 0x250D + Music Track Options Views 0x61A6..0x61A8
    root_rows = _append_root_view_row(composer, 0x2790, 0x61A6)
    _add_menu_screen_views(composer, 0x61A6, 0x61A7, 0x61A8)
    v278d = composer.get("View", 0x278D)
    v278d_recs = pixo_records(v278d)
    if (
        len(v278d) != 84
        or len(v278d_recs) != 1
        or len(v278d_recs[0]) != 80
        or word(v278d_recs[0], 4) != 0x1780
        or word(v278d_recs[0], 12) != 0xFF1E
    ):
        raise ValueError("Unexpected stock View 0x278D layout for browse_actions")
    composer.put("View", 0x61A8, v278d, require_new=True)

    # 2. TCmd 0x2380: allocate 4 explicit atoms & rewrite Atom 1930 only (1917, 1931, 1946 untouched)
    base = max(max_atom, 2287)
    ba_track_screen, ba_unwind_music, ba_browse_album, ba_browse_artist = range(base, base + 4)
    composer.meta["browse_actions_atoms"] = (
        ba_track_screen,
        ba_unwind_music,
        ba_browse_album,
        ba_browse_artist,
    )

    finish = b"\x43\x05"
    title = lambda key: tcmd_call(1751, tcmd_int(0x80), tcmd_int(key))
    sel_ee = lambda arg, keep=False: tcmd_method(0xEE, arg, owner=0x8B9, keep=keep)
    bind_release_noop = tcmd_method(0x68, tcmd_int(3), tcmd_int(0x6F), tcmd_sym(1740), owner=0x8A9)
    read_selected_row = (
        tcmd_method(0xA8, owner=0x8AA, keep=True) + tcmd_op(0x57, 0) + b"\x51"
    )
    cond_ge0 = tcmd_op(0x56, 0) + b"\x3e\x17"

    encoded_k0 = tcmd_int(-16) + tcmd_op(0x56, 0) + tcmd_int(2) + b"\x18\x1c"
    push_pod = tcmd_method(0x74, tcmd_sym(pn_screen), owner=0x8A9)
    push_mus = (
        tcmd_method(0x74, tcmd_sym(ba_track_screen), owner=0x8A9)
        + tcmd_op(0x06, 3 + len(push_pod))
    )
    branch_mus_pod = (
        tcmd_op(0x56, 1)
        + tcmd_int(2)
        + b"\x12"
        + tcmd_op(0x07, 3 + len(push_mus))
        + push_mus
        + push_pod
    )
    open_seq = title(0x6190) + branch_mus_pod + tcmd_call(1802)
    stage_k0 = (
        sel_ee(encoded_k0, keep=True)
        + tcmd_op(0x57, 1)
        + b"\x51"
        + tcmd_op(0x56, 1)
        + tcmd_op(0x07, 3 + len(open_seq))
        + open_seq
    )
    inner_1930 = read_selected_row + cond_ge0 + tcmd_op(0x07, 3 + len(stage_k0)) + stage_k0
    new_1930 = (
        tcmd_method(0x11D, owner=0x8B9, keep=True)
        + tcmd_op(0x07, 3 + len(inner_1930))
        + inner_1930
        + bind_release_noop
        + finish
    )

    updated_funcs: list[tuple[int, int, int, int, bytes]] = []
    rewrote_1930 = False
    for atom, argc, local, stack, code in orig_funcs:
        if atom == 1930:
            if (argc, local, stack, len(code)) != (1, 1, 6, 118):
                raise ValueError(
                    f"Unexpected play_next TCmd atom 1930 header/size: {(argc, local, stack, len(code))}"
                )
            updated_funcs.append((atom, 1, 2, 6, new_1930))
            rewrote_1930 = True
        else:
            updated_funcs.append((atom, argc, local, stack, code))
    if not rewrote_1930:
        raise ValueError("Missing TCmd atom 1930")

    fb_unwind = tcmd_call(1707) + tcmd_call(1923)
    direct_unwind = tcmd_call(1714, tcmd_sym(1924)) + tcmd_op(0x06, 3 + len(fb_unwind))
    unwind_code = (
        tcmd_method(0x7E, tcmd_sym(1924), owner=0x8A9, keep=True)
        + tcmd_op(0x07, 3 + len(direct_unwind))
        + direct_unwind
        + fb_unwind
        + finish
    )

    def _browse_atom_code(preflight_op: int, hdr_str: int, dest_atom: int) -> bytes:
        err_tail = title(0x619A) + finish
        ok_body = title(hdr_str) + tcmd_call(dest_atom) + finish
        apply_step = sel_ee(tcmd_int(-8), keep=True) + tcmd_op(0x07, 3 + len(ok_body)) + ok_body
        pre_ok = tcmd_call(1720, tcmd_sym(ba_unwind_music)) + apply_step
        return sel_ee(tcmd_int(preflight_op), keep=True) + tcmd_op(0x07, 3 + len(pre_ok)) + pre_ok + err_tail

    added = [
        (ba_track_screen, 1, 0, 6, _np_screen_bytecode(0x61A6, call_atom=False)),
        (ba_unwind_music, 0, 0, 6, unwind_code),
        (ba_browse_album, 1, 0, 6, _browse_atom_code(-6, 0x61AB, 1926)),
        (ba_browse_artist, 1, 0, 6, _browse_atom_code(-7, 0x61AC, 1942)),
    ]
    new_explicit = explicit_ids + tuple(range(base, base + 4))
    composer.put(
        "TCmd",
        0x2380,
        tcmd_serialize(tcmd_blob, ba_browse_artist + 1, head, new_explicit, footer, updated_funcs + added),
    )

    # 3. Create Menu 0x61A8 (5 rows) and expand Menu 0x6195 (3->5 rows) & Menu 0x61A2 (3->4 rows)
    music_rows = pixo_records(composer.get("Menu", 0x25EE))
    if not music_rows:
        raise ValueError("Empty stock Menu 0x25EE")
    m61a8_rows = [
        _make_action_row(music_rows[0], pn_play, 0x6196),
        _make_action_row(music_rows[0], qa_play_last, 0x61A3),
        _make_action_row(music_rows[0], ba_browse_album, 0x61A9),
        _make_action_row(music_rows[0], ba_browse_artist, 0x61AA),
        _make_action_row(music_rows[0], pn_add, 0x6197),
    ]
    m6195_rows = [
        _make_action_row(music_rows[0], pn_play, 0x6196),
        _make_action_row(music_rows[0], qa_play_last, 0x61A3),
        _make_action_row(music_rows[0], ba_browse_album, 0x61A9),
        _make_action_row(music_rows[0], ba_browse_artist, 0x61AA),
        _make_action_row(music_rows[0], pn_remove, 0x6198),
    ]
    m61a2_rows = [
        _make_action_row(music_rows[0], pn_play, 0x61A4),
        _make_action_row(music_rows[0], qa_play_last, 0x61A5),
        _make_action_row(music_rows[0], ba_browse_artist, 0x61AA),
        _make_action_row(music_rows[0], pn_add, 0x6197),
    ]
    composer.put("Menu", 0x61A8, struct.pack("<I", 5) + b"".join(m61a8_rows), require_new=True)
    composer.put("Menu", 0x6195, struct.pack("<I", 5) + b"".join(m6195_rows))
    composer.put("Menu", 0x61A2, struct.pack("<I", 4) + b"".join(m61a2_rows))

    # 4. MAIN Str entries
    for key, text in (
        (0x61A9, b"Browse Album\x00"),
        (0x61AA, b"Browse Artist\x00"),
        (0x61AB, b"Album Songs\x00"),
        (0x61AC, b"Artist Albums\x00"),
    ):
        composer.put("Str ", key, text, require_new=True)

    info = {
        "feature": "browse_actions",
        "root_view_rows": root_rows,
        "views": ["0x61A6", "0x61A7", "0x61A8"],
        "menus": ["0x61A8", "0x6195", "0x61A2"],
        "tcmd_rewrites": [1930],
        "tcmd_atoms": [ba_track_screen, ba_browse_artist],
    }
    composer.change_log.append(info)
    return info


def _encode_bmap_2bpp(rows: tuple[str, ...]) -> bytes:
    """Encode an ASCII-art (' ', '.', ':', '#') 2-bpp MSB-first Pixo BMap resource."""
    h = len(rows)
    w = len(rows[0])
    row_bytes = ((w * 2 + 31) // 32) * 4
    px_map = {" ": 0, ".": 1, ":": 2, "#": 3}
    data = bytearray(h * row_bytes)
    for y, r in enumerate(rows):
        if len(r) != w:
            raise ValueError(f"BMap row {y} width {len(r)} != {w}")
        for x, ch in enumerate(r):
            v = px_map[ch]
            data[y * row_bytes + (x >> 2)] |= v << (6 - 2 * (x & 3))
    hdr = struct.pack("<IIIIHHII", 0, 0, h, w, row_bytes, 2, 0, len(data))
    return hdr + bytes(data)


def mutate_header_battery_resources(
    composer: PixoResourceComposer, with_about_battery: bool | None = None
) -> dict:
    """Compose 33x10 View 0x334A[21..23] (0x61B6..0x61B8 + 0x61B1), Settings Menu 0x278D row (0x61B0), and conditional About dedup (0x61B2..0x61B5)."""
    for k in range(0x61B0, 0x61B9):
        if any(composer.has_key(tag, k) for tag in ("BMap", "View", "Menu", "Str ")):
            raise ValueError(f"header_battery resource key 0x{k:04X} already allocated")

    if with_about_battery is None:
        with_about_battery = "about_battery" in set(composer.meta.get("enabled_features", ()))

    # 1. MAIN Str 0x61B0 ('Battery %')
    composer.put("Str ", 0x61B0, b"Battery %\x00", require_new=True)

    # 2. Widen View 0x334A to 33x10 (x=104..137) in all 4 parent header views & keep View 0x4B80[5] clear
    for pvid, cidx in ((0x261D, 3), (0x2883, 2), (0x4482, 2), (0x4B80, 4)):
        pv = composer.get("View", pvid)
        precs = [bytearray(r) for r in pixo_records(pv)]
        if word(precs[cidx], 12) != 0x334A or struct.unpack_from("<3I", precs[cidx], 40) != (0, 0x80000004, 25):
            raise ValueError(f"Unexpected View 0x{pvid:04X}[{cidx}] 0x334A bounds")
        struct.pack_into("<I", precs[cidx], 48, 33)
        if pvid == 0x4B80:
            if (
                word(precs[5], 12) != 0x4B8B
                or struct.unpack_from("<3I", precs[5], 40) != (0, 0x80000002, 61)
                or struct.unpack_from("<3I", precs[5], 64) != (0, 0x80000004, 48)
            ):
                raise ValueError("Unexpected View 0x4B80[5] (0x4B8B) layout")
            struct.pack_into("<I", precs[5], 72, 41)
        composer.put("View", pvid, struct.pack("<I", len(precs)) + b"".join(precs))

    # 3. Three 8x10 2-bpp BMap resources (0x61B6=battery, 0x61B7=lightning bolt, 0x61B8=power plug)
    bmap_art = {
        0x61B6: (
            "  ####  ",
            " ###### ",
            " #    # ",
            " # ## # ",
            " # ## # ",
            " # ## # ",
            " # ## # ",
            " # ## # ",
            " #    # ",
            " ###### ",
        ),
        0x61B7: (
            "  .#### ",
            "  :###  ",
            " .###.  ",
            " :## ...",
            ".#######",
            ":######.",
            "   .##. ",
            "   ##.  ",
            "  .#    ",
            "  #.    ",
        ),
        0x61B8: (
            "  #  #  ",
            "  #  #  ",
            " ###### ",
            " ###### ",
            " ###### ",
            "  ####  ",
            "   ##   ",
            "   ##   ",
            "   ##   ",
            "   ##   ",
        ),
    }
    for bid, rows in bmap_art.items():
        composer.put("BMap", bid, _encode_bmap_2bpp(rows), require_new=True)

    # 4. View 0x334A: right-align [0..20] at L=+8 (x=112..137) and append composite children [21..23] (0x61B6..0x61B8)
    v334a = composer.get("View", 0x334A)
    v334a_recs = [bytearray(r) for r in pixo_records(v334a)]
    if len(v334a) != 1648 or len(v334a_recs) != 21:
        raise ValueError(f"Unexpected stock View 0x334A layout (len={len(v334a)}, count={len(v334a_recs)})")
    bmap_tpl = bytes(v334a_recs[4])
    diag_rec = bytes(v334a_recs[20])
    if (
        len(bmap_tpl) != 76
        or word(bmap_tpl, 4) != 0x1280
        or bmap_tpl[8:12][::-1] != b"BMap"
        or len(diag_rec) != 88
        or (
            word(diag_rec, 0),
            word(diag_rec, 4),
            word(diag_rec, 8),
            word(diag_rec, 12),
            word(diag_rec, 16),
            word(diag_rec, 24),
            word(diag_rec, 0x4C),
        ) != (0x54, 0x1580, 0x53747220, 0x00003349, 0x00003300, 0x01000200, 0x257D0000)
    ):
        raise ValueError("Unexpected stock View 0x334A child template layout")

    for rec in v334a_recs:
        if struct.unpack_from("<3I", rec, 40) != (0, 0x80000002, 0):
            raise ValueError("Unexpected stock View 0x334A child L anchor")
        struct.pack_into("<I", rec, 48, 8)

    pct_sub = bytearray(diag_rec)
    struct.pack_into("<I", pct_sub, 12, 0x000061B1)
    struct.pack_into("<I", pct_sub, 24, 0x01000A00)
    struct.pack_into("<3i", pct_sub, 28, 0, -0x7FFFFFFE, 1)
    struct.pack_into("<3i", pct_sub, 40, 0, -0x7FFFFFFE, 0)
    struct.pack_into("<3i", pct_sub, 52, 0, -0x7FFFFFFE, 0)
    struct.pack_into("<3i", pct_sub, 64, 0, -0x7FFFFFFE, -9)
    struct.pack_into("<3I", pct_sub, 0x4C, 0x25470000, 0, 0)

    v261d_recs = pixo_records(composer.get("View", 0x261D))
    comp_tpl = bytearray(v261d_recs[4])
    if len(comp_tpl) != 80 or word(comp_tpl, 4) != 0x1100:
        raise ValueError("Unexpected stock cls=0x1100 template in View 0x261D[4]")

    comp_recs: list[bytes] = []
    for vid in (0x61B6, 0x61B7, 0x61B8):
        icon_sub = bytearray(bmap_tpl)
        struct.pack_into("<I", icon_sub, 12, vid)
        struct.pack_into("<I", icon_sub, 24, 0x00000A00)
        struct.pack_into("<3i", icon_sub, 28, 0, -0x7FFFFFFE, 0)
        struct.pack_into("<3i", icon_sub, 40, 0, -0x7FFFFFFE, 25)
        struct.pack_into("<3i", icon_sub, 52, 0, -0x7FFFFFFE, 0)
        struct.pack_into("<3i", icon_sub, 64, 0, -0x7FFFFFFE, 0)
        composer.put("View", vid, struct.pack("<I", 2) + bytes(pct_sub) + bytes(icon_sub), require_new=True)

        crec = bytearray(comp_tpl)
        struct.pack_into("<I", crec, 12, vid)
        struct.pack_into("<i", crec, 16, -1)
        struct.pack_into("<I", crec, 24, 0x00000200)
        struct.pack_into("<3i", crec, 28, 0, -0x7FFFFFFE, 0)
        struct.pack_into("<3i", crec, 40, 0, -0x7FFFFFFE, 0)
        struct.pack_into("<3i", crec, 52, 0, -0x7FFFFFFE, 0)
        struct.pack_into("<3i", crec, 64, 0, -0x7FFFFFFE, 0)
        comp_recs.append(bytes(crec))

    new_v334a = struct.pack("<I", 24) + b"".join(bytes(r) for r in v334a_recs) + b"".join(comp_recs)
    if len(new_v334a) != 1888:
        raise ValueError(f"Unexpected mutated View 0x334A size {len(new_v334a)}")
    composer.put("View", 0x334A, new_v334a)

    # 3. Settings Menu 0x278D: insert 0x61B0 toggle row immediately after Contrast
    rows = pixo_records(composer.get("Menu", 0x278D))
    contrast_idxs = [
        i
        for i, r in enumerate(rows)
        if len(r) == 40 and word(r, 24) == 0x27B3 and word(r, 32) == 0x0000FF9E
    ]
    repeat_matches = [r for r in rows if len(r) == 40 and word(r, 24) == 0x27B9]
    if len(contrast_idxs) != 1 or len(repeat_matches) != 1:
        raise ValueError(
            f"Unexpected Settings Menu 0x278D layout (contrast={contrast_idxs}, repeat={len(repeat_matches)})"
        )
    template = repeat_matches[0]
    if (word(template, 4), word(template, 8), word(template, 12), word(template, 28)) != (
        0x26,
        0x1B42,
        2007 * 4 + 2,
        0x2780,
    ):
        raise ValueError("Unexpected Settings Menu 0x278D Repeat template row")

    hb_row = bytearray(template)
    for off, val in ((16, 0), (20, 0x61B0), (24, 0x61B0), (32, 0x61B0)):
        struct.pack_into("<I", hb_row, off, val)
    insert_at = contrast_idxs[0] + 1
    new_rows = rows[:insert_at] + [bytes(hb_row)] + rows[insert_at:]
    composer.put("Menu", 0x278D, struct.pack("<I", len(new_rows)) + b"".join(new_rows))

    info: dict[str, object] = {
        "feature": "header_battery",
        "view_334a_children": 24,
        "bmap_ids": ["0x61B6", "0x61B7", "0x61B8"],
        "composite_views": ["0x61B6", "0x61B7", "0x61B8"],
        "menu_278d_row_index": insert_at,
        "menu_278d_rows": len(new_rows),
        "str_id": "0x61B0",
        "prop_id": "0x61B1",
        "with_about_battery": bool(with_about_battery),
    }

    # 4. Conditional zero-gap About deduplication (only when about_battery is also enabled)
    if with_about_battery:
        s2633_off, s2633_sz = composer.orig_entries["View"][0x2633]
        stock_v2633 = composer.base_osos[s2633_off : s2633_off + s2633_sz]
        if len(stock_v2633) != 1148 or word(stock_v2633, 0) != 13:
            raise ValueError(f"Unexpected pristine stock View 0x2633 layout (len={len(stock_v2633)})")
        composer.put("View", 0x61B5, stock_v2633, require_new=True)

        vff39 = composer.get("View", 0xFFFFFF39)
        ff39_recs = pixo_records(vff39)
        if (
            len(vff39) != 164
            or len(ff39_recs) != 2
            or word(ff39_recs[0], 12) != 0x2633
            or word(ff39_recs[1], 12) != 0xFF38
        ):
            raise ValueError("Unexpected stock View 0xFFFFFF39 layout for header_battery")
        ff39_rec0 = bytearray(ff39_recs[0])
        struct.pack_into("<I", ff39_rec0, 12, 0x61B5)
        composer.put(
            "View",
            0x61B4,
            struct.pack("<I", 2) + bytes(ff39_rec0) + ff39_recs[1],
            require_new=True,
        )

        v2632 = composer.get("View", 0x2632)
        v2632_recs = pixo_records(v2632)
        if len(v2632) != 88 or len(v2632_recs) != 1 or word(v2632_recs[0], 12) != 0xFF39:
            raise ValueError("Unexpected stock View 0x2632 layout for header_battery")
        v2632_rec0 = bytearray(v2632_recs[0])
        struct.pack_into("<I", v2632_rec0, 12, 0x61B4)
        composer.put("View", 0x61B3, struct.pack("<I", 1) + bytes(v2632_rec0), require_new=True)

        v2630 = bytearray(composer.get("View", 0x2630))
        if (
            len(v2630) != 184
            or word(v2630, 0) != 2
            or (word(v2630, 96), word(v2630, 116), word(v2630, 124)) != (0x2632, 0x2632, 0x2632)
        ):
            raise ValueError("Unexpected stock View 0x2630 layout for header_battery")
        for at in (96, 116, 124):
            struct.pack_into("<I", v2630, at, 0x61B3)
        composer.put("View", 0x61B2, bytes(v2630), require_new=True)

        root_rows = _append_root_view_row(composer, 0x2630, 0x61B2)

        tcmd_blob = composer.get("TCmd", 0x2380)
        max_atom, head, _, _, explicit_ids, footer, funcs = tcmd_parse(tcmd_blob)
        by_atom = {a[0]: a for a in funcs}
        if by_atom[1755][:4] != (1755, 1, 0, 3):
            raise ValueError(f"Unexpected stock TCmd Atom 1755 header: {by_atom[1755][:4]}")

        branch_9row = (
            tcmd_call(1718, tcmd_int(0x2630))
            + tcmd_method(0x96, tcmd_int(0x2633), owner=0x8AA)
            + b"\x43\x05"
        )
        branch_8row = (
            tcmd_call(1718, tcmd_int(0x61B2))
            + tcmd_method(0x96, tcmd_int(0x61B5), owner=0x8AA)
            + b"\x43\x05"
        )
        new_1755 = (
            tcmd_method(0x88, tcmd_int(0x261D), owner=0x8AA)
            + tcmd_method(0x13F, tcmd_int(0x61B1), tcmd_int(0x2780), owner=0x8C6, keep=True)
            + tcmd_int(0x27A1)
            + b"\x12"
            + tcmd_op(0x07, 3 + len(branch_9row))
            + branch_9row
            + branch_8row
        )
        if len(new_1755) != 91:
            raise ValueError(f"Unexpected Atom 1755 length {len(new_1755)}")

        power_tail = (
            tcmd_method(0x7F, tcmd_sym(1755), owner=0x8A9, keep=True)
            + tcmd_op(0x07, 14)
            + tcmd_call(1720, tcmd_sym(1755))
            + b"\x42\x05"
        )
        if len(power_tail) != 29:
            raise ValueError(f"Unexpected power_tail length {len(power_tail)}")

        exp_bases = {1825: 0x21, 1826: 0x19, 1830: 0x42, 1831: 0x3B}
        rewrites: dict[int, tuple[int, int, int, int, bytes]] = {
            1755: (1755, 1, 0, 5, new_1755),
        }
        for aid, exp_base in exp_bases.items():
            atom_id, argc, local, stack, code = by_atom[aid]
            trimmed = code.rstrip(b"\x00")
            if not trimmed.endswith(b"\x42\x05") or len(trimmed) - 2 != exp_base:
                raise ValueError(
                    f"Unexpected stock TCmd Atom {aid} trim/tail (len={len(trimmed)}, tail={trimmed[-2:].hex()})"
                )
            rewrites[aid] = (atom_id, argc, local, max(stack, 4), trimmed[:-2] + power_tail)

        updated_funcs = [rewrites.get(f[0], f) for f in funcs]
        new_tcmd = tcmd_serialize(tcmd_blob, max_atom, head, explicit_ids, footer, updated_funcs)
        validate_tcmd_profile(composer.base_osos, new_tcmd, target=composer.target)
        composer.put("TCmd", 0x2380, new_tcmd)

        info.update({
            "about_dedup_views": ["0x61B2", "0x61B3", "0x61B4", "0x61B5"],
            "root_view_rows": root_rows,
            "tcmd_rewrites": [1755, 1825, 1826, 1830, 1831],
        })

    composer.change_log.append(info)
    return info


def mutate_sleep_eot_resources(composer: PixoResourceComposer) -> dict:
    """Insert Str/Menu 0x61C0 ('End of Track') into Menu 0xFFFFFF72[1] and rewrite TCmd Atom 1982."""
    for k in range(0x61C0, 0x61C8):
        for tag in composer.headers:
            if composer.has_key(tag, k):
                raise ValueError(f"sleep_eot key {tag} 0x{k:04X} already allocated")
        for code in composer.locales:
            if composer.has_locale_str(code, k):
                raise ValueError(f"sleep_eot locale {code!r} Str 0x{k:04X} already allocated")

    # 1. MAIN Str 0x61C0
    composer.put("Str ", 0x61C0, b"End of Track\x00", require_new=True)

    # 2. Menu 0xFFFFFF72 (Sleep Timer submenu): insert Row [1] 0x61C0 between Off (0x27DA) and 15m (0x27DB)
    menu = composer.get("Menu", 0xFFFFFF72)
    rows = pixo_records(menu)
    if len(menu) != 244 or len(rows) != 6:
        raise ValueError(f"Unexpected stock Menu 0xFFFFFF72 layout (len={len(menu)}, count={len(rows)})")
    if struct.unpack("<10I", rows[0]) != (
        0x24,
        0x26,
        0x1B42,
        2019 * 4 + 2,
        0,
        0x0307FF71,
        0x27DA,
        0x2780,
        0xFF71,
        0,
    ):
        raise ValueError("Unexpected stock Menu 0xFFFFFF72[0] (Off) row")
    if struct.unpack("<10I", rows[1]) != (
        0x24,
        0x26,
        0x1B42,
        2019 * 4 + 2,
        0,
        0x0308FF70,
        0x27DB,
        0x2780,
        0xFF70,
        0,
    ):
        raise ValueError("Unexpected stock Menu 0xFFFFFF72[1] (15 Minutes) row")

    eot_row = bytearray(rows[0])
    for off in (20, 24, 32):
        struct.pack_into("<I", eot_row, off, 0x000061C0)
    new_rows = [rows[0], bytes(eot_row)] + rows[1:]
    new_menu = struct.pack("<I", len(new_rows)) + b"".join(new_rows)
    if len(new_rows) != 7 or len(new_menu) != 284:
        raise ValueError(f"Unexpected mutated Menu 0xFFFFFF72 size {len(new_menu)} ({len(new_rows)} rows)")
    composer.put("Menu", 0xFFFFFF72, new_menu)

    # 3. Rewrite TCmd 0x2380 Atom 1982 in-place (0 new explicit atoms; Off & 0x61C0 -> 0xFFFF)
    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, orig_funcs = tcmd_parse(tcmd_blob)

    cases = ((0x27DB, 15), (0x27DC, 30), (0x27DD, 60), (0x27DE, 90), (0x27DF, 120))
    case_bytes = bytearray()
    for idx, (prid, mins) in enumerate(cases):
        push_val = tcmd_int(mins)
        jmp_join = tcmd_op(0x06, 6 + 16 * (len(cases) - 1 - idx))
        then_part = push_val + jmp_join
        case_bytes.extend(
            tcmd_op(0x56, 0)
            + tcmd_int(prid)
            + b"\x12"
            + tcmd_op(0x07, 3 + len(then_part))
            + then_part
        )
    new_1982 = (
        tcmd_method(0x13F, tcmd_int(0x27D9), tcmd_int(0x2780), owner=0x8C6, keep=True)
        + tcmd_op(0x57, 0)
        + b"\x02"
        + tcmd_sym(0x8B8)
        + tcmd_op(0x35, 0x00D2)
        + b"\x39"
        + bytes(case_bytes)
        + tcmd_op(0x58, 0xFFFF)
        + tcmd_op(0x3A, 1)
        + b"\x02\x43\x05"
    )
    if len(new_1982) != 116:
        raise ValueError(f"Unexpected rewritten Atom 1982 size {len(new_1982)} != 116")

    updated_funcs: list[tuple[int, int, int, int, bytes]] = []
    rewrote_1982 = False
    for atom, argc, local, stack, code in orig_funcs:
        if atom == 1982:
            if (argc, local, stack, len(code)) != (1, 2, 4, 154):
                raise ValueError(f"Unexpected stock TCmd Atom 1982 header/size: {(argc, local, stack, len(code))}")
            updated_funcs.append((atom, 1, 1, 4, new_1982))
            rewrote_1982 = True
        else:
            updated_funcs.append((atom, argc, local, stack, code))
    if not rewrote_1982:
        raise ValueError("Missing stock TCmd Atom 1982")

    new_tcmd = tcmd_serialize(tcmd_blob, max_atom, head, explicit_ids, footer, updated_funcs)
    validate_tcmd_profile(composer.base_osos, new_tcmd, target=composer.target)
    composer.put("TCmd", 0x2380, new_tcmd)

    info = {
        "feature": "sleep_eot",
        "menu": "0xFFFFFF72",
        "menu_rows": len(new_rows),
        "str_id": "0x61C0",
        "tcmd_rewrites": [1982],
    }
    composer.change_log.append(info)
    return info


def mutate_media_restart_resources(composer: PixoResourceComposer) -> dict:
    """Prepend Row [0] ('Start Over', 0x61D0 -> mr_restart) to Spoken-Word menus (0x6162, 0x6165)."""
    for k in range(0x61D0, 0x61D4):
        for tag in composer.headers:
            if composer.has_key(tag, k):
                raise ValueError(f"media_restart key {tag} 0x{k:04X} already allocated")
        for code in composer.locales:
            if composer.has_locale_str(code, k):
                raise ValueError(f"media_restart locale {code!r} Str 0x{k:04X} already allocated")

    composer.put("Str ", 0x61D0, b"Start Over\x00", require_new=True)

    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, orig_funcs = tcmd_parse(tcmd_blob)
    mr_restart = max(max_atom, 2287)
    composer.meta["mr_restart_atom"] = mr_restart

    mr_code = (
        tcmd_method(0xE6, tcmd_int(-4), owner=0x8B9)
        + tcmd_call(1712, b"\x42")
        + b"\x43\x05"
    )
    if len(mr_code) != 26:
        raise ValueError(f"Unexpected mr_restart bytecode length {len(mr_code)} != 26")

    new_tcmd = tcmd_serialize(
        tcmd_blob,
        mr_restart + 1,
        head,
        explicit_ids + (mr_restart,),
        footer,
        list(orig_funcs) + [(mr_restart, 1, 0, 4, mr_code)],
    )
    validate_tcmd_profile(composer.base_osos, new_tcmd, target=composer.target)
    composer.put("TCmd", 0x2380, new_tcmd)

    music_rows = pixo_records(composer.get("Menu", 0x25EE))
    if not music_rows:
        raise ValueError("Empty stock Menu 0x25EE")
    start_over_row = _make_action_row(music_rows[0], mr_restart, 0x61D0)

    if not composer.has_key("Menu", 0x6162):
        raise ValueError("media_restart requires media_actions Menu 0x6162")
    updated_menus: dict[str, int] = {}
    for mid in (0x6162, 0x6165):
        if composer.has_key("Menu", mid):
            mrows = pixo_records(composer.get("Menu", mid))
            insert_at = 1 if (mrows and word(mrows[0], 20) == 0x61F3) else 0
            new_mrows = mrows[:insert_at] + [start_over_row] + mrows[insert_at:]
            composer.put("Menu", mid, struct.pack("<I", len(new_mrows)) + b"".join(new_mrows))
            updated_menus[f"0x{mid:04X}"] = len(new_mrows)

    info = {
        "feature": "media_restart",
        "menus": updated_menus,
        "str_ids": ["0x61D0"],
        "tcmd_atoms": [mr_restart],
    }
    composer.change_log.append(info)
    return info


def mutate_jack_resume_resources(composer: PixoResourceComposer) -> dict:
    """Insert Str 0x61D4..0x61D6 and Settings Menu 0x278D 'Jack Mode' row after Sound Check."""
    for k in range(0x61D4, 0x61E0):
        for tag in composer.headers:
            if composer.has_key(tag, k):
                raise ValueError(f"jack_resume key {tag} 0x{k:04X} already allocated")
        for code in composer.locales:
            if composer.has_locale_str(code, k):
                raise ValueError(f"jack_resume locale {code!r} Str 0x{k:04X} already allocated")

    rows = pixo_records(composer.get("Menu", 0x278D))
    sc_idxs = [
        i
        for i, r in enumerate(rows)
        if len(r) == 40 and word(r, 24) == 0x283E and word(r, 32) == 0x0000FF9F
    ]
    repeat_matches = [r for r in rows if len(r) == 40 and word(r, 24) == 0x27B9]
    if len(sc_idxs) != 1 or len(repeat_matches) != 1:
        raise ValueError(
            f"Unexpected Settings Menu 0x278D layout (sound_check={sc_idxs}, repeat={len(repeat_matches)})"
        )
    template = repeat_matches[0]
    if (word(template, 4), word(template, 8), word(template, 12), word(template, 28)) != (
        0x26,
        0x1B42,
        2007 * 4 + 2,
        0x2780,
    ):
        raise ValueError("Unexpected Settings Menu 0x278D Repeat template row")

    jr_row = bytearray(template)
    for off, val in ((16, 0), (20, 0x61D4), (24, 0x61D4), (32, 0x61D4)):
        struct.pack_into("<I", jr_row, off, val)
    insert_at = sc_idxs[0] + 1
    new_rows = rows[:insert_at] + [bytes(jr_row)] + rows[insert_at:]
    composer.put("Menu", 0x278D, struct.pack("<I", len(new_rows)) + b"".join(new_rows))

    for key, text in (
        (0x61D4, b"Jack Mode\x00"),
        (0x61D5, b"Pause\x00"),
        (0x61D6, b"Resume\x00"),
    ):
        composer.put("Str ", key, text, require_new=True)

    info = {
        "feature": "jack_resume",
        "menu": "0x278D",
        "row_index": insert_at,
        "menu_rows": len(new_rows),
        "str_ids": ["0x61D4", "0x61D5", "0x61D6"],
    }
    composer.change_log.append(info)
    return info


def mutate_np_spoken_meta_resources(composer: PixoResourceComposer) -> dict:
    """Emit MAIN Str 0x61C8..0x61CE for np_spoken_meta (zero View/Menu/TCmd mutations)."""
    for k in range(0x61C8, 0x61D0):
        for tag in composer.headers:
            if composer.has_key(tag, k):
                raise ValueError(f"np_spoken_meta key {tag} 0x{k:04X} already allocated")
        for code in composer.locales:
            if composer.has_locale_str(code, k):
                raise ValueError(f"np_spoken_meta locale {code!r} Str 0x{k:04X} already allocated")

    entries = (
        (0x61C8, b"%M %D, %Y\x00"),
        (0x61C9, b"Ch. %u of %u\x00"),
        (0x61CA, b"Ch. %u/%u\x00"),
        (0x61CB, b"Part %u of %u\x00"),
        (0x61CC, b"Chapter %u of %u\x00"),
        (0x61CD, b"Disc %u of %u\x00"),
        (0x61CE, b"Pt. %u/%u\x00"),
    )
    for key, blob in entries:
        composer.put("Str ", key, blob, require_new=True)

    info = {
        "feature": "np_spoken_meta",
        "str_ids": [f"0x{key:04X}" for key, _ in entries],
    }
    composer.change_log.append(info)
    return info


def mutate_hw_tone_resources(composer: PixoResourceComposer) -> dict:
    """Replace Settings -> EQ (Menu 0x278D[9]) in-place with unified scrollable 6-row Hardware EQ submenu
    (0x61E0..0x61EE) and nested scrollable 9-row Preset radio submenu (0x6202..0x620E + BMap 0x6205)."""
    for k in (*range(0x61E0, 0x61EF), *range(0x6202, 0x620F)):
        for tag in composer.headers:
            if composer.has_key(tag, k):
                raise ValueError(f"hw_tone key {tag} 0x{k:04X} already allocated")
        for code in composer.locales:
            if composer.has_locale_str(code, k):
                raise ValueError(f"hw_tone locale {code!r} Str 0x{k:04X} already allocated")

    # 0. BMap 0x6205: 12x9 1bpp auto-inverting checkmark cloned from BMap 0x25AD header
    b25ad = composer.get("BMap", 0x25AD)
    if len(b25ad) != 64 or struct.unpack_from("<4I2H2I", b25ad, 0) != (0, 0, 9, 12, 4, 1, 0, 36):
        raise ValueError("Unexpected stock BMap 0x25AD header for EQ Presets checkmark")
    check_rows = (0x000, 0x006, 0x00E, 0x01C, 0x638, 0x770, 0x3E0, 0x1C0, 0x080)
    b6205 = b25ad[:28] + b"".join(struct.pack(">HH", r << 4, 0) for r in check_rows)
    composer.put("BMap", 0x6205, b6205, require_new=True)

    # 1. Root View 0x250D + View 0x61E1/0x61EB/0x61E0 (scrollable Hardware EQ) + View 0x6203/0x6204/0x6202 (scrollable Presets)
    _append_root_view_row(composer, 0x2790, 0x61E1)
    root_rows = _append_root_view_row(composer, 0x2790, 0x6203)
    _add_menu_screen_views(composer, 0x61E1, 0x61EB, 0x61E0)
    _add_menu_screen_views(composer, 0x6203, 0x6204, 0x6202)

    v278d = composer.get("View", 0x278D)
    v278d_recs = pixo_records(v278d)
    if (
        len(v278d) != 84
        or len(v278d_recs) != 1
        or word(v278d_recs[0], 4) != 0x1780
        or word(v278d_recs[0], 12) != 0xFF1E
    ):
        raise ValueError("Unexpected stock View 0x278D layout for hw_tone")
    composer.put("View", 0x61E0, v278d, require_new=True)
    composer.put("View", 0x6202, v278d, require_new=True)

    # 2. TCmd 0x2380: dynamically allocate tone_open/tone_screen + eqp_open/eqp_screen after max_atom (>= 2287)
    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, orig_funcs = tcmd_parse(tcmd_blob)
    tone_base = max(max_atom, 2287)
    tone_open, tone_screen, eqp_open, eqp_screen = tone_base, tone_base + 1, tone_base + 2, tone_base + 3
    composer.meta["hw_tone_atoms"] = (tone_open, tone_screen)
    composer.meta["eq_presets_atoms"] = (eqp_open, eqp_screen)

    opening = (
        tcmd_call(1751, tcmd_int(0x80), tcmd_int(0x27BE))
        + tcmd_method(0x74, tcmd_sym(tone_screen), owner=0x8A9)
        + tcmd_call(1802)
        + b"\x43\x05"
    )
    screen = (
        tcmd_call(1751, tcmd_int(0x80), tcmd_int(0x27BE))
        + tcmd_call(1744)
        + tcmd_method(0x88, tcmd_int(0x261D), owner=0x8AA)
        + tcmd_call(1718, tcmd_int(0x61E1))
        + tcmd_method(0x89, tcmd_int(0x261F), owner=0x8AA)
        + b"\x43\x05"
    )
    eqp_opening = (
        tcmd_call(1751, tcmd_int(0x80), tcmd_int(0x6202))
        + tcmd_method(0x74, tcmd_sym(eqp_screen), owner=0x8A9)
        + tcmd_call(1802)
        + b"\x43\x05"
    )
    eqp_screen_code = (
        tcmd_call(1751, tcmd_int(0x80), tcmd_int(0x6202))
        + tcmd_call(1744)
        + tcmd_method(0x88, tcmd_int(0x261D), owner=0x8AA)
        + tcmd_call(1718, tcmd_int(0x6203))
        + tcmd_method(0x89, tcmd_int(0x261F), owner=0x8AA)
        + b"\x43\x05"
    )
    added = [
        (tone_open, 1, 0, 4, opening),
        (tone_screen, 1, 0, 4, screen),
        (eqp_open, 1, 0, 4, eqp_opening),
        (eqp_screen, 1, 0, 4, eqp_screen_code),
    ]
    composer.put(
        "TCmd",
        0x2380,
        tcmd_serialize(
            tcmd_blob,
            eqp_screen + 1,
            head,
            explicit_ids + (tone_open, tone_screen, eqp_open, eqp_screen),
            footer,
            list(orig_funcs) + added,
        ),
    )

    # 3. Mutate Settings Menu 0x278D Row 'EQ' in-place (single unified EQ row),
    #    build 6-row scrollable Menu 0x61E0 (Row 0 Preset -> Menu 0x6202) and 9-row scrollable radio Menu 0x6202.
    rows = pixo_records(composer.get("Menu", 0x278D))
    eq_idxs = [
        i for i, r in enumerate(rows)
        if len(r) == 40 and word(r, 24) == 0x27BD and word(r, 32) == 0x27BE
    ]
    repeat_matches = [r for r in rows if len(r) == 40 and word(r, 24) == 0x27B9]
    if len(eq_idxs) != 1 or len(repeat_matches) != 1:
        raise ValueError(
            f"Unexpected Settings Menu 0x278D layout for hw_tone (eq={eq_idxs}, repeat={len(repeat_matches)})"
        )
    eq_idx = eq_idxs[0]
    eq_row = bytearray(rows[eq_idx])
    if (word(eq_row, 4), word(eq_row, 8), word(eq_row, 12), word(eq_row, 20), word(eq_row, 28)) != (
        0x26,
        0x1B42,
        2023 * 4 + 2,
        0x030D27BE,
        0x2780,
    ):
        raise ValueError("Unexpected Settings Menu 0x278D EQ template row")
    struct.pack_into("<I", eq_row, 12, tone_open * 4 + 2)
    struct.pack_into("<I", eq_row, 24, 0x61E0)
    new_278d = list(rows)
    new_278d[eq_idx] = bytes(eq_row)
    composer.put("Menu", 0x278D, struct.pack("<I", len(new_278d)) + b"".join(new_278d))

    template = repeat_matches[0]
    if (word(template, 4), word(template, 8), word(template, 12), word(template, 28)) != (
        0x26,
        0x1B42,
        2007 * 4 + 2,
        0x2780,
    ):
        raise ValueError("Unexpected Settings Menu 0x278D Repeat template row")

    preset_row = bytearray(template)
    for off, val in ((12, eqp_open * 4 + 2), (16, 0), (20, 0x61ED), (24, 0x6202), (32, 0x6202)):
        struct.pack_into("<I", preset_row, off, val)
    sub_rows = [bytes(preset_row)]
    for key in (0x61E1, 0x61E2, 0x61E3, 0x61E4):
        row = bytearray(template)
        for off, val in ((16, 0), (20, key), (24, key), (32, key)):
            struct.pack_into("<I", row, off, val)
        sub_rows.append(bytes(row))
    rst_row = bytearray(template)
    for off, val in ((4, 0x20), (16, 0), (20, 0x61E5), (24, 0x61E5), (32, 0x61E5)):
        struct.pack_into("<I", rst_row, off, val)
    sub_rows.append(bytes(rst_row))
    composer.put("Menu", 0x61E0, struct.pack("<I", len(sub_rows)) + b"".join(sub_rows), require_new=True)

    preset_sids = (0x27E4, 0x2851, 0x2841, 0x284A, 0x2844, 0x2847, 0x2842, 0x2856, 0x2854)
    eqp_rows = []
    for idx, sid in enumerate(preset_sids):
        prop = 0x6206 + idx
        row = bytearray(template)
        for off, val in ((16, 0), (20, sid), (24, prop), (32, prop)):
            struct.pack_into("<I", row, off, val)
        eqp_rows.append(bytes(row))
    composer.put("Menu", 0x6202, struct.pack("<I", len(eqp_rows)) + b"".join(eqp_rows), require_new=True)

    # 4. MAIN Str resources 0x61E1..0x61EA + 0x61EC..0x61EE + 0x6202
    entries = (
        (0x61E1, b"Bass\x00"),
        (0x61E2, b"Treble\x00"),
        (0x61E3, b"Mode\x00"),
        (0x61E4, b"Treble Freq\x00"),
        (0x61E5, b"Reset Flat (0 dB)\x00"),
        (0x61E6, b"Adaptive\x00"),
        (0x61E7, b"130 Hz\x00"),
        (0x61E8, b"200 Hz\x00"),
        (0x61E9, b"8 kHz\x00"),
        (0x61EA, b"4 kHz\x00"),
        (0x61EC, b"Custom\x00"),
        (0x61ED, b"Preset\x00"),
        (0x61EE, b"10 kHz\x00"),
        (0x6202, b"Presets\x00"),
    )
    for key, blob in entries:
        composer.put("Str ", key, blob, require_new=True)

    info = {
        "feature": "hw_tone",
        "root_view_rows": root_rows,
        "views": ["0x61E0", "0x61E1", "0x61EB", "0x6202", "0x6203", "0x6204"],
        "menus": ["0x278D", "0x61E0", "0x6202"],
        "bmaps": ["0x6205"],
        "menu_278d_row_index": eq_idx,
        "menu_278d_rows": len(new_278d),
        "menu_61e0_rows": len(sub_rows),
        "menu_6202_rows": len(eqp_rows),
        "tcmd_atoms": [tone_open, tone_screen, eqp_open, eqp_screen],
        "str_ids": [f"0x{key:04X}" for key, _ in entries],
    }
    composer.change_log.append(info)
    return info


def mutate_artist_chrono_resources(composer: PixoResourceComposer) -> dict:
    """Insert Str 0x61F0..0x61F2, 0x61FC, 0x6200 ('Artist Albums' & 'Album Sort') into Settings Menu 0x278D before Backlight Timer."""
    for k in (0x61F0, 0x61F1, 0x61F2, 0x61FC, 0x6200):
        for tag in composer.headers:
            if composer.has_key(tag, k):
                raise ValueError(f"artist_chrono key {tag} 0x{k:04X} already allocated")
        for code in composer.locales:
            if composer.has_locale_str(code, k):
                raise ValueError(f"artist_chrono locale {code!r} Str 0x{k:04X} already allocated")

    rows = pixo_records(composer.get("Menu", 0x278D))
    bl_idxs = [
        i
        for i, r in enumerate(rows)
        if len(r) == 40 and word(r, 24) == 0x27A3 and word(r, 32) == 0x0000FFAB
    ]
    repeat_matches = [r for r in rows if len(r) == 40 and word(r, 24) == 0x27B9]
    if len(bl_idxs) != 1 or len(repeat_matches) != 1:
        raise ValueError(
            f"Unexpected Settings Menu 0x278D layout for artist_chrono (backlight={bl_idxs}, repeat={len(repeat_matches)})"
        )
    template = repeat_matches[0]
    if (word(template, 4), word(template, 8), word(template, 12), word(template, 28)) != (
        0x26,
        0x1B42,
        2007 * 4 + 2,
        0x2780,
    ):
        raise ValueError("Unexpected Settings Menu 0x278D Repeat template row")

    ac_row = bytearray(template)
    for off, val in ((16, 0), (20, 0x61F0), (24, 0x61F0), (32, 0x61F0)):
        struct.pack_into("<I", ac_row, off, val)
    al_row = bytearray(template)
    for off, val in ((16, 0), (20, 0x6200), (24, 0x6200), (32, 0x6200)):
        struct.pack_into("<I", al_row, off, val)
    insert_at = bl_idxs[0]
    new_rows = rows[:insert_at] + [bytes(ac_row), bytes(al_row)] + rows[insert_at:]
    composer.put("Menu", 0x278D, struct.pack("<I", len(new_rows)) + b"".join(new_rows))

    entries = (
        (0x61F0, b"Artist Albums\x00"),
        (0x61F1, b"Title\x00"),
        (0x61F2, b"Year+\x00"),
        (0x61FC, b"Year-\x00"),
        (0x6200, b"Album Sort\x00"),
    )
    for key, blob in entries:
        composer.put("Str ", key, blob, require_new=True)

    info = {
        "feature": "artist_chrono",
        "menu": "0x278D",
        "row_index": insert_at,
        "menu_rows": len(new_rows),
        "str_ids": [f"0x{key:04X}" for key, _ in entries],
    }
    composer.change_log.append(info)
    return info


def mutate_browse_backstack_resources(composer: PixoResourceComposer) -> dict:
    """Switch Browse unwind calls to modal-only pop 1720(sym(1712)) and add 3-row Album sheet 0x61AD..0x61AE."""
    if "np_atoms" not in composer.meta:
        raise ValueError("browse_backstack requires np_actions resource state (np_atoms)")
    _, _, np_album, np_artist, np_parents = composer.meta["np_atoms"]

    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, orig_funcs = tcmd_parse(tcmd_blob)
    old_np_unwind = tcmd_call(1720, tcmd_sym(np_parents))
    new_unwind = tcmd_call(1720, tcmd_sym(1712))

    enabled = set(composer.meta.get("enabled_features", ()))
    has_ba = "browse_actions" in enabled

    bb_album_screen = None
    ba_unwind_music = ba_browse_album = ba_browse_artist = None
    qa_album_screen = None
    root_rows = None

    if has_ba:
        for k in range(0x61AD, 0x61B0):
            for tag in composer.headers:
                if composer.has_key(tag, k):
                    raise ValueError(f"browse_backstack key {tag} 0x{k:04X} already allocated")
            for code in composer.locales:
                if composer.has_locale_str(code, k):
                    raise ValueError(f"browse_backstack locale {code!r} Str 0x{k:04X} already allocated")
        if "queue_actions_atoms" not in composer.meta or "browse_actions_atoms" not in composer.meta:
            raise ValueError("browse_backstack with browse_actions requires queue_actions_atoms and browse_actions_atoms")
        if "qa_stock_all_otg" not in composer.meta:
            raise ValueError("Missing qa_stock_all_otg in composer.meta")

        qa_album_screen, _ = composer.meta["queue_actions_atoms"]
        _, ba_unwind_music, ba_browse_album, ba_browse_artist = composer.meta["browse_actions_atoms"]
        stock_all_otg = composer.meta["qa_stock_all_otg"]

        root_rows = _append_root_view_row(composer, 0x2790, 0x61AE)
        v261a = bytearray(composer.get("View", 0x261A))
        if (
            len(v261a) != 96
            or word(v261a, 0) != 1
            or word(v261a, 8) != 0x1800
            or struct.unpack_from("<3I", v261a, 32) != (0, 0x80000002, 1)
        ):
            raise ValueError("Unexpected stock View 0x261A layout for browse_backstack")
        struct.pack_into("<II", v261a, 16, 0x61AD, 0xFFFFFFFF)
        composer.put("View", 0x61AE, bytes(v261a), require_new=True)

        v278d = composer.get("View", 0x278D)
        v278d_recs = pixo_records(v278d)
        if (
            len(v278d) != 84
            or len(v278d_recs) != 1
            or word(v278d_recs[0], 4) != 0x1780
            or word(v278d_recs[0], 12) != 0xFF1E
        ):
            raise ValueError("Unexpected stock View 0x278D layout for browse_backstack")
        composer.put("View", 0x61AD, v278d, require_new=True)

        m61a2_rows = pixo_records(composer.get("Menu", 0x61A2))
        if len(m61a2_rows) != 4:
            raise ValueError(f"Expected 4-row Menu 0x61A2 for browse_backstack, found {len(m61a2_rows)}")
        m61ad_rows = [m61a2_rows[0], m61a2_rows[1], m61a2_rows[3]]
        composer.put("Menu", 0x61AD, struct.pack("<I", 3) + b"".join(m61ad_rows), require_new=True)

        bb_album_screen = max(max_atom, 2287)
        composer.meta["browse_backstack_album_screen"] = bb_album_screen

        finish = b"\x43\x05"
        title = lambda key: tcmd_call(1751, tcmd_int(0x80), tcmd_int(key))
        sel_ee = lambda arg, keep=False: tcmd_method(0xEE, arg, owner=0x8B9, keep=keep)
        cond_ge0 = tcmd_op(0x56, 0) + b"\x3e\x17"
        cond_eq0 = tcmd_op(0x56, 0) + b"\x3e\x12"
        read_selected_row = (
            tcmd_method(0xA8, owner=0x8AA, keep=True) + tcmd_op(0x57, 0) + b"\x51"
        )
        bind_release_noop = tcmd_method(0x68, tcmd_int(3), tcmd_int(0x6F), tcmd_sym(1740), owner=0x8A9)
        encoded = tcmd_int(-19) + tcmd_op(0x56, 0) + tcmd_int(2) + b"\x18\x1c"
        push_qa = tcmd_method(0x74, tcmd_sym(qa_album_screen), owner=0x8A9)
        push_bb = (
            tcmd_method(0x74, tcmd_sym(bb_album_screen), owner=0x8A9)
            + tcmd_op(0x06, 3 + len(push_qa))
        )
        branch_bb_qa = (
            tcmd_op(0x56, 1)
            + tcmd_int(2)
            + b"\x12"
            + tcmd_op(0x07, 3 + len(push_bb))
            + push_bb
            + push_qa
        )
        open_seq = title(0x6190) + branch_bb_qa + tcmd_call(1802)
        b3 = (
            sel_ee(encoded, keep=True)
            + tcmd_op(0x57, 1)
            + b"\x51"
            + tcmd_op(0x56, 1)
            + tcmd_op(0x07, 3 + len(open_seq))
            + open_seq
        )
        then_all = stock_all_otg + tcmd_op(0x06, 3 + len(b3))
        if_all_else_album = cond_eq0 + tcmd_op(0x07, 3 + len(then_all)) + then_all + b3
        inner_ge0 = (
            read_selected_row
            + cond_ge0
            + tcmd_op(0x07, 3 + len(if_all_else_album))
            + if_all_else_album
        )
        new_1946 = (
            tcmd_method(0x11D, owner=0x8B9, keep=True)
            + tcmd_op(0x07, 3 + len(inner_ge0))
            + inner_ge0
            + bind_release_noop
            + finish
        )

    old_ba_unwind = tcmd_call(1720, tcmd_sym(ba_unwind_music)) if ba_unwind_music is not None else b""
    updated_funcs: list[tuple[int, int, int, int, bytes]] = []
    rewritten: set[int] = set()
    for atom, argc, local, stack, code in orig_funcs:
        if atom in (np_album, np_artist):
            if code.count(old_np_unwind) != 1:
                raise ValueError(f"Expected 1 unwind call in np atom {atom}, got {code.count(old_np_unwind)}")
            code = code.replace(old_np_unwind, new_unwind, 1)
            rewritten.add(atom)
        elif has_ba and atom in (ba_browse_album, ba_browse_artist):
            if code.count(old_ba_unwind) != 1:
                raise ValueError(f"Expected 1 unwind call in ba atom {atom}, got {code.count(old_ba_unwind)}")
            code = code.replace(old_ba_unwind, new_unwind, 1)
            rewritten.add(atom)
        elif has_ba and atom == 1946:
            if (argc, local, stack) != (1, 2, 6):
                raise ValueError(f"Unexpected queue_actions Atom 1946 header {(argc, local, stack)}")
            argc, local, stack, code = 1, 2, 6, new_1946
            rewritten.add(atom)
        updated_funcs.append((atom, argc, local, stack, code))

    expected_rewrites = {np_album, np_artist} | ({ba_browse_album, ba_browse_artist, 1946} if has_ba else set())
    if rewritten != expected_rewrites:
        raise ValueError(f"browse_backstack TCmd rewrite mismatch: {sorted(rewritten)} != {sorted(expected_rewrites)}")

    added = []
    new_max_atom = max_atom
    new_explicit = explicit_ids
    if has_ba:
        assert bb_album_screen is not None
        added.append((bb_album_screen, 1, 0, 6, _np_screen_bytecode(0x61AE, call_atom=False)))
        new_max_atom = bb_album_screen + 1
        new_explicit = explicit_ids + (bb_album_screen,)

    composer.put(
        "TCmd",
        0x2380,
        tcmd_serialize(tcmd_blob, new_max_atom, head, new_explicit, footer, updated_funcs + added),
    )

    info = {
        "feature": "browse_backstack",
        "tcmd_rewrites": sorted(rewritten),
        "tcmd_atoms": [bb_album_screen] if bb_album_screen is not None else [],
        "views": ["0x61AD", "0x61AE"] if has_ba else [],
        "menus": ["0x61AD"] if has_ba else [],
        "root_view_rows": root_rows,
    }
    composer.change_log.append(info)
    return info


def mutate_up_next_resources(composer: PixoResourceComposer) -> dict:
    """Compose Live Playing Queue ListView + subtitle strip & 4/2-row Queue Options sheets (0x61F3..0x61FB, 0x61FD..0x61FE)."""
    for k in (*range(0x61F3, 0x61FC), 0x61FD, 0x61FE):
        for tag in composer.headers:
            if composer.has_key(tag, k):
                raise ValueError(f"up_next key {tag} 0x{k:04X} already allocated")
        for code in composer.locales:
            if composer.has_locale_str(code, k):
                raise ValueError(f"up_next locale {code!r} Str 0x{k:04X} already allocated")

    if not composer.has_key("View", 0x6199):
        raise ValueError("up_next requires play_next View 0x6199 marquee row")
    if not composer.has_key("Menu", 0x6102):
        raise ValueError("up_next requires np_actions Menu 0x6102")

    # 1. Register screen roots in View 0x250D (0x61F3 from 0x260E, 0x61F8 & 0x61FA from 0x261A)
    _append_root_view_row(composer, 0x260E, 0x61F3)
    _append_root_view_row(composer, 0x261A, 0x61F8)
    root_rows = _append_root_view_row(composer, 0x261A, 0x61FA)

    # 2. Virtual ListView screen hierarchy 0x61F3 -> 0x61F4 -> 0x61F5 -> (0x61F6 / 0x61F7)
    v260e = bytearray(composer.get("View", 0x260E))
    v260e_recs = pixo_records(bytes(v260e))
    if (
        len(v260e) != 184
        or len(v260e_recs) != 2
        or len(v260e_recs[0]) != 100
        or len(v260e_recs[1]) != 80
        or (word(v260e, 96), word(v260e, 116), word(v260e, 124)) != (
            0xFFFFFF4E,
            0x0000FF4E,
            0xFFFFFF4E,
        )
    ):
        raise ValueError("Unexpected stock View 0x260E layout for up_next")
    sub_rec = struct.pack(
        "<22I",
        84, 0x1580, 0x53747220, 0x61FE, 0x3300, 0, 0x01000800,
        0, 0x80000002, 0,
        0, 0x80000002, 0,
        0, 0x80000008, 18,
        0, 0x80000002, 0,
        0x25550000, 0, 4,
    )
    box_rec = struct.pack(
        "<19I",
        72, 0x1080, 0x4E6F6E65, 0, 0xFFFFFFFF, 0, 0x8800,
        0, 0x300, 0,
        0, 0x80000002, 0,
        0, 0x80000008, 1,
        0, 0x80000002, 0,
    )
    sb_rec = bytearray(v260e_recs[0])
    struct.pack_into("<3I", sb_rec, 28, 0, 0x300, 0)
    struct.pack_into("<I", sb_rec, 92, 0x000061F4)
    vp_rec = bytearray(v260e_recs[1])
    struct.pack_into("<I", vp_rec, 12, 0x000061F4)
    struct.pack_into("<I", vp_rec, 20, 0x000061F4)
    struct.pack_into("<3I", vp_rec, 28, 0, 0x100, 0)
    composer.put(
        "View",
        0x61F3,
        struct.pack("<I", 4) + sub_rec + box_rec + bytes(sb_rec) + bytes(vp_rec),
        require_new=True,
    )

    vff4e = bytearray(composer.get("View", 0xFFFFFF4E))
    if (
        len(vff4e) != 96
        or word(vff4e, 0) != 1
        or word(vff4e, 8) != 0x1700
        or word(vff4e, 16) != 0x3301
        or word(vff4e, 20) != 0x3300
    ):
        raise ValueError("Unexpected stock View 0xFFFFFF4E layout for up_next")
    struct.pack_into("<I", vff4e, 16, 0x000061F5)
    composer.put("View", 0x61F4, bytes(vff4e), require_new=True)

    s3301_off, s3301_sz = composer.orig_entries["View"][0x3301]
    stock_v3301 = composer.base_osos[s3301_off : s3301_off + s3301_sz]
    v3301_recs = pixo_records(stock_v3301)
    if (
        len(stock_v3301) != 84
        or len(v3301_recs) != 1
        or len(v3301_recs[0]) != 80
        or word(v3301_recs[0], 4) != 0x1780
        or word(v3301_recs[0], 12) != 0xFF4D
    ):
        raise ValueError("Unexpected stock View 0x3301 layout for up_next")
    rec_norm = bytearray(v3301_recs[0])
    struct.pack_into("<I", rec_norm, 12, 0x000061F6)
    rec_sel = bytearray(v3301_recs[0])
    struct.pack_into("<I", rec_sel, 12, 0x000061F7)
    composer.put(
        "View",
        0x61F5,
        struct.pack("<I", 2) + bytes(rec_norm) + bytes(rec_sel),
        require_new=True,
    )

    vff4d = composer.get("View", 0xFFFFFF4D)
    vff4d_recs = pixo_records(vff4d)
    if (
        len(vff4d) != 168
        or len(vff4d_recs) != 2
        or len(vff4d_recs[0]) != 76
        or word(vff4d_recs[0], 4) != 0x1280
        or word(vff4d_recs[0], 8) != 0x424D6170
        or word(vff4d_recs[0], 12) != 0x3368
        or len(vff4d_recs[1]) != 88
        or word(vff4d_recs[1], 4) != 0x1580
        or word(vff4d_recs[1], 8) != 0x53747220
        or word(vff4d_recs[1], 12) != 0x3367
    ):
        raise ValueError("Unexpected stock View 0xFFFFFF4D layout for up_next")
    icon_rec = bytearray(vff4d_recs[0])
    struct.pack_into("<I", icon_rec, 12, 0x000061F7)
    title_norm = bytearray(vff4d_recs[1])
    struct.pack_into("<I", title_norm, 12, 0x000061F6)
    composer.put(
        "View",
        0x61F6,
        struct.pack("<I", 2) + bytes(icon_rec) + bytes(title_norm),
        require_new=True,
    )

    title_sel = bytearray(title_norm)
    struct.pack_into("<II", title_sel, 0, 0x64, 0x3180)
    title_sel.extend(struct.pack("<4I", 140, 1250, 8, 25))
    composer.put(
        "View",
        0x61F7,
        struct.pack("<I", 2) + bytes(icon_rec) + bytes(title_sel),
        require_new=True,
    )

    # 3. 3-row (0x61F8/0x61F9) and 1-row (0x61FA/0x61FB) Queue Options sheets reusing View 0x6199 marquee
    v261a = composer.get("View", 0x261A)
    if (
        len(v261a) != 96
        or word(v261a, 0) != 1
        or word(v261a, 8) != 0x1800
        or struct.unpack_from("<3I", v261a, 32) != (0, 0x80000002, 1)
    ):
        raise ValueError("Unexpected stock View 0x261A layout for up_next")
    v278d = composer.get("View", 0x278D)
    v278d_recs = pixo_records(v278d)
    if (
        len(v278d) != 84
        or len(v278d_recs) != 1
        or len(v278d_recs[0]) != 80
        or word(v278d_recs[0], 4) != 0x1780
        or word(v278d_recs[0], 12) != 0xFF1E
    ):
        raise ValueError("Unexpected stock View 0x278D layout for up_next")
    sel_6199 = bytearray(v278d_recs[0])
    struct.pack_into("<I", sel_6199, 12, 0x00006199)
    list_2child_6199 = struct.pack("<I", 2) + v278d_recs[0] + bytes(sel_6199)
    for cont_id, list_id in ((0x61F8, 0x61F9), (0x61FA, 0x61FB)):
        cont = bytearray(v261a)
        struct.pack_into("<II", cont, 16, list_id, 0xFFFFFFFF)
        composer.put("View", cont_id, bytes(cont), require_new=True)
        composer.put("View", list_id, list_2child_6199, require_new=True)

    # 4. TCmd 0x2380: append 12 explicit atoms (un_open..un_leave)
    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, orig_funcs = tcmd_parse(tcmd_blob)
    base = max(max_atom, 2287)
    (
        un_open,
        un_screen,
        un_click,
        un_hold,
        un_modal3,
        un_modal1,
        un_exec,
        un_move_next,
        un_remove,
        un_clear_upcoming,
        un_save_otg,
        un_leave,
    ) = range(base, base + 12)
    composer.meta["up_next_atoms"] = (
        un_open,
        un_screen,
        un_click,
        un_hold,
        un_modal3,
        un_modal1,
        un_exec,
        un_move_next,
        un_remove,
        un_clear_upcoming,
        un_save_otg,
        un_leave,
    )

    finish = b"\x43\x05"
    title = lambda key: tcmd_call(1751, tcmd_int(0x80), tcmd_int(key))
    sel_ee = lambda arg, keep=False: tcmd_method(0xEE, arg, owner=0x8B9, keep=keep)

    err_unavail = title(0x619A) + finish
    open_ok = (
        tcmd_call(1720, tcmd_sym(1712))
        + title(0x61F3)
        + tcmd_method(0x74, tcmd_sym(un_screen), owner=0x8A9)
        + tcmd_method(0x78, tcmd_sym(un_leave), owner=0x8A9)
        + finish
    )
    open_code = sel_ee(tcmd_int(-9), keep=True) + tcmd_op(0x07, 3 + len(open_ok)) + open_ok + err_unavail

    screen_code = (
        tcmd_call(1802)
        + tcmd_method(0x88, tcmd_int(0x261D), owner=0x8AA)
        + tcmd_call(1737, tcmd_sym(1712))
        + tcmd_call(1739, tcmd_sym(un_click))
        + tcmd_method(0x68, tcmd_int(2), tcmd_int(0x6F), tcmd_sym(un_hold), owner=0x8A9)
        + tcmd_call(1718, tcmd_int(0x61F3))
        + sel_ee(tcmd_int(-10))
        + finish
    )

    click_pop = tcmd_call(1712, b"\x42")
    click_code = sel_ee(tcmd_int(-11), keep=True) + tcmd_op(0x07, 3 + len(click_pop)) + click_pop + finish

    bind_release_noop = tcmd_method(0x68, tcmd_int(3), tcmd_int(0x6F), tcmd_sym(1740), owner=0x8A9)
    case2_body = (
        title(0x61F4)
        + tcmd_method(0x74, tcmd_sym(un_modal1), owner=0x8A9)
        + tcmd_call(1802)
    )
    case2 = tcmd_op(0x56, 0) + tcmd_int(2) + b"\x12" + tcmd_op(0x07, 3 + len(case2_body)) + case2_body
    case1_body = (
        title(0x61F4)
        + tcmd_method(0x74, tcmd_sym(un_modal3), owner=0x8A9)
        + tcmd_call(1802)
        + tcmd_op(0x06, 3 + len(case2))
    )
    case1 = tcmd_op(0x56, 0) + tcmd_int(1) + b"\x12" + tcmd_op(0x07, 3 + len(case1_body)) + case1_body
    hold_code = (
        sel_ee(tcmd_int(-12), keep=True)
        + tcmd_op(0x57, 0)
        + b"\x51"
        + case1
        + case2
        + bind_release_noop
        + finish
    )

    def _modal_screen_code(view_id: int) -> bytes:
        return (
            tcmd_call(1744)
            + tcmd_call(1802)
            + tcmd_method(0x88, tcmd_int(0x261D), owner=0x8AA)
            + tcmd_call(1718, tcmd_int(view_id))
            + finish
        )

    ok_pop = tcmd_call(1712, b"\x42") + finish
    exec_code = (
        sel_ee(tcmd_op(0x54, 0), keep=True)
        + tcmd_op(0x07, 3 + len(ok_pop))
        + ok_pop
        + err_unavail
    )

    un_op_save_otg_expr = tcmd_int(0x5000) + tcmd_int(12) + b'\x18"' + tcmd_int(-1) + b"\x1c"
    un_op_leave_expr = tcmd_int(0x5000) + tcmd_int(12) + b'\x18"' + tcmd_int(-2) + b"\x1c"
    leave_code = sel_ee(un_op_leave_expr) + tcmd_call(1802) + finish
    added = [
        (un_open, 1, 0, 6, open_code),
        (un_screen, 1, 0, 6, screen_code),
        (un_click, 1, 0, 6, click_code),
        (un_hold, 1, 1, 6, hold_code),
        (un_modal3, 1, 0, 6, _modal_screen_code(0x61F8)),
        (un_modal1, 1, 0, 6, _modal_screen_code(0x61FA)),
        (un_exec, 1, 0, 6, exec_code),
        (un_move_next, 1, 0, 6, tcmd_call(un_exec, tcmd_int(-13)) + finish),
        (un_remove, 1, 0, 6, tcmd_call(un_exec, tcmd_int(-14)) + finish),
        (un_clear_upcoming, 1, 0, 6, tcmd_call(un_exec, tcmd_int(-15)) + finish),
        (un_save_otg, 1, 0, 6, tcmd_call(un_exec, un_op_save_otg_expr) + finish),
        (un_leave, 1, 0, 6, leave_code),
    ]
    new_explicit = explicit_ids + tuple(range(base, base + 12))
    new_tcmd = tcmd_serialize(
        tcmd_blob,
        un_leave + 1,
        head,
        new_explicit,
        footer,
        list(orig_funcs) + added,
    )
    validate_tcmd_profile(composer.base_osos, new_tcmd, target=composer.target)
    composer.put("TCmd", 0x2380, new_tcmd)

    # 5. Menu 0x61F9 (4 rows) & Menu 0x61FB (2 rows), plus splice 0x61F3 into NP Hold-Center menus
    music_rows = pixo_records(composer.get("Menu", 0x25EE))
    if not music_rows:
        raise ValueError("Empty stock Menu 0x25EE")
    m61f9_rows = [
        _make_action_row(music_rows[0], un_move_next, 0x61F5),
        _make_action_row(music_rows[0], un_remove, 0x61F6),
        _make_action_row(music_rows[0], un_clear_upcoming, 0x61F7),
        _make_action_row(music_rows[0], un_save_otg, 0x61FD),
    ]
    m61fb_rows = [
        _make_action_row(music_rows[0], un_clear_upcoming, 0x61F7),
        _make_action_row(music_rows[0], un_save_otg, 0x61FD),
    ]
    composer.put("Menu", 0x61F9, struct.pack("<I", 4) + b"".join(m61f9_rows), require_new=True)
    composer.put("Menu", 0x61FB, struct.pack("<I", 2) + b"".join(m61fb_rows), require_new=True)

    pq_row = _make_action_row(music_rows[0], un_open, 0x61F3)
    updated_np_menus: dict[str, int] = {}
    for mid in (0x6102, 0x6109):
        if composer.has_key("Menu", mid):
            mrows = pixo_records(composer.get("Menu", mid))
            new_mrows = [pq_row] + mrows
            composer.put("Menu", mid, struct.pack("<I", len(new_mrows)) + b"".join(new_mrows))
            updated_np_menus[f"0x{mid:04X}"] = len(new_mrows)
    for mid in (0x6162, 0x6165):
        if composer.has_key("Menu", mid):
            mrows = pixo_records(composer.get("Menu", mid))
            new_mrows = [pq_row] + mrows
            composer.put("Menu", mid, struct.pack("<I", len(new_mrows)) + b"".join(new_mrows))
            updated_np_menus[f"0x{mid:04X}"] = len(new_mrows)

    # 6. MAIN Str entries 0x61F3..0x61F7, 0x61FD..0x61FE
    main_strs = (
        (0x61F3, b"Playing Queue\x00"),
        (0x61F4, b"Queue Options\x00"),
        (0x61F5, b"Move to Play Next\x00"),
        (0x61F6, b"Remove from Queue\x00"),
        (0x61F7, b"Clear Upcoming\x00"),
        (0x61FD, b"Save to On-The-Go\x00"),
        (0x61FE, b"left\x00"),
    )
    for key, blob in main_strs:
        composer.put("Str ", key, blob, require_new=True)

    info = {
        "feature": "up_next",
        "root_view_rows": root_rows,
        "views": [f"0x{k:04X}" for k in range(0x61F3, 0x61FC)],
        "menus": ["0x61F9", "0x61FB", *sorted(updated_np_menus)],
        "menu_counts": updated_np_menus,
        "str_ids": [f"0x{k:04X}" for k, _ in main_strs],
        "tcmd_atoms": [un_open, un_leave],
    }
    composer.change_log.append(info)
    return info


def mutate_iem_audio_resources(composer: PixoResourceComposer) -> dict:
    """Insert Audio Output submenu (0x6182..0x618B) into Settings Menu 0x278D after EQ."""
    for k in range(0x6182, 0x6190):
        for tag in composer.headers:
            if composer.has_key(tag, k):
                raise ValueError(f"iem_audio key {tag} 0x{k:04X} already allocated")
        for code in composer.locales:
            if composer.has_locale_str(code, k):
                raise ValueError(f"iem_audio locale {code!r} Str 0x{k:04X} already allocated")

    # 1. Root View 0x250D + View 0x6183 (screen container from View 0x261A) + View 0x6182 (list from View 0x278D)
    root_rows = _append_root_view_row(composer, 0x2790, 0x6183)
    v261a = bytearray(composer.get("View", 0x261A))
    if (
        len(v261a) != 96
        or word(v261a, 0) != 1
        or word(v261a, 8) != 0x1800
        or struct.unpack_from("<3I", v261a, 32) != (0, 0x80000002, 1)
    ):
        raise ValueError("Unexpected stock View 0x261A layout for iem_audio")
    struct.pack_into("<II", v261a, 16, 0x6182, 0xFFFFFFFF)
    composer.put("View", 0x6183, bytes(v261a), require_new=True)

    v278d = composer.get("View", 0x278D)
    v278d_recs = pixo_records(v278d)
    if (
        len(v278d) != 84
        or len(v278d_recs) != 1
        or word(v278d_recs[0], 4) != 0x1780
        or word(v278d_recs[0], 12) != 0xFF1E
    ):
        raise ValueError("Unexpected stock View 0x278D layout for iem_audio")
    composer.put("View", 0x6182, v278d, require_new=True)

    # 2. TCmd 0x2380: dynamically allocate iem_open / iem_screen after max_atom (>= 2287)
    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, orig_funcs = tcmd_parse(tcmd_blob)
    iem_base = max(max_atom, 2287)
    iem_open, iem_screen = iem_base, iem_base + 1
    composer.meta["iem_audio_atoms"] = (iem_open, iem_screen)

    opening = (
        tcmd_call(1751, tcmd_int(0x80), tcmd_int(0x6182))
        + tcmd_method(0x74, tcmd_sym(iem_screen), owner=0x8A9)
        + tcmd_call(1802)
        + b"\x43\x05"
    )
    screen = (
        tcmd_call(1744)
        + tcmd_method(0x88, tcmd_int(0x261D), owner=0x8AA)
        + tcmd_call(1718, tcmd_int(0x6183))
        + b"\x43\x05"
    )
    added = [
        (iem_open, 1, 0, 4, opening),
        (iem_screen, 1, 0, 4, screen),
    ]
    composer.put(
        "TCmd",
        0x2380,
        tcmd_serialize(
            tcmd_blob,
            iem_screen + 1,
            head,
            explicit_ids + (iem_open, iem_screen),
            footer,
            list(orig_funcs) + added,
        ),
    )

    # 3. Insert Audio Output chevron row in Settings Menu 0x278D right after EQ Presets (0x6202) or EQ (0x27BE)
    rows = pixo_records(composer.get("Menu", 0x278D))
    eqp_idxs = [i for i, r in enumerate(rows) if len(r) == 40 and word(r, 32) == 0x6202]
    eq_idxs = [i for i, r in enumerate(rows) if len(r) == 40 and word(r, 32) == 0x27BE]
    repeat_matches = [r for r in rows if len(r) == 40 and word(r, 24) == 0x27B9]
    if len(eqp_idxs) == 1:
        insert_at = eqp_idxs[0] + 1
    elif len(eqp_idxs) == 0 and len(eq_idxs) == 1:
        insert_at = eq_idxs[0] + 1
    else:
        raise ValueError(
            f"Unexpected Settings Menu 0x278D layout for iem_audio (eqp={eqp_idxs}, eq={eq_idxs})"
        )
    if len(repeat_matches) != 1:
        raise ValueError(
            f"Unexpected Settings Menu 0x278D layout for iem_audio (repeat={len(repeat_matches)})"
        )
    template = repeat_matches[0]
    if (word(template, 4), word(template, 8), word(template, 12), word(template, 28)) != (
        0x26,
        0x1B42,
        2007 * 4 + 2,
        0x2780,
    ):
        raise ValueError("Unexpected Settings Menu 0x278D Repeat template row")

    chev = bytearray(template)
    for off, val in ((12, iem_open * 4 + 2), (16, 0), (20, 0x6182), (24, 0x6182), (32, 0x6182)):
        struct.pack_into("<I", chev, off, val)
    new_278d = rows[:insert_at] + [bytes(chev)] + rows[insert_at:]
    composer.put("Menu", 0x278D, struct.pack("<I", len(new_278d)) + b"".join(new_278d))

    sub_rows = []
    for key in (0x6183, 0x6184, 0x6185):
        row = bytearray(template)
        for off, val in ((16, 0), (20, key), (24, key), (32, key)):
            struct.pack_into("<I", row, off, val)
        sub_rows.append(bytes(row))
    rst_row = bytearray(template)
    for off, val in ((4, 0x20), (16, 0), (20, 0x6186), (24, 0x6186), (32, 0x6186)):
        struct.pack_into("<I", rst_row, off, val)
    sub_rows.append(bytes(rst_row))
    composer.put("Menu", 0x6182, struct.pack("<I", len(sub_rows)) + b"".join(sub_rows), require_new=True)

    # 4. MAIN Str resources 0x6182..0x618B (0x618C..0x618F unallocated)
    entries = (
        (0x6182, b"Audio Output\x00"),
        (0x6183, b"IEM Curve\x00"),
        (0x6184, b"Mono Mix\x00"),
        (0x6185, b"Balance\x00"),
        (0x6186, b"Reset Default\x00"),
        (0x6187, b"Center\x00"),
        (0x6188, b"L\x00"),
        (0x6189, b"R\x00"),
        (0x618A, b"IEM\x00"),
        (0x618B, b"Mono\x00"),
    )
    for key, blob in entries:
        composer.put("Str ", key, blob, require_new=True)

    info = {
        "feature": "iem_audio",
        "root_view_rows": root_rows,
        "views": ["0x6182", "0x6183"],
        "menus": ["0x278D", "0x6182"],
        "menu_278d_row_index": insert_at,
        "menu_278d_rows": len(new_278d),
        "menu_6182_rows": len(sub_rows),
        "tcmd_atoms": [iem_open, iem_screen],
        "str_ids": [f"0x{key:04X}" for key, _ in entries],
    }
    composer.change_log.append(info)
    return info


def mutate_playlist_actions_resources(composer: PixoResourceComposer) -> dict:
    """Compose Music->Playlists Hold-Center Options action sheet (0x619B..0x619C) & Atom 1909."""
    for k in range(0x619B, 0x61A0):
        for tag in composer.headers:
            if composer.has_key(tag, k):
                raise ValueError(f"playlist_actions key {tag} 0x{k:04X} already allocated")
        for code in composer.locales:
            if composer.has_locale_str(code, k):
                raise ValueError(f"playlist_actions locale {code!r} Str 0x{k:04X} already allocated")
    if "play_next_atoms" not in composer.meta:
        raise ValueError("playlist_actions requires play_next resource state (play_next_atoms)")
    pn_screen = composer.meta["play_next_atoms"][0]

    # 1. Menu 0x619B (2 rows: Play Next, Play Last — omitting Add to On-The-Go for active OTG row)
    m6192_rows = pixo_records(composer.get("Menu", 0x6192))
    if len(m6192_rows) != 3:
        raise ValueError(f"Expected 3-row Menu 0x6192 for playlist_actions, found {len(m6192_rows)}")
    composer.put("Menu", 0x619B, struct.pack("<I", 2) + m6192_rows[0] + m6192_rows[1], require_new=True)

    # 2. Root View 0x250D + Views 0x619C (clone of 0x261A) & 0x619B (clone of 0x278D)
    root_rows = _append_root_view_row(composer, 0x2790, 0x619C)
    v261a = bytearray(composer.get("View", 0x261A))
    if (
        len(v261a) != 96
        or word(v261a, 0) != 1
        or word(v261a, 8) != 0x1800
        or struct.unpack_from("<3I", v261a, 32) != (0, 0x80000002, 1)
    ):
        raise ValueError("Unexpected stock View 0x261A layout for playlist_actions")
    struct.pack_into("<II", v261a, 16, 0x619B, 0xFFFFFFFF)
    composer.put("View", 0x619C, bytes(v261a), require_new=True)

    v278d = composer.get("View", 0x278D)
    v278d_recs = pixo_records(v278d)
    if (
        len(v278d) != 84
        or len(v278d_recs) != 1
        or len(v278d_recs[0]) != 80
        or word(v278d_recs[0], 4) != 0x1780
        or word(v278d_recs[0], 12) != 0xFF1E
    ):
        raise ValueError("Unexpected stock View 0x278D layout for playlist_actions")
    composer.put("View", 0x619B, v278d, require_new=True)

    # 3. TCmd 0x2380: allocate pa_otg_pl_screen and rewrite Atom 1909 (0x0775)
    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, orig_funcs = tcmd_parse(tcmd_blob)
    pa_otg_pl_screen = max(max_atom, 2287)
    composer.meta["playlist_actions_atoms"] = (pa_otg_pl_screen,)

    finish = b"\x43\x05"
    title = lambda key: tcmd_call(1751, tcmd_int(0x80), tcmd_int(key))
    sel_ee = lambda arg, keep=False: tcmd_method(0xEE, arg, owner=0x8B9, keep=keep)
    read_selected_row = (
        tcmd_method(0xA8, owner=0x8AA, keep=True) + tcmd_op(0x57, 0) + b"\x51"
    )
    cond_ge0 = tcmd_op(0x56, 0) + b"\x3e\x17"
    encoded_pl = tcmd_int(0x4000) + tcmd_int(12) + b"\x18\x22" + tcmd_op(0x56, 0) + b"\x1c"
    stage_call = sel_ee(encoded_pl, keep=True) + tcmd_op(0x57, 1) + b"\x51"
    push_pn = tcmd_method(0x74, tcmd_sym(pn_screen), owner=0x8A9)
    push_otg = tcmd_method(0x74, tcmd_sym(pa_otg_pl_screen), owner=0x8A9)
    then_otg = push_otg + tcmd_op(0x06, 3 + len(push_pn))
    choose_screen = (
        tcmd_op(0x56, 1)
        + tcmd_int(2)
        + b"\x12"
        + tcmd_op(0x07, 3 + len(then_otg))
        + then_otg
        + push_pn
    )
    open_seq = title(0x6190) + choose_screen + tcmd_call(1802)
    stage_and_open = stage_call + tcmd_op(0x56, 1) + tcmd_op(0x07, 3 + len(open_seq)) + open_seq
    bind_release_noop = tcmd_method(0x68, tcmd_int(3), tcmd_int(0x6F), tcmd_sym(1740), owner=0x8A9)
    new_1909 = (
        read_selected_row
        + cond_ge0
        + tcmd_op(0x07, 3 + len(stage_and_open))
        + stage_and_open
        + bind_release_noop
        + finish
    )

    updated_funcs: list[tuple[int, int, int, int, bytes]] = []
    rewrote_1909 = False
    for atom, argc, local, stack, code in orig_funcs:
        if atom == 1909:
            if (argc, local, stack, len(code)) != (1, 2, 5, 116) or code[114:] != finish:
                raise ValueError(
                    f"Unexpected stock Playlist-list TCmd atom 1909 header/size: {(argc, local, stack, len(code))}"
                )
            updated_funcs.append((atom, 1, 2, 6, new_1909))
            rewrote_1909 = True
        else:
            updated_funcs.append((atom, argc, local, stack, code))
    if not rewrote_1909:
        raise ValueError("Missing stock Playlist-list TCmd atom 1909")

    added = [
        (pa_otg_pl_screen, 1, 0, 6, _np_screen_bytecode(0x619C, call_atom=False)),
    ]
    new_explicit = explicit_ids + (pa_otg_pl_screen,)
    composer.put(
        "TCmd",
        0x2380,
        tcmd_serialize(
            tcmd_blob,
            pa_otg_pl_screen + 1,
            head,
            new_explicit,
            footer,
            updated_funcs + added,
        ),
    )

    info = {
        "feature": "playlist_actions",
        "root_view_rows": root_rows,
        "views": ["0x619B", "0x619C"],
        "menus": ["0x619B"],
        "tcmd_rewrites": [1909],
        "tcmd_atoms": [pa_otg_pl_screen],
    }
    composer.change_log.append(info)
    return info


def mutate_bt_accessory_resources(composer: PixoResourceComposer) -> dict:
    """Insert BT Adapter submenu (0x61B9..0x61BD) into Settings Menu 0x278D after Jack Mode / Sound Check."""
    for k in range(0x61B9, 0x61C0):
        for tag in composer.headers:
            if composer.has_key(tag, k):
                raise ValueError(f"bt_accessory key {tag} 0x{k:04X} already allocated")
        for code in composer.locales:
            if composer.has_locale_str(code, k):
                raise ValueError(f"bt_accessory locale {code!r} Str 0x{k:04X} already allocated")

    # 1. Root View 0x250D + View 0x61BA (screen container from View 0x261A) + View 0x61B9 (list from View 0x278D)
    root_rows = _append_root_view_row(composer, 0x2790, 0x61BA)
    v261a = bytearray(composer.get("View", 0x261A))
    if (
        len(v261a) != 96
        or word(v261a, 0) != 1
        or word(v261a, 8) != 0x1800
        or struct.unpack_from("<3I", v261a, 32) != (0, 0x80000002, 1)
    ):
        raise ValueError("Unexpected stock View 0x261A layout for bt_accessory")
    struct.pack_into("<II", v261a, 16, 0x61B9, 0xFFFFFFFF)
    composer.put("View", 0x61BA, bytes(v261a), require_new=True)

    v278d = composer.get("View", 0x278D)
    v278d_recs = pixo_records(v278d)
    if (
        len(v278d) != 84
        or len(v278d_recs) != 1
        or word(v278d_recs[0], 4) != 0x1780
        or word(v278d_recs[0], 12) != 0xFF1E
    ):
        raise ValueError("Unexpected stock View 0x278D layout for bt_accessory")
    composer.put("View", 0x61B9, v278d, require_new=True)

    # 2. TCmd 0x2380: dynamically allocate bt_open / bt_screen after max_atom (>= 2287)
    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, orig_funcs = tcmd_parse(tcmd_blob)
    bt_base = max(max_atom, 2287)
    bt_open, bt_screen = bt_base, bt_base + 1
    composer.meta["bt_accessory_atoms"] = (bt_open, bt_screen)

    opening = (
        tcmd_call(1751, tcmd_int(0x80), tcmd_int(0x61B9))
        + tcmd_method(0x74, tcmd_sym(bt_screen), owner=0x8A9)
        + tcmd_call(1802)
        + b"\x43\x05"
    )
    screen = (
        tcmd_call(1744)
        + tcmd_method(0x88, tcmd_int(0x261D), owner=0x8AA)
        + tcmd_call(1718, tcmd_int(0x61BA))
        + b"\x43\x05"
    )
    added = [
        (bt_open, 1, 0, 4, opening),
        (bt_screen, 1, 0, 4, screen),
    ]
    composer.put(
        "TCmd",
        0x2380,
        tcmd_serialize(
            tcmd_blob,
            bt_screen + 1,
            head,
            explicit_ids + (bt_open, bt_screen),
            footer,
            list(orig_funcs) + added,
        ),
    )

    # 3. Insert BT Adapter chevron row in Settings Menu 0x278D after Jack Mode (0x61D4) or Sound Check (0x283E/0xFF9F)
    rows = pixo_records(composer.get("Menu", 0x278D))
    jm_idxs = [i for i, r in enumerate(rows) if len(r) == 40 and word(r, 24) == 0x61D4]
    sc_idxs = [
        i
        for i, r in enumerate(rows)
        if len(r) == 40 and word(r, 24) == 0x283E and word(r, 32) == 0x0000FF9F
    ]
    repeat_matches = [r for r in rows if len(r) == 40 and word(r, 24) == 0x27B9]
    if len(jm_idxs) == 1:
        insert_at = jm_idxs[0] + 1
    elif len(jm_idxs) == 0 and len(sc_idxs) == 1:
        insert_at = sc_idxs[0] + 1
    else:
        raise ValueError(
            f"Unexpected Settings Menu 0x278D layout for bt_accessory (jack_mode={jm_idxs}, sound_check={sc_idxs})"
        )
    if len(repeat_matches) != 1:
        raise ValueError(f"Unexpected Settings Menu 0x278D Repeat count ({len(repeat_matches)})")
    template = repeat_matches[0]
    if (word(template, 4), word(template, 8), word(template, 12), word(template, 28)) != (
        0x26,
        0x1B42,
        2007 * 4 + 2,
        0x2780,
    ):
        raise ValueError("Unexpected Settings Menu 0x278D Repeat template row")

    chev = bytearray(template)
    for off, val in ((12, bt_open * 4 + 2), (16, 0), (20, 0x61B9), (24, 0x61B9), (32, 0x61B9)):
        struct.pack_into("<I", chev, off, val)
    new_278d = rows[:insert_at] + [bytes(chev)] + rows[insert_at:]
    composer.put("Menu", 0x278D, struct.pack("<I", len(new_278d)) + b"".join(new_278d))

    # Build 2-row Menu 0x61B9 (Pin 18 (3.3V) & Wheel Vol)
    sub_rows = []
    for key in (0x61BA, 0x61BB):
        row = bytearray(template)
        for off, val in ((16, 0), (20, key), (24, key), (32, key)):
            struct.pack_into("<I", row, off, val)
        sub_rows.append(bytes(row))
    composer.put("Menu", 0x61B9, struct.pack("<I", len(sub_rows)) + b"".join(sub_rows), require_new=True)

    # 4. MAIN Str resources 0x61B9..0x61BD (0x61BE..0x61BF unallocated)
    entries = (
        (0x61B9, b"BT Adapter\x00"),
        (0x61BA, b"Pin 18 (3.3V)\x00"),
        (0x61BB, b"Wheel Vol\x00"),
        (0x61BC, b"3.3V\x00"),
        (0x61BD, b"Vol\x00"),
    )
    for key, blob in entries:
        composer.put("Str ", key, blob, require_new=True)

    info = {
        "feature": "bt_accessory",
        "root_view_rows": root_rows,
        "views": ["0x61B9", "0x61BA"],
        "menus": ["0x278D", "0x61B9"],
        "menu_278d_row_index": insert_at,
        "menu_278d_rows": len(new_278d),
        "menu_61b9_rows": len(sub_rows),
        "tcmd_atoms": [bt_open, bt_screen],
        "str_ids": [f"0x{key:04X}" for key, _ in entries],
    }
    composer.change_log.append(info)
    return info


def mutate_display_opts_resources(composer: PixoResourceComposer) -> dict:
    """Insert inline cycle rows for Now Playing (0x61BE) & Text Speed (0x61BF) into Settings Menu 0x278D."""
    enabled = set(composer.meta.get("enabled_features", ()))
    with_av = "album_view" in enabled
    with_ms = "menu_scroll" in enabled
    if not with_av and not with_ms:
        return {}

    active_keys: list[int] = []
    if with_av:
        active_keys.extend((0x61BE, 0x618C, 0x618D))
    if with_ms:
        active_keys.extend((0x61BF, 0x61C1, 0x61C2, 0x618E, 0x618F))

    for k in active_keys:
        for tag in ("View", "Menu", "Str "):
            if composer.has_key(tag, k):
                raise ValueError(f"display_opts key {tag} 0x{k:04X} already allocated")
        for code in composer.locales:
            if composer.has_locale_str(code, k):
                raise ValueError(f"display_opts locale {code!r} Str 0x{k:04X} already allocated")

    rows = pixo_records(composer.get("Menu", 0x278D))
    al_idxs = [i for i, r in enumerate(rows) if len(r) == 40 and word(r, 24) == 0x6150]
    bl_idxs = [i for i, r in enumerate(rows) if len(r) == 40 and word(r, 24) == 0x27A3]
    repeat_matches = [r for r in rows if len(r) == 40 and word(r, 24) == 0x27B9]
    if len(al_idxs) == 1:
        insert_at = al_idxs[0] + 1
    elif len(al_idxs) == 0 and len(bl_idxs) == 1:
        insert_at = bl_idxs[0] + 1
    else:
        raise ValueError(
            f"Unexpected Settings Menu 0x278D layout for display_opts (alarm={al_idxs}, backlight={bl_idxs})"
        )
    if len(repeat_matches) != 1:
        raise ValueError(f"Unexpected Settings Menu 0x278D Repeat count ({len(repeat_matches)})")
    template = repeat_matches[0]
    if (word(template, 4), word(template, 8), word(template, 12), word(template, 28)) != (
        0x26,
        0x1B42,
        2007 * 4 + 2,
        0x2780,
    ):
        raise ValueError("Unexpected Settings Menu 0x278D Repeat template row")

    added_rows: list[bytes] = []
    prop_ids: list[int] = []
    if with_av:
        prop_ids.append(0x61BE)
    if with_ms:
        prop_ids.append(0x61BF)
    for key in prop_ids:
        row = bytearray(template)
        for off, val in ((16, 0), (20, key), (24, key), (32, key)):
            struct.pack_into("<I", row, off, val)
        added_rows.append(bytes(row))

    new_278d = rows[:insert_at] + added_rows + rows[insert_at:]
    composer.put("Menu", 0x278D, struct.pack("<I", len(new_278d)) + b"".join(new_278d))

    entries: list[tuple[int, bytes]] = []
    if with_av:
        entries.extend((
            (0x61BE, b"Now Playing\x00"),
            (0x618C, b"3 Lines\x00"),
            (0x618D, b"2 Lines\x00"),
        ))
    if with_ms:
        entries.extend((
            (0x61BF, b"Text Speed\x00"),
            (0x61C1, b"Normal\x00"),
            (0x61C2, b"Slow\x00"),
            (0x618E, b"Fast\x00"),
            (0x618F, b"Faster\x00"),
        ))
    for key, blob in entries:
        composer.put("Str ", key, blob, require_new=True)

    info = {
        "feature": "display_opts",
        "menu": "0x278D",
        "insert_at": insert_at,
        "menu_278d_rows": len(new_278d),
        "prop_ids": [f"0x{k:04X}" for k in prop_ids],
        "str_ids": [f"0x{k:04X}" for k, _ in entries],
    }
    composer.change_log.append(info)
    return info


def mutate_screen_lock_resources(composer: PixoResourceComposer) -> dict:
    """Compose Phase 33 Extras -> Screen Lock View/Menu/Str/TCmd resources (0x6151..0x615C & Str 0x6118)."""
    menu_id = 0x6151
    lock_view_id = 0x615A
    lock_bmp_id = 0x615B
    menu_screen_id = 0x615C
    pin_prop = 0x6159
    child_str_id = 0x6118

    for k in (*range(0x6151, 0x615E), child_str_id):
        for tag in composer.headers:
            if composer.has_key(tag, k):
                raise ValueError(f"screen_lock key {tag} 0x{k:04X} already allocated")
        for code in composer.locales:
            if composer.has_locale_str(code, k):
                raise ValueError(f"screen_lock locale {code!r} Str 0x{k:04X} already allocated")

    # 1. Views: 0x615C (screen container -> 0x6151), 0x6151 (ListView), 0x615A (138x91 BitmapView 0x615B)
    _append_root_view_row(composer, 0x2790, menu_screen_id)
    root_rows = _append_root_view_row(composer, 0x2790, lock_view_id)

    v261a = bytearray(composer.get("View", 0x261A))
    if (
        len(v261a) != 96
        or word(v261a, 0) != 1
        or word(v261a, 8) != 0x1800
        or struct.unpack_from("<3I", v261a, 32) != (0, 0x80000002, 1)
    ):
        raise ValueError("Unexpected stock View 0x261A layout for screen_lock")
    struct.pack_into("<II", v261a, 16, menu_id, 0xFFFFFFFF)
    composer.put("View", menu_screen_id, bytes(v261a), require_new=True)

    v278d = composer.get("View", 0x278D)
    v278d_recs = pixo_records(v278d)
    if (
        len(v278d) != 84
        or len(v278d_recs) != 1
        or word(v278d_recs[0], 4) != 0x1780
        or word(v278d_recs[0], 12) != 0xFF1E
    ):
        raise ValueError("Unexpected stock View 0x278D layout for screen_lock")
    composer.put("View", menu_id, v278d, require_new=True)

    v4583_recs = pixo_records(composer.get("View", 0x4583))
    if not v4583_recs or word(v4583_recs[0], 4) != 0x1280:
        raise ValueError("Unexpected stock View 0x4583[0] bitmap template for screen_lock")
    bmp_rec = bytearray(v4583_recs[0])
    struct.pack_into("<II", bmp_rec, 12, lock_bmp_id, 0x2500)
    for at, triple in (
        (28, (0, 0x80000002, 0)),
        (40, (0, 0x80000002, 0)),
        (52, (0, 0x80000008, 91)),
        (64, (0, 0x80000004, 138)),
    ):
        struct.pack_into("<3I", bmp_rec, at, *triple)
    composer.put("View", lock_view_id, struct.pack("<I", 1) + bytes(bmp_rec), require_new=True)

    # 2. TCmd 0x2380: 13 screen_lock atoms + Atom 1731 Main Menu visibility extension
    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, orig_funcs = tcmd_parse(tcmd_blob)
    sl_base = max(max_atom, 2287)
    (
        sl_menu_open,
        sl_menu_screen,
        sl_turn_on,
        sl_set_combo,
        sl_lock_open,
        sl_lock_screen,
        sl_lock_leave,
        sl_select,
        sl_prev,
        sl_menu,
        sl_wheel,
        sl_noop,
        sl_pop,
    ) = range(sl_base, sl_base + 13)
    composer.meta["sl_open_atom"] = sl_menu_open
    composer.meta["sl_atoms"] = (
        sl_menu_open,
        sl_menu_screen,
        sl_turn_on,
        sl_set_combo,
        sl_lock_open,
        sl_lock_screen,
        sl_lock_leave,
        sl_select,
        sl_prev,
        sl_menu,
        sl_wheel,
        sl_noop,
        sl_pop,
    )

    finish = b"\x43\x05"
    menu_opening = (
        tcmd_call(1751, tcmd_int(0x80), tcmd_int(menu_id))
        + tcmd_method(0x74, tcmd_sym(sl_menu_screen), owner=0x8A9)
        + tcmd_call(1802)
        + finish
    )
    menu_screen = (
        tcmd_call(1744)
        + tcmd_method(0x88, tcmd_int(0x261D), owner=0x8AA)
        + tcmd_call(1718, tcmd_int(menu_screen_id))
        + finish
    )
    lock_push = tcmd_method(0x74, tcmd_sym(sl_lock_screen), owner=0x8A9)
    lock_refresh = tcmd_call(sl_lock_screen)
    lock_opening = (
        tcmd_call(1751, tcmd_int(0x80), tcmd_int(menu_id))
        + tcmd_method(0x7F, tcmd_sym(sl_lock_screen), owner=0x8A9, keep=True)
        + tcmd_op(0x07, 3 + len(lock_refresh) + 3)
        + lock_refresh
        + tcmd_op(0x06, 3 + len(lock_push))
        + lock_push
        + finish
    )
    binds = (
        (3, 0x6F, sl_select),
        (2, 0x6F, sl_noop),
        (3, 0x6E, sl_menu),
        (2, 0x6E, sl_noop),
        (3, 0x59, sl_prev),
        (0, 0x58, sl_noop),
        (2, 0x59, sl_noop),
        (3, 0x5A, sl_noop),
        (0, 0x57, sl_noop),
        (2, 0x5A, sl_noop),
        (3, 0x10, sl_noop),
        (2, 0x10, 1979),
    )
    lock_screen = (
        tcmd_call(1842)
        + tcmd_call(1744)
        + tcmd_call(1802)
        + tcmd_method(0x88, tcmd_int(0x261D), owner=0x8AA)
        + tcmd_call(1718, tcmd_int(lock_view_id))
        + tcmd_call(1739, tcmd_sym(sl_select))
        + tcmd_call(1737, tcmd_sym(sl_menu))
        + b"\x6c\x08\xbe" + tcmd_sym(sl_noop) + b"\x6d\x08\xbe\x02"
        + b"".join(
            tcmd_method(0x68, tcmd_int(t), tcmd_int(k), tcmd_sym(a), owner=0x8A9)
            for t, k, a in binds
        )
        + tcmd_call(1741, tcmd_sym(sl_wheel))
        + tcmd_method(0x77, tcmd_sym(sl_lock_leave), owner=0x8A9)
        + tcmd_method(0x78, tcmd_sym(sl_lock_leave), owner=0x8A9)
        + finish
    )
    rearm_1843 = tcmd_call(1843)
    lock_leave = (
        b"".join(
            tcmd_method(0x69, tcmd_int(t), tcmd_int(k), owner=0x8A9)
            for t, k in ((2, 0x6F), (0, 0x58), (0, 0x57))
        )
        + tcmd_method(0x6D, tcmd_int(9), owner=0x8A9)
        + tcmd_call(1775)
        + tcmd_call(1802)
        + tcmd_method(0x68, tcmd_int(2), tcmd_int(0x6E), tcmd_sym(1972), owner=0x8A9)
        + tcmd_call(1779)
        + tcmd_call(1744)
        + tcmd_method(0x10A, owner=0x8B9, keep=True)
        + tcmd_op(0x07, 3 + len(rearm_1843))
        + rearm_1843
        + finish
    )
    pop_code = tcmd_call(1712, b"\x42") + finish

    guard_1708_sl = (
        tcmd_method(0x7F, tcmd_sym(sl_lock_screen), owner=0x8A9, keep=True)
        + tcmd_op(0x07, 5)
        + b"\x42\x05"
    )
    extra_1731 = tcmd_call(1730, tcmd_int(menu_id))
    updated_funcs: list[tuple[int, int, int, int, bytes]] = []
    patched_1708 = False
    patched_1731 = False
    atom_1731_len = 0
    for atom, argc, local, stack, code in orig_funcs:
        if atom == 1708:
            if not code.endswith(finish) and code.endswith(finish + b"\x00"):
                code = code[:-1]
            if not code.endswith(finish):
                raise ValueError(f"Unexpected TCmd atom 1708 bytecode tail for screen_lock: {code.hex()}")
            code = guard_1708_sl + code
            stack = max(stack, 3)
            patched_1708 = True
        elif atom == 1731:
            sw_anchor = tcmd_call(1730, tcmd_int(0x6133))
            anchor = sw_anchor if sw_anchor in code else tcmd_call(1730, tcmd_int(0x25FB))
            if not code.endswith(finish) and code.endswith(finish + b"\x00"):
                code = code[:-1]
            if len(code) < 22 or code.count(anchor) != 1 or code[14] != 7 or code[-2:] != finish:
                raise ValueError(f"Unexpected TCmd atom 1731 layout for screen_lock ({len(code)}B)")
            disp = struct.unpack_from(">H", code, 15)[0]
            patched = bytearray(code.replace(anchor, anchor + extra_1731, 1))
            struct.pack_into(">H", patched, 15, disp + len(extra_1731))
            code = bytes(patched)
            stack = max(stack, 3)
            atom_1731_len = len(code) + (len(code) % 2)
            patched_1731 = True
        updated_funcs.append((atom, argc, local, stack, code))
    if not patched_1708 or not patched_1731:
        raise ValueError("Missing stock TCmd atom 1708/1731 for screen_lock")
    updated_funcs = _prepend_atom_1776_guard(
        updated_funcs,
        sl_lock_screen,
        ((3, 0x5A, sl_noop), (3, 0x59, sl_prev), (2, 0x5A, sl_noop), (2, 0x59, sl_noop)),
    )

    added = [
        (sl_menu_open, 1, 0, 6, menu_opening),
        (sl_menu_screen, 1, 0, 6, menu_screen),
        (sl_turn_on, 1, 0, 2, finish),
        (sl_set_combo, 1, 0, 2, finish),
        (sl_lock_open, 1, 0, 6, lock_opening),
        (sl_lock_screen, 1, 0, 6, lock_screen),
        (sl_lock_leave, 1, 0, 6, lock_leave),
        (sl_select, 1, 0, 2, finish),
        (sl_prev, 1, 0, 2, finish),
        (sl_menu, 1, 0, 2, finish),
        (sl_wheel, 1, 0, 2, finish),
        (sl_noop, 1, 0, 2, finish),
        (sl_pop, 1, 0, 3, pop_code),
    ]
    new_explicit = explicit_ids + tuple(range(sl_base, sl_base + 13))
    composer.put(
        "TCmd",
        0x2380,
        tcmd_serialize(
            tcmd_blob,
            sl_pop + 1,
            head,
            new_explicit,
            footer,
            updated_funcs + added,
        ),
    )

    # 3. Menus: Extras (0x25EB) chevron row, Menu 0x6151 (Turn Lock On / Set Combination),
    # and Main Menu (0x2512) + Settings -> Main Menu (0x278F) pin row.
    extras_rows = pixo_records(composer.get("Menu", 0x25EB))
    if len(extras_rows) < 7:
        raise ValueError(f"Expected >= 7 Extras rows in Menu 0x25EB, got {len(extras_rows)}")
    sl_extras_row = bytearray(extras_rows[0])
    for off, val in (
        (4, 0x22),
        (12, sl_menu_open * 4 + 2),
        (16, 0),
        (20, menu_id),
        (24, 0x278F),
        (28, 0x2780),
        (32, menu_id),
        (36, 0),
    ):
        struct.pack_into("<I", sl_extras_row, off, val)
    extras_new_count = len(extras_rows) + 1
    composer.put("Menu", 0x25EB, struct.pack("<I", extras_new_count) + b"".join(extras_rows) + bytes(sl_extras_row))

    sub_rows = []
    for key, cmd in ((0x6152, sl_turn_on * 4 + 2), (0x6153, sl_set_combo * 4 + 2)):
        row = bytearray(extras_rows[0])
        for off, val in (
            (4, 0x20),
            (8, 0x1B42),
            (12, cmd),
            (16, 0),
            (20, key),
            (24, 0),
            (28, 0x5001),
            (32, key),
            (36, 0),
        ):
            struct.pack_into("<I", row, off, val)
        sub_rows.append(bytes(row))
    composer.put("Menu", menu_id, struct.pack("<I", len(sub_rows)) + b"".join(sub_rows), require_new=True)

    menu_counts: dict[str, int] = {"0x25EB": extras_new_count, "0x6151": len(sub_rows)}
    for menu_key, field, sw_id in ((0x2512, 20, 0x6133), (0x278F, 24, 0x613E)):
        orig_rows = pixo_records(composer.get("Menu", menu_key))
        sw_matches = [i for i, r in enumerate(orig_rows) if (word(r, field) & 0xFFFF) == sw_id]
        matches = sw_matches if len(sw_matches) == 1 else [
            i for i, r in enumerate(orig_rows) if (word(r, field) & 0xFFFF) == 0x25FB
        ]
        if len(matches) != 1:
            raise ValueError(f"Expected 1 Stopwatch/Games anchor in Menu 0x{menu_key:04X}, found {matches}")
        at = matches[0]
        row = bytearray(orig_rows[at])
        if menu_key == 0x2512:
            for off, val in ((4, 0x22), (12, sl_menu_open * 4 + 2), (20, menu_id), (32, menu_id)):
                struct.pack_into("<I", row, off, val)
        else:
            for off, val in ((20, child_str_id), (24, pin_prop), (32, child_str_id)):
                struct.pack_into("<I", row, off, val)
        new_rows = orig_rows[: at + 1] + [bytes(row)] + orig_rows[at + 1 :]
        composer.put("Menu", menu_key, struct.pack("<I", len(new_rows)) + b"".join(new_rows))
        menu_counts[f"0x{menu_key:04X}"] = len(new_rows)

    # 4. MAIN Str resources (0x6151..0x6158 + Settings -> Main Menu child Str 0x6118)
    str_entries = (
        (child_str_id, "\u00a0Screen Lock".encode("utf-8") + b"\x00"),
        (0x6151, b"Screen Lock\x00"),
        (0x6152, b"Turn Lock On\x00"),
        (0x6153, b"Set Combination\x00"),
        (0x6154, b"Enter Combination\x00"),
        (0x6155, b"New Combination\x00"),
        (0x6156, b"Confirm\x00"),
        (0x6157, b"Try Again\x00"),
        (0x6158, b"Saved\x00"),
    )
    for key, blob in str_entries:
        composer.put("Str ", key, blob, require_new=True)

    info = {
        "feature": "screen_lock",
        "root_view_rows": root_rows,
        "views": ["0x6151", "0x615A", "0x615C"],
        "menus": menu_counts,
        "tcmd_atoms": [sl_menu_open, sl_pop],
        "tcmd_1731_len": atom_1731_len,
        "str_ids": [f"0x{key:04X}" for key, _ in str_entries],
    }
    composer.change_log.append(info)
    return info


def mutate_screensaver_resources(composer: PixoResourceComposer) -> dict:
    """Compose Phase 41B Settings -> Display -> Screensaver (0x620F..0x6217) Menu, View, Str & TCmd resources."""
    menu_id = 0x620F
    screen_view_id = 0x6210
    prop_timer = 0x6211
    prop_style = 0x6212

    for k in range(0x620F, 0x6218):
        for tag in composer.headers:
            if composer.has_key(tag, k):
                raise ValueError(f"screensaver key {tag} 0x{k:04X} already allocated")
        for code in composer.locales:
            if composer.has_locale_str(code, k):
                raise ValueError(f"screensaver locale {code!r} Str 0x{k:04X} already allocated")

    # 1. Views: Root View 0x250D registration + View 0x6210 (screen container -> 0x620F) + View 0x620F (MenuView)
    root_rows = _append_root_view_row(composer, 0x2790, screen_view_id)

    v261a = bytearray(composer.get("View", 0x261A))
    if (
        len(v261a) != 96
        or word(v261a, 0) != 1
        or word(v261a, 8) != 0x1800
        or struct.unpack_from("<3I", v261a, 32) != (0, 0x80000002, 1)
    ):
        raise ValueError("Unexpected stock View 0x261A layout for screensaver")
    struct.pack_into("<II", v261a, 16, menu_id, 0xFFFFFFFF)
    composer.put("View", screen_view_id, bytes(v261a), require_new=True)

    v278d = composer.get("View", 0x278D)
    v278d_recs = pixo_records(v278d)
    if (
        len(v278d) != 84
        or len(v278d_recs) != 1
        or word(v278d_recs[0], 4) != 0x1780
        or word(v278d_recs[0], 12) != 0xFF1E
    ):
        raise ValueError("Unexpected stock View 0x278D layout for screensaver")
    composer.put("View", menu_id, v278d, require_new=True)

    # 2. TCmd 0x2380: allocate 2 atoms (ss_open, ss_screen) with Frame-1 header title
    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, orig_funcs = tcmd_parse(tcmd_blob)
    ss_base = max(max_atom, 2287)
    ss_open, ss_screen = ss_base, ss_base + 1
    composer.meta["screensaver_atoms"] = (ss_open, ss_screen)

    opening = (
        tcmd_call(1751, tcmd_int(0x80), tcmd_int(menu_id))
        + tcmd_method(0x74, tcmd_sym(ss_screen), owner=0x8A9)
        + tcmd_call(1802)
        + b"\x43\x05"
    )
    screen = (
        tcmd_call(1751, tcmd_int(0x80), tcmd_int(menu_id))
        + tcmd_call(1744)
        + tcmd_method(0x88, tcmd_int(0x261D), owner=0x8AA)
        + tcmd_call(1718, tcmd_int(screen_view_id))
        + b"\x43\x05"
    )
    new_tcmd = tcmd_serialize(
        tcmd_blob,
        ss_screen + 1,
        head,
        explicit_ids + (ss_open, ss_screen),
        footer,
        list(orig_funcs) + [
            (ss_open, 1, 0, 4, opening),
            (ss_screen, 1, 0, 4, screen),
        ],
    )
    validate_tcmd_profile(composer.base_osos, new_tcmd, target=composer.target)
    composer.put("TCmd", 0x2380, new_tcmd)

    # 3. Insert 'Screensaver >' chevron row in Menu 0x278D right after Backlight Timer (0x27A3 / w8=0xFFAB)
    #    (harvested into Settings -> Display Menu 0x6174[1] when settings_submenus is active),
    #    and emit 2-row Menu 0x620F (Timer 0x6211, Style 0x6212).
    rows = pixo_records(composer.get("Menu", 0x278D))
    bl_idxs = [i for i, r in enumerate(rows) if len(r) == 40 and word(r, 32) == 0xFFAB]
    mainmenu_matches = [
        r for r in rows if len(r) == 40 and word(r, 24) == 0x278F and word(r, 28) == 0x2780 and word(r, 32) == 0xFFAE
    ]
    repeat_matches = [r for r in rows if len(r) == 40 and word(r, 24) == 0x27B9]
    if len(bl_idxs) != 1 or len(mainmenu_matches) != 1 or len(repeat_matches) != 1:
        raise ValueError(
            f"Unexpected Settings Menu 0x278D layout for screensaver "
            f"(bl={bl_idxs}, mm={len(mainmenu_matches)}, repeat={len(repeat_matches)})"
        )
    chev = bytearray(mainmenu_matches[0])
    for off, val in ((4, 0x22), (12, ss_open * 4 + 2), (16, 0), (20, menu_id), (32, menu_id)):
        struct.pack_into("<I", chev, off, val)
    insert_at = bl_idxs[0] + 1
    new_278d = rows[:insert_at] + [bytes(chev)] + rows[insert_at:]
    composer.put("Menu", 0x278D, struct.pack("<I", len(new_278d)) + b"".join(new_278d))

    template = repeat_matches[0]
    if (word(template, 4), word(template, 8), word(template, 12), word(template, 28)) != (
        0x26,
        0x1B42,
        2007 * 4 + 2,
        0x2780,
    ):
        raise ValueError("Unexpected Settings Menu 0x278D Repeat template row for screensaver")
    sub_rows: list[bytes] = []
    for key in (prop_timer, prop_style):
        row = bytearray(template)
        for off, val in ((16, 0), (20, key), (24, key), (32, key)):
            struct.pack_into("<I", row, off, val)
        sub_rows.append(bytes(row))
    composer.put("Menu", menu_id, struct.pack("<I", len(sub_rows)) + b"".join(sub_rows), require_new=True)

    # 4. MAIN Str entries 0x620F, 0x6211..0x6217
    str_entries = (
        (0x620F, b"Screensaver\x00"),
        (0x6211, b"Timer\x00"),
        (0x6212, b"Style\x00"),
        (0x6213, b"15s\x00"),
        (0x6214, b"30s\x00"),
        (0x6215, b"1m\x00"),
        (0x6216, b"Classic\x00"),
        (0x6217, b"Plus\x00"),
    )
    for key, blob in str_entries:
        composer.put("Str ", key, blob, require_new=True)

    info = {
        "feature": "screensaver",
        "root_view_rows": root_rows,
        "views": [f"0x{menu_id:04X}", f"0x{screen_view_id:04X}"],
        "menu": f"0x{menu_id:04X}",
        "menu_rows": len(sub_rows),
        "menu_278d_index": insert_at,
        "menu_278d_rows": len(new_278d),
        "tcmd_atoms": [ss_open, ss_screen],
        "str_ids": [f"0x{key:04X}" for key, _ in str_entries],
    }
    composer.change_log.append(info)
    return info


def mutate_settings_submenus_resources(composer: PixoResourceComposer) -> dict:
    """Reorganize Settings Menu 0x278D into Sound (0x6173), Display (0x6174), and Playback (0x6175) submenus."""
    specs = (
        (0x6173, 0x6110, 0x6113, b"Sound\x00", (0x6120, 0x6201, 0x27BE, 0x61E0, 0x6182, 0xFF9F, 0x61D4, 0x61B9, 0xFF9D)),
        (0x6174, 0x6111, 0x6114, b"Display\x00", (0xFFAB, 0x620F, 0x6150, 0xFF9E, 0x61B0, 0x61BE, 0x6169, 0x61F0, 0x6200, 0x61BF)),
        (0x6175, 0x6112, 0x6115, b"Playback\x00", (0xFFDE, 0x617E, 0x6178, 0x6179)),
    )
    reserved_ids = (0x6173, 0x6174, 0x6175, 0x6110, 0x6111, 0x6112, 0x6113, 0x6114, 0x6115)
    for k in reserved_ids:
        for tag in composer.headers:
            if composer.has_key(tag, k):
                raise ValueError(f"settings_submenus key {tag} 0x{k:04X} already allocated")
        for code in composer.locales:
            if composer.has_locale_str(code, k):
                raise ValueError(f"settings_submenus locale {code!r} Str 0x{k:04X} already allocated")

    rows = pixo_records(composer.get("Menu", 0x278D))
    if any(len(r) != 40 for r in rows):
        raise ValueError("Unexpected non-40B record in Settings Menu 0x278D")
    orig_len = len(rows)

    mainmenu_matches = [
        r
        for r in rows
        if word(r, 24) == 0x278F and word(r, 28) == 0x2780 and word(r, 32) == 0xFFAE
    ]
    repeat_idxs = [
        i for i, r in enumerate(rows) if word(r, 24) == 0x27B9 and word(r, 32) == 0xFFAC
    ]
    if len(mainmenu_matches) != 1 or len(repeat_idxs) != 1:
        raise ValueError(
            f"Unexpected Settings Menu 0x278D layout (mainmenu={len(mainmenu_matches)}, repeat={repeat_idxs})"
        )
    mainmenu_row = mainmenu_matches[0]
    repeat_idx = repeat_idxs[0]

    by_w8: dict[int, list[tuple[int, bytes]]] = {}
    for idx, rec in enumerate(rows):
        by_w8.setdefault(word(rec, 32), []).append((idx, rec))

    harvested_idxs: set[int] = set()
    active_submenus: list[tuple[int, int, int, bytes, list[bytes]]] = []
    for menu_id, screen_view_id, list_view_id, main_str, w8_order in specs:
        sub_rows: list[bytes] = []
        for key in w8_order:
            hits = by_w8.get(key, ())
            if len(hits) > 1:
                raise ValueError(f"Duplicate Settings Menu 0x278D w8=0x{key:04X} rows: {[i for i, _ in hits]}")
            if hits:
                idx, rec = hits[0]
                if idx in harvested_idxs:
                    raise ValueError(f"Menu 0x278D row {idx} (w8=0x{key:04X}) harvested twice")
                harvested_idxs.add(idx)
                sub_rows.append(rec)
        if sub_rows:
            active_submenus.append((menu_id, screen_view_id, list_view_id, main_str, sub_rows))

    kept_before = [rows[i] for i in range(repeat_idx + 1) if i not in harvested_idxs]
    kept_after = [rows[i] for i in range(repeat_idx + 1, orig_len) if i not in harvested_idxs]
    kept_idxs = [i for i in range(orig_len) if i not in harvested_idxs]
    if (
        len(kept_before) + len(kept_after) + sum(len(s[4]) for s in active_submenus) != orig_len
        or set(kept_idxs) | harvested_idxs != set(range(orig_len))
        or set(kept_idxs) & harvested_idxs
    ):
        raise ValueError("Zero-orphan partition invariant failed for Menu 0x278D")
    if not kept_after or word(kept_after[-1], 32) != 0xFF99:
        raise ValueError("Expected Reset All Settings (w8=0xFF99) to remain last in Menu 0x278D")

    v278d_tpl = composer.get("View", 0x278D)
    v278d_recs = pixo_records(v278d_tpl)
    if (
        len(v278d_tpl) != 84
        or len(v278d_recs) != 1
        or word(v278d_recs[0], 4) != 0x1780
        or word(v278d_recs[0], 12) != 0xFF1E
    ):
        raise ValueError("Unexpected stock View 0x278D layout for settings_submenus")

    tcmd_blob = composer.get("TCmd", 0x2380)
    max_atom, head, _, _, explicit_ids, footer, orig_funcs = tcmd_parse(tcmd_blob)
    sm_base = max(max_atom, 2287)
    next_atom = sm_base
    added_funcs: list[tuple[int, int, int, int, bytes]] = []
    added_ids: list[int] = []
    parent_rows: list[bytes] = []
    submenu_meta: list[dict] = []
    added_views: list[str] = []
    root_rows = len(pixo_records(composer.get("View", 0x250D)))

    for menu_id, screen_view_id, list_view_id, main_str, sub_rows in active_submenus:
        root_rows = _append_root_view_row(composer, 0x2790, screen_view_id)
        _add_menu_screen_views(composer, screen_view_id, list_view_id, menu_id)
        composer.put("View", menu_id, v278d_tpl, require_new=True)
        added_views.extend((f"0x{screen_view_id:04X}", f"0x{list_view_id:04X}", f"0x{menu_id:04X}"))
        composer.put("Menu", menu_id, struct.pack("<I", len(sub_rows)) + b"".join(sub_rows), require_new=True)
        composer.put("Str ", menu_id, main_str, require_new=True)

        open_atom, screen_atom = next_atom, next_atom + 1
        next_atom += 2
        opening = (
            tcmd_call(1751, tcmd_int(0x80), tcmd_int(menu_id))
            + tcmd_method(0x74, tcmd_sym(screen_atom), owner=0x8A9)
            + tcmd_call(1802)
            + b"\x43\x05"
        )
        screen = (
            tcmd_call(1751, tcmd_int(0x80), tcmd_int(menu_id))
            + tcmd_call(1744)
            + tcmd_method(0x88, tcmd_int(0x261D), owner=0x8AA)
            + tcmd_call(1718, tcmd_int(screen_view_id))
            + tcmd_method(0x89, tcmd_int(0x261F), owner=0x8AA)
            + b"\x43\x05"
        )
        added_funcs.extend((
            (open_atom, 1, 0, 4, opening),
            (screen_atom, 1, 0, 4, screen),
        ))
        added_ids.extend((open_atom, screen_atom))

        chev = bytearray(mainmenu_row)
        for off, val in ((4, 0x22), (12, open_atom * 4 + 2), (16, 0), (20, menu_id), (32, menu_id)):
            struct.pack_into("<I", chev, off, val)
        parent_rows.append(bytes(chev))
        submenu_meta.append({
            "menu": f"0x{menu_id:04X}",
            "screen_view": f"0x{screen_view_id:04X}",
            "list_view": f"0x{list_view_id:04X}",
            "rows": len(sub_rows),
            "w8_keys": [f"0x{word(r, 32):04X}" for r in sub_rows],
            "atoms": [open_atom, screen_atom],
        })

    new_278d = kept_before + parent_rows + kept_after
    if (len(new_278d) - len(parent_rows)) + sum(len(s[4]) for s in active_submenus) != orig_len:
        raise ValueError("Final Menu 0x278D zero-orphan row count check failed")
    composer.put("Menu", 0x278D, struct.pack("<I", len(new_278d)) + b"".join(new_278d))

    composer.put(
        "TCmd",
        0x2380,
        tcmd_serialize(
            tcmd_blob,
            next_atom,
            head,
            explicit_ids + tuple(added_ids),
            footer,
            list(orig_funcs) + added_funcs,
        ),
    )
    composer.meta["settings_submenus_atoms"] = tuple(added_ids)

    info = {
        "feature": "settings_submenus",
        "root_view_rows": root_rows,
        "menu_278d_orig_rows": orig_len,
        "menu_278d_rows": len(new_278d),
        "views": added_views,
        "submenus": submenu_meta,
        "tcmd_atoms": added_ids,
    }
    composer.change_log.append(info)
    return info


def mutate_i18n_resources(composer: PixoResourceComposer) -> dict:
    """Externalize runtime Str IDs to MAIN and emit active-feature localized Str tables."""
    table_path = PATCHES_DIR / "i18n" / "translations.json"
    data = json.loads(table_path.read_text(encoding="utf-8"))
    enabled = set(composer.meta.get("enabled_features", ()))

    main_added: list[str] = []
    for key_hex, spec in sorted(data["externalized_main"].items(), key=lambda kv: int(kv[0], 16)):
        if spec["feature"] not in enabled:
            continue
        res_id = int(key_hex, 16)
        blob = spec["text"].encode("utf-8") + b"\x00"
        composer.put("Str ", res_id, blob, require_new=True)
        main_added.append(f"0x{res_id:04X}")

    main_overridden: list[str] = []
    for key_hex, spec in sorted(data.get("main_overrides", {}).items(), key=lambda kv: int(kv[0], 16)):
        if spec["feature"] not in enabled:
            continue
        res_id = int(key_hex, 16)
        blob = spec["text"].encode("utf-8") + b"\x00"
        composer.put("Str ", res_id, blob, require_new=False)
        main_overridden.append(f"0x{res_id:04X}")

    swap_summary: dict[str, list[str]] = {}
    for locale_4cc, swap in data.get("stock_locale_swaps", {}).items():
        if not composer.has_locale(locale_4cc):
            raise ValueError(f"Unknown Pixo locale 4CC in stock_locale_swaps: {locale_4cc!r}")
        reuse_4cc = swap["reuse_locale"]
        if not composer.has_locale(reuse_4cc):
            raise ValueError(f"Unknown reuse_locale 4CC in stock_locale_swaps: {reuse_4cc!r}")
        changed_keys: list[int] = []
        for res_id in sorted(composer.locales[reuse_4cc]["orig_entries"]):
            if res_id not in composer.locales[locale_4cc]["orig_entries"]:
                raise ValueError(f"Missing target stock Str 0x{res_id:X} in {locale_4cc!r} for {reuse_4cc!r}")
            off, sz = composer.locales[reuse_4cc]["orig_entries"][res_id]
            blob = composer.base_osos[off : off + sz]
            if blob != composer.get_locale_str(locale_4cc, res_id):
                composer.put_locale_str(locale_4cc, res_id, blob, require_new=False)
                changed_keys.append(res_id)
        for key_hex, text in sorted(swap.get("overrides", {}).items(), key=lambda kv: int(kv[0], 16)):
            res_id = int(key_hex, 16)
            if res_id not in composer.locales[locale_4cc]["orig_entries"]:
                raise ValueError(f"Unknown stock Str 0x{res_id:X} in {locale_4cc!r} override")
            blob = text.encode("utf-8") + b"\x00"
            if blob != composer.get_locale_str(locale_4cc, res_id):
                composer.put_locale_str(locale_4cc, res_id, blob, require_new=False)
                if res_id not in changed_keys:
                    changed_keys.append(res_id)
        swap_summary[locale_4cc] = [f"0x{k:04X}" for k in sorted(changed_keys)]

    key_owners = {int(k, 16): v for k, v in data["key_owners"].items()}
    auto_rules = {int(k, 16): v for k, v in data["auto_derive_from_locale"].items()}
    locale_summary: dict[str, list[str]] = {}

    for locale_4cc, explicit_map in data["locales"].items():
        if not composer.has_locale(locale_4cc):
            raise ValueError(f"Unknown Pixo locale 4CC in translations.json: {locale_4cc!r}")

        resolved: dict[int, str] = {}
        for res_id, rule in sorted(auto_rules.items()):
            if rule["feature"] not in enabled:
                continue
            src_id = int(rule["source_id"], 16)
            if composer.has_locale_str(locale_4cc, src_id):
                raw = composer.get_locale_str(locale_4cc, src_id)
                src_text = raw.rstrip(b"\x00").decode("utf-8")
                resolved[res_id] = rule["prefix"] + src_text

        for key_hex, text in explicit_map.items():
            res_id = int(key_hex, 16)
            owner = key_owners.get(res_id)
            if owner is None:
                raise ValueError(f"Missing key_owners entry for Str 0x{res_id:04X}")
            if owner in enabled:
                resolved[res_id] = text

        loc_keys: list[str] = []
        for res_id, text in sorted(resolved.items()):
            if not composer.has_key("Str ", res_id):
                raise ValueError(f"Orphan i18n Str 0x{res_id:04X} (missing from MAIN)")
            composer.put_locale_str(
                locale_4cc, res_id, text.encode("utf-8") + b"\x00", require_new=True
            )
            loc_keys.append(f"0x{res_id:04X}")
        locale_summary[locale_4cc] = loc_keys

    info = {
        "feature": "i18n",
        "main_added": main_added,
        "main_overridden": main_overridden,
        "stock_locale_swaps": swap_summary,
        "locales": locale_summary,
    }
    composer.change_log.append(info)
    return info


def build_album_view_feature() -> FeatureSpec:
    """Return the modular FeatureSpec for Now Playing Line 3 Album View (0B code/tail)."""
    return FeatureSpec(
        name="album_view",
        resource_mutator=mutate_album_view_resources,
    )


def build_gapless_feature(
    with_letters: bool = False,
    with_sleep_eot: bool = False,
    with_jack_resume: bool = False,
    with_backstack: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 gapless PCM/DAC + ALAC continuity."""
    gdir = PATCHES_DIR / "gapless"
    idir = gdir / "inline"

    # Expected 23 original words at 0x0A2074..0x0A20CC (request_alloc)
    req_alloc_expected = (
        0xE3A00000, 0xE58D0238, 0xE59D0030, 0xE3100004,
        0x03A00001, 0x058D0238, 0xE1580006, 0x81A08006,
        0xE3A00FAF, 0xEBFFD18D, 0xE1B04000, 0x03E0606B,
        0x0A000046, 0xE59D0244, 0xE2842F9B, 0xE584029C,
        0xE59D3238, 0xE5D50011, 0xE1A00E80, 0xE3500000,
        0xB59F1108, 0xE28D0014, 0xA3A01000,
    )

    # Expected 25 original words at 0x0B0690..0x0B06F0 (mhit_import)
    mhit_expected = (
        0xE2843024, 0xE58D35A4, 0xE2843030, 0xE58D35A0,
        0xE2843034, 0xE58D359C, 0xE2843028, 0xE58D3598,
        0xE2843038, 0xE58D3594, 0xE284303C, 0xE58D3590,
        0xE2843040, 0xE2842044, 0xE28D1E59, 0xE901000C,
        0xE2843048, 0xE58D3584, 0xE284304C, 0xE58D3580,
        0xE2843050, 0xE28D1E58, 0xE2840054, 0xE9010009,
        0xE3A09000,
    )

    child_fields = (
        (0x0B07E0, 0xE59D35A4, "r3", 0x24),
        (0x0B080C, 0xE59D35A0, "r3", 0x30),
        (0x0B0838, 0xE59D359C, "r3", 0x34),
        (0x0B084C, 0xE59D3598, "r3", 0x28),
        (0x0B0878, 0xE59D3594, "r3", 0x38),
        (0x0B088C, 0xE59D3590, "r3", 0x3C),
        (0x0B08B8, 0xE59D358C, "r3", 0x40),
        (0x0B08CC, 0xE59D3588, "r3", 0x44),
        (0x0B0940, 0xE59D2588, "r2", 0x44),
        (0x0B0954, 0xE59D3584, "r3", 0x48),
        (0x0B0968, 0xE59D3580, "r3", 0x4C),
        (0x0B097C, 0xE59D357C, "r3", 0x50),
        (0x0B0990, 0xE59D3578, "r3", 0x54),
    )

    insn_edits = (
        []
        if with_letters
        else [
            InsnEdit(0x0872C0, 0xE3A000EC, "mov r0, #0xfc"),
            InsnEdit(0x0D2B20, 0xE3A020EC, "mov r2, #0xfc"),
        ]
    ) + [
        InsnEdit(off, exp, f"add {reg}, r4, #0x{fld:x}")
        for off, exp, reg, fld in child_fields
    ] + [
        InsnEdit(0x32E20C, 0xE3500002, "cmp r0, #6"),
    ]

    branch_hooks = (
        BranchHook(0x03F630, 0xE92D4010, "gapless_trch_drain_bounded", "b"),
        BranchHook(0x055430, 0xEB00F049, "gapless_mfil_open_sleep_hook", "bl"),
        BranchHook(0x07D1A0, 0x1AFFFFDC, "gapless_skip_timer_hook", "b"),
        BranchHook(0x0A1D04, 0xE92D4070, "gapless_prev_hook", "b"),
        BranchHook(0x0A2BDC, 0xE92D47F0, "gapless_skip_hook", "b"),
        BranchHook(0x0A330C, 0xE92D47F0, "gapless_skip_prev_hook", "b"),
        BranchHook(0x0A3858, 0xEBFE7EF9, "gapless_trch_acquire_hook", "bl"),
        BranchHook(0x085330, 0xE1A00006, "gapless_monitor_request", "bl"),
        BranchHook(0x08549C, 0xEB00735F, "gapless_early_advance_guard", "bl"),
        BranchHook(0x0854DC, 0xEB00734F, "gapless_eof_advance_guard", "bl"),
        BranchHook(0x0A41DC, 0xE5C682B6, "gapless_retire_request", "bl"),
        BranchHook(0x0A21F8, 0xEB00CCC1, "gapless_dispose_request", "bl"),
        BranchHook(0x0A22BC, 0x15D002B8, "gapless_defer_old_request", "blne"),
        BranchHook(0x0A20F8, 0xEB00CAEE, "gapless_stage_successor", "bl"),
        BranchHook(0x0B4FA8, 0xE92D4010, "gapless_vfs_unmount_hook", "b"),
        BranchHook(0x0D3E10, 0xE1A01008, "gapless_mp3_probe_hook", "b"),
        BranchHook(0x10CCEC, 0xEB000258, "gapless_decoder_command", "bl"),
        BranchHook(0x10CD60, 0xE3500000, "gapless_check_file_result", "bl"),
        BranchHook(0x10CDD0, 0xE1500001, "gapless_match_decoder", "bl"),
        BranchHook(0x10CE54, 0xEB0003A1, "gapless_cleanup_source", "bl"),
        BranchHook(0x10D468, 0xE59D1068, "gapless_classify_eof", "bl"),
        BranchHook(0x10D4B8, 0xEB000234, "gapless_drain_at_eof", "bl"),
        BranchHook(0x10A024, 0xEB00C536, "gapless_reset_output_pointers", "bl"),
        BranchHook(0x143D08, 0xEB000377, "gapless_configure_ring", "bl"),
        BranchHook(0x14173C, 0x83A00008, "gapless_limit_primary_slots", "bhi"),
        BranchHook(0x10D380, 0xEB004D13, "gapless_reset_decoder_output", "bl"),
        BranchHook(0x10D388, 0xE5880940, "gapless_clear_running", "bl"),
        BranchHook(0x10D39C, 0xEBFC4E21, "gapless_trim_start_hook", "bl"),
        BranchHook(0x04DB04, 0xE5942058, "gapless_alac_decoded_hook", "bl"),
        BranchHook(0x151364, 0xE1A05000, "gapless_trim_worker_hook", "bl"),
        BranchHook(0x12A4C0, 0xE1A02007, "gapless_trim_submit_hook", "b"),
        BranchHook(0x12AB60, 0xEBFBD83C, "gapless_trim_release_hook", "bl"),
        BranchHook(0x10DD90, 0xE92D4010, "gapless_trim_finish_hook", "b"),
        BranchHook(0x10DDA4, 0xEB0056C9, "gapless_trim_finish_poll_hook", "bl"),
        BranchHook(0x151468, 0xEBFF3C22, "gapless_trim_account_hook", "bl"),
        BranchHook(0x10DC9C, 0xE92D4010, "gapless_trim_select_hook", "b"),
        BranchHook(0x11AEF8, 0xEB0023B2, "gapless_trim_state_hook", "bl"),
        # Engine binding hooks (0x0A209C is assembled inside request_alloc_141.S)
        BranchHook(0x0D4C84, 0xEB00A3C8, "gapless_file_append", "bl"),
        BranchHook(0x0D4C54, 0xEB00A3D4, "gapless_cached_file_append", "bl"),
        BranchHook(0x0FBB84, 0xEBFFB561, "gapless_make_file_node", "bl"),
        BranchHook(0x0FBC0C, 0xE3A00001, "gapless_note_append", "bl"),
        BranchHook(0x10B074, 0xEBFBD41C, "gapless_bind_selection", "bl"),
    )

    overlay_jumps = (
        OverlayJump(0x32E19C, 0xE5940E80, 0xEBFFFE9B, "gapless_trim_publish_hook"),
        OverlayJump(0x32DE3C, 0xE595131C, 0xE1A0F002, "gapless_trim_seek_message_hook"),
        OverlayJump(0x32DE94, 0xE595131C, 0xE1A0F002, "gapless_trim_seek_message_hook"),
        OverlayJump(0x32E114, 0xE59419C0, 0xE1A0F002, "gapless_trim_seek_timer_hook"),
    )

    inline_blocks = (
        InlineBlock(0x0A2074, idir / "request_alloc_141.S", req_alloc_expected),
        InlineBlock(0x0B0690, idir / "mhit_import_141.S", mhit_expected),
    )

    if not with_jack_resume:
        branch_hooks = branch_hooks + (
            BranchHook(0x0A2E00, 0xE92D40F8, "gapless_toggle_pause_hook", "b"),
            BranchHook(0x0A2EC0, 0xE92D4FF0, "gapless_play_item_hook", "b"),
            BranchHook(0x0A410C, 0xE92D4038, "gapless_stop_hook", "b"),
        )
    if not with_backstack:
        branch_hooks = branch_hooks + (
            BranchHook(0x0CC988, 0xE92D40F8, "gapless_unmount_hook", "b"),
        )

    keep_syms = tuple(
        sorted(
            {h.symbol for h in branch_hooks}
            | {j.symbol for j in overlay_jumps}
            | {
                "gapless_store_request_timing",
                "gapless_advance_is_stale",
                "g_skip_coalesce",
                "gapless_is_skip_coalescing",
                "gapless_on_disk_mode",
                "gapless_on_toggle_pause",
                "gapless_on_play_item",
                "gapless_on_stop",
                "gapless_reset_handoff_for_stop",
                "gapless_vfs_unmount_bounded",
            }
        )
    )
    if with_sleep_eot:
        # sleep_eot owns 0x085330 / 0x08549C / 0x0854DC and chains into gapless.
        branch_hooks = tuple(
            h for h in branch_hooks if h.offset not in (0x085330, 0x08549C, 0x0854DC)
        )
        keep_syms = tuple(
            s for s in keep_syms
            if s not in ("gapless_early_advance_guard", "gapless_eof_advance_guard")
        )

    return FeatureSpec(
        name="gapless",
        c_sources=(
            gdir / "clip_pcm.c",
            gdir / "lame_timing.c",
            gdir / "mp3_origin.c",
            gdir / "tx_span.c",
            gdir / "trim.c",
        ),
        asm_sources=(
            gdir / "mp3_origin_hook.S",
            gdir / "copy_frames.S",
            gdir / "alac_hooks.S",
            gdir / "engine_binding.S",
            gdir / "handoff.S",
            gdir / "trim_hooks.S",
        ),
        include_dirs=(gdir,),
        defines=("GAPLESS_STOCK_STRIDE", "GAPLESS_TRIM")
        + (("GAPLESS_WITH_SLEEP_EOT",) if with_sleep_eot else ())
        + (("GAPLESS_WITH_JACK_RESUME",) if with_jack_resume else ())
        + (("GAPLESS_WITH_BACKSTACK",) if with_backstack else ()),
        keep_symbols=keep_syms,
        branch_hooks=branch_hooks,
        overlay_jumps=overlay_jumps,
        inline_blocks=inline_blocks,
        insn_edits=insn_edits,
        defsyms={
            "FW_MALLOC": 0x000966D4,
            "FW_REQUEST_ALLOC_ERR": 0x000A21C4,
            "FW_MHIT_LOOP_TEST": 0x000B0A44,
        },
    )


def build_menu_scroll_feature() -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 highlighted-name menu scroll resources."""
    return FeatureSpec(
        name="menu_scroll",
        resource_mutator=mutate_menu_scroll_resources,
    )


def build_artists_comp_feature(with_media_filter: bool = False) -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 Artists compilation exclusion + All-row guard."""
    adir = PATCHES_DIR / "artists_comp"
    branch_hooks = [BranchHook(0x0BEB30, 0x0A00000D, "artists_all_guard", "beq")]
    if not with_media_filter:
        branch_hooks.insert(0, BranchHook(0x048E38, 0xE28D2008, "artists_filter_hook", "b"))
    return FeatureSpec(
        name="artists_comp",
        asm_sources=(adir / "artists_comp_hooks.S",),
        keep_symbols=("artists_filter_hook", "artists_all_guard"),
        branch_hooks=tuple(branch_hooks),
    )


def build_media_filter_feature(
    with_artists_comp: bool = False,
    with_skip_shuffle: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 Podcast & Audiobook filtering in Music lists."""
    mdir = PATCHES_DIR / "media_filter"
    defines: list[str] = []
    if with_artists_comp:
        defines.append("MEDIA_FILTER_WITH_ARTISTS_COMP")
    if with_skip_shuffle:
        defines.append("MEDIA_FILTER_WITH_SKIP_SHUFFLE")
    return FeatureSpec(
        name="media_filter",
        asm_sources=(mdir / "media_filter_hooks.S",),
        defines=tuple(defines),
        keep_symbols=(
            "media_mhit_flags_hook",
            "media_path_hook",
            "audiobooks_is_audiobook_hook",
            "named_index_filter_hook",
            "media_item_is_excluded",
            "songs_media_filter_hook",
            "queue_media_filter_hook",
            "otg_single_media_filter_hook",
            "count_media_filter_hook",
        ),
        branch_hooks=(
            BranchHook(0x0B05E8, 0xE5C400A6, "media_mhit_flags_hook", "b"),
            BranchHook(0x0A69D4, 0xEBFF9AED, "media_path_hook", "bl"),
            BranchHook(0x0482AC, 0xEB011315, "audiobooks_is_audiobook_hook", "bl"),
            BranchHook(0x048E38, 0xE28D2008, "named_index_filter_hook", "b"),
            BranchHook(0x04A7BC, 0xE3500000, "songs_media_filter_hook", "b"),
            BranchHook(0x047A54, 0xE3500000, "queue_media_filter_hook", "b"),
            BranchHook(0x046454, 0xE3500000, "otg_single_media_filter_hook", "b"),
            BranchHook(0x04C4B4, 0xE3500000, "count_media_filter_hook", "b"),
        ),
    )


def build_hold_menu_feature(
    with_screen_lock: bool = False,
    with_screensaver: bool = False,
    with_stopwatch: bool = False,
    with_display_opts: bool = False,
    with_bt_accessory: bool = False,
    with_iem_audio: bool = False,
    with_artist_chrono: bool = False,
    with_hw_tone: bool = False,
    with_jack_resume: bool = False,
    with_header_battery: bool = False,
    with_skip_guard: bool = False,
    with_media_actions: bool = False,
    with_alarm_light: bool = False,
    with_volume_limit: bool = False,
    with_lyrics: bool = False,
    with_search: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for toggleable Hold MENU (Home vs. stock Light)."""
    hdir = PATCHES_DIR / "hold_menu"
    defines: list[str] = []
    for cname, enabled in (
        ("SCREEN_LOCK", with_screen_lock),
        ("SCREENSAVER", with_screensaver),
        ("DISPLAY_OPTS", with_display_opts),
        ("BT_ACC", with_bt_accessory),
        ("IEM_AUDIO", with_iem_audio),
        ("HW_TONE", with_hw_tone),
        ("ARTIST_CHRONO", with_artist_chrono),
        ("VOLUME_LIMIT", with_volume_limit),
    ):
        if enabled:
            defines.append(f"HM_NEXT_PREFS_{cname}")
            break
    for cname, enabled in (
        ("SCREEN_LOCK", with_screen_lock),
        ("SCREENSAVER", with_screensaver),
        ("STOPWATCH", with_stopwatch),
        ("DISPLAY_OPTS", with_display_opts),
        ("BT_ACC", with_bt_accessory),
        ("IEM_AUDIO", with_iem_audio),
        ("ARTIST_CHRONO", with_artist_chrono),
        ("HW_TONE", with_hw_tone),
        ("JACK_RESUME", with_jack_resume),
        ("HEADER_BATTERY", with_header_battery),
        ("SKIP_GUARD", with_skip_guard),
        ("MEDIA_ACTIONS", with_media_actions),
        ("ALARM_LIGHT", with_alarm_light),
        ("VOLUME_LIMIT", with_volume_limit),
    ):
        if enabled:
            defines.append(f"HM_NEXT_{cname}")
            break
    branch_hooks = [
        BranchHook(0x0AF228, 0xE8BD8070, "hold_menu_prefs_load_hook", "b"),
        BranchHook(0x088CCC, 0xE8BD8038, "hold_menu_prefs_reset_hook", "b"),
    ]
    if not with_lyrics and not with_search:
        branch_hooks.extend([
            BranchHook(0x070A30, 0xE3A00000, "hold_menu_settings_get_hook", "b"),
            BranchHook(0x0C5EA8, 0xE3A08000, "hold_menu_settings_set_hook", "b"),
        ])
    return FeatureSpec(
        name="hold_menu",
        c_sources=(hdir / "hold_menu.c",),
        asm_sources=(hdir / "hold_menu_hooks.S",),
        include_dirs=(hdir,),
        defines=tuple(defines),
        keep_symbols=(
            "hold_menu_prefs_load_hook",
            "hold_menu_prefs_reset_hook",
            "hold_menu_settings_get_hook",
            "hold_menu_settings_set_hook",
            "hold_menu_sync_prefs",
            "hold_menu_reset_prefs",
            "hold_menu_get",
            "hold_menu_set",
            "g_hold_menu_mode",
        ),
        branch_hooks=tuple(branch_hooks),
        resource_mutator=mutate_hold_menu_resources,
    )


def build_volume_limit_feature(
    with_iem_audio: bool = False,
    with_bt_accessory: bool = False,
    has_upstream_prefs: bool = False,
    has_upstream_settings: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 persistent Volume Limit, EU Volume Cap & WM8711LG post-trim ceiling."""
    vdir = PATCHES_DIR / "volume_limit"
    c_sources = [vdir / "volume.c"]
    asm_sources = [vdir / "volume_hooks.S"]
    defines: list[str] = []
    if with_bt_accessory:
        defines.append("VOL_LIMIT_WITH_BT_ACC")
    if with_iem_audio:
        defines.append("VOL_LIMIT_WITH_IEM_AUDIO")
    keep_syms = [
        "volume_load",
        "volume_control",
        "volume_prefs_load_hook",
        "volume_prefs_reset_hook",
        "volume_settings_get_hook",
        "volume_settings_set_hook",
        "volume_sync_prefs",
        "volume_reset_prefs",
        "volume_get",
        "volume_set",
        "g_vol_limit_cap",
        "g_eu_cap_state",
    ]
    branch_hooks = [BranchHook(0x088D68, 0xEB0098DB, "volume_load", "bl")]
    if not has_upstream_prefs:
        branch_hooks.extend([
            BranchHook(0x0AF228, 0xE8BD8070, "volume_prefs_load_hook", "b"),
            BranchHook(0x088CCC, 0xE8BD8038, "volume_prefs_reset_hook", "b"),
        ])
    if not has_upstream_settings:
        branch_hooks.extend([
            BranchHook(0x070A30, 0xE3A00000, "volume_settings_get_hook", "b"),
            BranchHook(0x0C5EA8, 0xE3A08000, "volume_settings_set_hook", "b"),
        ])
    if not with_iem_audio:
        c_sources.append(vdir / "volume_output.c")
        keep_syms.extend(["volume_wm8711_vol_hook", "volume_wm8711_vol", "volume_reapply_live"])
        if not with_bt_accessory:
            branch_hooks.append(BranchHook(0x146440, 0xE92D407C, "volume_wm8711_vol_hook", "b"))
    return FeatureSpec(
        name="volume_limit",
        c_sources=tuple(c_sources),
        asm_sources=tuple(asm_sources),
        defines=tuple(defines),
        keep_symbols=tuple(keep_syms),
        branch_hooks=tuple(branch_hooks),
        ptr_edits=(PtrEdit(0x1C7DC8, 0x0001BACC, "volume_control"),),
        resource_mutator=mutate_volume_limit_resources,
    )


def build_perf_fixes_feature() -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 perf/reliability fixes (excluding Phase 5 album_index_fast)."""
    pdir = PATCHES_DIR / "perf_fixes"
    about_expected = (
        0xE28D3004, 0xE58D3000, 0xE1A04000, 0xE3A00001,
        0xE3A03000, 0xE3A02080, 0xE3A01041, 0xEB02B38A,
    )
    return FeatureSpec(
        name="perf_fixes",
        c_sources=(pdir / "playlist_cache.c", pdir / "wheel_recovery.c"),
        asm_sources=(pdir / "script_globals.S",),
        keep_symbols=(
            "ipod141_playlist_invalidate",
            "ipod141_script_globals",
            "wheel_post",
            "wheel_reject",
        ),
        branch_hooks=(
            BranchHook(0x0511B4, 0xE92D4038, "ipod141_playlist_invalidate", "b"),
            BranchHook(0x08FB28, 0xE59F210C, "ipod141_script_globals", "b"),
            BranchHook(0x0AB184, 0xEBFFEB46, "wheel_post", "bl"),
            BranchHook(0x08A8C8, 0xEB00830C, "wheel_reject", "bl"),
        ),
        inline_blocks=(
            InlineBlock(0x072C60, pdir / "inline" / "about_version_141.S", about_expected),
        ),
        insn_edits=(InsnEdit(0x072C88, 0xE28D0004, "nop"),),
        defsyms={"FW_ABOUT_CONT": 0x00072C80},
    )


def build_np_actions_feature(
    with_otg: bool = False,
    with_media_actions: bool = False,
    with_media_restart: bool = False,
    with_browse_backstack: bool = False,
    with_screen_lock: bool = False,
    with_screensaver: bool = False,
    with_bt_accessory: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 Hold-Center Now Playing actions.

    Includes the event-driven 6 s context-menu idle auto-dismiss armed via
    sel_E8(-10) on entry to Views 0x6101/0x6108/0x6161/0x6164.
    """
    ndir = PATCHES_DIR / "np_actions"
    ptr_edits: list[PtrEdit] = []
    if not with_media_restart:
        ptr_edits.append(PtrEdit(0x1C7EBC, 0x000BEAFC, "actions_artist"))
    if not with_otg and not with_media_actions:
        ptr_edits.append(PtrEdit(0x1C7EC4, 0x000BE920, "actions_album"))
    defines: list[str] = ["FEATURE_BROWSE_BACKSTACK"] if with_browse_backstack else []
    keep_syms = [
        "actions_artist",
        "actions_album",
        "np_ctx_ui_event_hook",
        "np_ctx_ui_event",
        "np_ctx_on_timer",
        "np_ctx_on_enter",
        "npc_reset",
        "np_ctx_note_input",
        "g_np_ctx",
    ]
    branch_hooks = [BranchHook(0x07C954, 0xE92D4038, "np_ctx_ui_event_hook", "b")]
    if with_screen_lock:
        defines.append("NP_CTX_WITH_SCREEN_LOCK")
    elif with_screensaver:
        defines.append("NP_CTX_WITH_SCREENSAVER")
    else:
        keep_syms.append("np_ctx_input_hook")
        branch_hooks.append(BranchHook(0x0A9658, 0xE92D4038, "np_ctx_input_hook", "b"))
        if with_bt_accessory:
            defines.append("NP_CTX_WITH_BT_ACCESSORY")
        else:
            keep_syms.append("np_ctx_wake_hook")
            branch_hooks.append(BranchHook(0x0CC330, 0xEBFF3685, "np_ctx_wake_hook", "bl"))
    return FeatureSpec(
        name="np_actions",
        c_sources=(ndir / "actions.c", ndir / "ctx_timeout.c"),
        asm_sources=(ndir / "ctx_timeout_hooks.S",),
        defines=tuple(defines),
        keep_symbols=tuple(keep_syms),
        branch_hooks=tuple(branch_hooks),
        ptr_edits=tuple(ptr_edits),
        resource_mutator=mutate_np_actions_resources,
    )


def build_sleep_shortcut_feature() -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 Hold-Center Sleep Timer shortcut."""
    return FeatureSpec(
        name="sleep_shortcut",
        resource_mutator=mutate_sleep_shortcut_resources,
    )


def build_otg_actions_feature(with_media_actions: bool = False) -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 Hold-Center contextual On-The-Go add/remove."""
    ptr_edits = () if with_media_actions else (PtrEdit(0x1C7EC4, 0x000BE920, "otg_album"),)
    return FeatureSpec(
        name="otg_actions",
        c_sources=(PATCHES_DIR / "otg_actions" / "otg.c",),
        keep_symbols=("otg_album",),
        ptr_edits=ptr_edits,
        resource_mutator=mutate_otg_actions_resources,
    )


def build_letters_scroll_feature(
    with_discs: bool = False,
    with_hotpaths: bool = False,
    with_artist_chrono: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 alphabet & Main Songs quick scroll."""
    qdir = PATCHES_DIR / "quick_scroll"
    branch_hooks = [
        BranchHook(0x0B0A20, 0xE59D0414, "letters_import_sort_hook", "b"),
        BranchHook(0x03CA9C, 0xEB01452A, "songs_title_hook", "bl"),
        BranchHook(0x048DB0, 0xEB013645, "letters_index_alloc", "bl"),
        BranchHook(0x048F54, 0xE5950A70, "letters_index_finish", "b"),
        BranchHook(0x082494, 0xEB019ED6, "letters_alloc_hook", "b"),
        BranchHook(0x0FA70C, 0x1BFFF21C, "letters_accel_destroy", "blne"),
    ]
    if not with_hotpaths:
        branch_hooks.append(BranchHook(0x048F38, 0xE1A00004, "letters_index_accept", "b"))
    if not with_discs and not with_artist_chrono:
        branch_hooks.append(BranchHook(0x0824F0, 0xE3550000, "letters_wheel_hook", "b"))

    rel_vtable_edits = [
        RelVtableEdit(0x028E48, 0x028E24, 0x000546A4, "letters_event"),
        RelVtableEdit(0x028EB8, 0x028E24, 0x00076578, "letters_visibility"),
        RelVtableEdit(0x028F84, 0x028E24, 0x00052454, "letters_key"),
    ]
    if not with_discs:
        rel_vtable_edits.append(
            RelVtableEdit(0x028E84, 0x028E24, 0x00031CE0, "letters_draw")
        )

    return FeatureSpec(
        name="letters_scroll",
        c_sources=(
            qdir / "sort_letters.c",
            qdir / "song_scroll.c",
            qdir / "letters.c",
        ),
        asm_sources=(qdir / "letters_hooks.S",),
        include_dirs=(qdir,),
        keep_symbols=(
            "letters_import_sort_hook",
            "songs_title_hook",
            "letters_index_alloc",
            "letters_index_accept",
            "letters_index_accept_store",
            "letters_index_finish",
            "letters_alloc_hook",
            "letters_wheel_hook",
            "letters_accel_destroy",
            "letters_event",
            "letters_draw",
            "letters_visibility",
            "letters_key",
            "letters_wheel",
            "letters_close",
            "songs_reveal_top",
            "songs_fast_target",
            "letter_map",
        ),
        branch_hooks=tuple(branch_hooks),
        insn_edits=(
            InsnEdit(0x0872C0, 0xE3A000EC, "mov r0, #0x100"),
            InsnEdit(0x0D2B20, 0xE3A020EC, "mov r2, #0x100"),
        ),
        rel_vtable_edits=tuple(rel_vtable_edits),
    )


def build_disc_headings_feature(
    with_i18n: bool = False, with_artist_chrono: bool = False
) -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 Album Songs disc headings & numeric quick scroll."""
    ddir = PATCHES_DIR / "disc_headings"
    qdir = PATCHES_DIR / "quick_scroll"
    branch_hooks = [
        BranchHook(0x04A758, 0xEB012FDB, "discs_index_alloc", "bl"),
        BranchHook(0x04A7E0, 0xE5A49AAC, "discs_publish_hook", "b"),
        BranchHook(0x071288, 0xE1A00005, "discs_count_hook", "b"),
        BranchHook(0x0729E0, 0xEB007D8C, "discs_selected_song", "bl"),
        BranchHook(0x0976F4, 0xE594209C, "discs_previous_min_hook", "b"),
        BranchHook(0x0B9374, 0xE28D1004, "discs_reveal_hook", "b"),
    ]
    if not with_artist_chrono:
        branch_hooks.append(BranchHook(0x0824F0, 0xE3550000, "discs_fast_wheel_hook", "b"))
    return FeatureSpec(
        name="disc_headings",
        c_sources=(
            ddir / "disc_separators.c",
            ddir / "disc_render.c",
            ddir / "disc_fast_scroll.c",
        ),
        asm_sources=(ddir / "disc_hooks.S",),
        include_dirs=(ddir, qdir),
        defines=("ENABLE_I18N",) if with_i18n else (),
        keep_symbols=(
            "discs_index_alloc",
            "discs_publish_hook",
            "discs_count_hook",
            "discs_selected_song",
            "discs_previous_min_hook",
            "discs_reveal_hook",
            "discs_fast_wheel_hook",
            "discs_fast_wheel",
            "discs_fast_draw",
            "discs_select",
            "discs_draw_row",
            "discs_model_property",
            "discs_flash_song",
            "discs_header_draw",
        ),
        branch_hooks=tuple(branch_hooks),
        rel_vtable_edits=(
            RelVtableEdit(0x028E84, 0x028E24, 0x00031CE0, "discs_fast_draw"),
            RelVtableEdit(0x028F54, 0x028E24, 0x000A118C, "discs_select"),
            RelVtableEdit(0x028F90, 0x028E24, 0x0002E890, "discs_draw_row"),
            RelVtableEdit(0x023384, 0x023334, 0x0004CA38, "discs_model_property"),
            RelVtableEdit(0x024160, 0x024040, 0x00040244, "discs_flash_song"),
        ),
    )


def build_scroll_hotpaths_feature() -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 Album index ASCII/host-hint fast path."""
    qdir = PATCHES_DIR / "quick_scroll"
    return FeatureSpec(
        name="scroll_hotpaths",
        asm_sources=(qdir / "album_index_fast.S",),
        keep_symbols=("album_index_accept",),
        branch_hooks=(
            BranchHook(0x048F38, 0xE1A00004, "album_index_accept", "b"),
        ),
    )


def build_lcd_serialization_feature() -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 HD66753 LCD mutex serialization."""
    cdir = PATCHES_DIR / "clock_pomodoro"
    return FeatureSpec(
        name="lcd_serialization",
        c_sources=(cdir / "lcd_serialization.c",),
        asm_sources=(cdir / "lcd_serialization.S",),
        keep_symbols=(
            "lcd_display_start",
            "lcd_pool_reset",
            "lcd_redraw",
            "lcd_init",
            "lcd_display_mode",
            "lcd_suspend",
            "lcd_power",
            "lcd_contrast",
            "lcd_mutex",
        ),
        branch_hooks=(
            BranchHook(0x0393D8, 0xEB023BF4, "lcd_display_start", "bl"),
            BranchHook(0x0AC56C, 0xEBFF5CC0, "lcd_pool_reset", "bl"),
            BranchHook(0x0BD46C, 0xE92D47F0, "lcd_redraw", "b"),
            BranchHook(0x14B478, 0xE92D40F8, "lcd_init", "b"),
            BranchHook(0x14B698, 0xE59F0034, "lcd_display_mode", "b"),
            BranchHook(0x14B758, 0xE59F0024, "lcd_suspend", "b"),
            BranchHook(0x14B788, 0xE59F10D8, "lcd_power", "b"),
            BranchHook(0x14B8E4, 0xE92D4070, "lcd_contrast", "b"),
        ),
    )


def build_timer_recovery_feature() -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 Pomodoro UI timer delivery recovery."""
    cdir = PATCHES_DIR / "clock_pomodoro"
    return FeatureSpec(
        name="timer_recovery",
        c_sources=(cdir / "timer_recovery.c",),
        include_dirs=(cdir,),
        keep_symbols=("pomo_timer_deliver",),
        branch_hooks=(
            BranchHook(0x0D204C, 0xEB000003, "pomo_timer_deliver", "bl"),
        ),
        insn_edits=(
            InsnEdit(0x0D2050, 0xE1A00004, "nop"),
            InsnEdit(0x0D2054, 0xEBFF2084, "nop"),
        ),
    )


def build_alarm_light_feature(
    with_media_actions: bool = False,
    with_skip_guard: bool = False,
    with_stopwatch: bool = False,
    with_screensaver: bool = False,
    with_screen_lock: bool = False,
    with_hold_menu: bool = False,
    with_volume_limit: bool = False,
    with_lyrics: bool = False,
    with_search: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 Alarm Backlight wake illumination & Settings toggle."""
    cdir = PATCHES_DIR / "clock_pomodoro"
    defines: list[str] = ["ALARM_LIGHT_NEXT_VOLUME_LIMIT"] if with_volume_limit else []
    branch_hooks = [
        BranchHook(0x1504A4, 0x1BFD115F, "alarm_wake", "blne"),
        BranchHook(0x15051C, 0x1BFD1141, "alarm_wake", "blne"),
        BranchHook(0x0B8078, 0xE5900058, "alarm_home_reset", "b"),
    ]
    if not (with_media_actions or with_skip_guard or with_stopwatch or with_screensaver or with_screen_lock or with_hold_menu or with_lyrics or with_search):
        branch_hooks[2:2] = [
            BranchHook(0x070A30, 0xE3A00000, "alarm_get_hook", "b"),
            BranchHook(0x0C5EA8, 0xE3A08000, "alarm_set_hook", "b"),
        ]
    return FeatureSpec(
        name="alarm_light",
        c_sources=(cdir / "alarm_light.c",),
        asm_sources=(cdir / "alarm_light_hooks.S",),
        defines=tuple(defines),
        keep_symbols=(
            "alarm_wake",
            "alarm_get_hook",
            "alarm_set_hook",
            "alarm_home_reset",
            "alarm_set",
        ),
        branch_hooks=tuple(branch_hooks),
        resource_mutator=mutate_alarm_light_resources,
    )


def build_media_actions_feature(
    with_otg: bool = False,
    with_alarm_light: bool = False,
    with_volume_limit: bool = False,
    with_skip_guard: bool = False,
    with_stopwatch: bool = False,
    with_screensaver: bool = False,
    with_screen_lock: bool = False,
    with_hold_menu: bool = False,
    with_lyrics: bool = False,
    with_search: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 Podcast & Audiobook Hold-Center sheets + Repeat One."""
    mdir = PATCHES_DIR / "media_actions"
    defines: list[str] = []
    if with_otg:
        defines.append("MEDIA_ACTIONS_WITH_OTG")
    if with_alarm_light:
        defines.append("MEDIA_ACTIONS_WITH_ALARM_LIGHT")
    elif with_volume_limit:
        defines.append("MEDIA_ACTIONS_NEXT_VOLUME_LIMIT")
    return FeatureSpec(
        name="media_actions",
        c_sources=(mdir / "media_actions.c",),
        asm_sources=(mdir / "repeat_one_hooks.S",),
        defines=tuple(defines),
        keep_symbols=(
            "media_album",
            "repeat_one_get_hook",
            "repeat_one_set_hook",
            "repeat_one_set",
        ),
        branch_hooks=(
            ()
            if (with_skip_guard or with_stopwatch or with_screensaver or with_screen_lock or with_hold_menu or with_lyrics or with_search)
            else (
                BranchHook(0x070A30, 0xE3A00000, "repeat_one_get_hook", "b"),
                BranchHook(0x0C5EA8, 0xE3A08000, "repeat_one_set_hook", "b"),
            )
        ),
        ptr_edits=(PtrEdit(0x1C7EC4, 0x000BE920, "media_album"),),
        resource_mutator=mutate_media_actions_resources,
    )


def build_skip_guard_feature(
    with_media_actions: bool = False,
    with_alarm_light: bool = False,
    with_volume_limit: bool = False,
    with_header_battery: bool = False,
    with_stopwatch: bool = False,
    with_screensaver: bool = False,
    with_screen_lock: bool = False,
    with_hold_menu: bool = False,
    with_lyrics: bool = False,
    with_search: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for Podcast & Audiobook fixed-interval Skip Guard."""
    sdir = PATCHES_DIR / "skip_guard"
    defines: list[str] = []
    if with_media_actions:
        defines.append("SKIP_GUARD_NEXT_MEDIA_ACTIONS")
    elif with_alarm_light:
        defines.append("SKIP_GUARD_NEXT_ALARM_LIGHT")
    elif with_volume_limit:
        defines.append("SKIP_GUARD_NEXT_VOLUME_LIMIT")
    return FeatureSpec(
        name="skip_guard",
        c_sources=(sdir / "skip_guard.c",),
        asm_sources=(sdir / "skip_guard_hooks.S",),
        defines=tuple(defines),
        keep_symbols=(
            "skip_guard_next",
            "skip_guard_prev",
            "skip_guard_get_hook",
            "skip_guard_set_hook",
            "skip_guard_set",
        ),
        branch_hooks=(
            ()
            if (with_header_battery or with_stopwatch or with_screensaver or with_screen_lock or with_hold_menu or with_lyrics or with_search)
            else (
                BranchHook(0x070A30, 0xE3A00000, "skip_guard_get_hook", "b"),
                BranchHook(0x0C5EA8, 0xE3A08000, "skip_guard_set_hook", "b"),
            )
        ),
        ptr_edits=(
            PtrEdit(0x1C7F34, 0x00098E8C, "skip_guard_next"),
            PtrEdit(0x1C7F38, 0x000A6FA0, "skip_guard_prev"),
        ),
        resource_mutator=mutate_skip_guard_resources,
    )


def build_alarm_pattern_feature() -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 AsyncPiezo synchronized alarm light pattern."""
    cdir = PATCHES_DIR / "clock_pomodoro"
    tone_sites = (
        (0x14F738, 0xEBFD46D1),
        (0x14F77C, 0xEBFD46C0),
        (0x14F788, 0xEBFD46BD),
        (0x14F794, 0xEBFD46BA),
        (0x14F7A0, 0xEBFD46B7),
        (0x14F7AC, 0xEBFD46B4),
        (0x14F7B8, 0xEBFD46B1),
        (0x14F7C4, 0xEBFD46AE),
        (0x14F7D0, 0xEBFD46AB),
    )
    return FeatureSpec(
        name="alarm_pattern",
        c_sources=(cdir / "alarm_pattern.c",),
        asm_sources=(cdir / "alarm_pattern_hooks.S",),
        keep_symbols=(
            "pomo_alarm_pattern",
            "alarm_tone_request",
            "alarm_duration_hook",
            "alarm_timer_hook",
            "alarm_advance_hook",
            "alarm_finish_hook",
            "alarm_cancel_hook",
            "alarm_flash_active",
        ),
        branch_hooks=(
            *(BranchHook(off, exp, "alarm_tone_request", "bl") for off, exp in tone_sites),
            BranchHook(0x0A9750, 0xE7915106, "alarm_duration_hook", "bl"),
            BranchHook(0x0A9784, 0xE5810008, "alarm_timer_hook", "bl"),
            BranchHook(0x150170, 0xEBFD6562, "alarm_advance_hook", "bl"),
            BranchHook(0x0A9738, 0xEBFED2F5, "alarm_finish_hook", "bl"),
            BranchHook(0x1500F0, 0x05857008, "alarm_cancel_hook", "bleq"),
        ),
    )


def build_pomodoro_feature(
    with_alarm_pattern: bool = False,
    with_i18n: bool = False,
    with_stopwatch: bool = False,
    with_up_next: bool = False,
    with_screen_lock: bool = False,
    with_screensaver: bool = False,
    with_lyrics: bool = False,
    with_search: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 Clock Pomodoro interval timer."""
    cdir = PATCHES_DIR / "clock_pomodoro"
    defines: list[str] = []
    if with_alarm_pattern:
        defines.append("POMO_USE_ALARM_PATTERN")
    if with_i18n:
        defines.append("ENABLE_I18N")
    if with_up_next and not with_stopwatch:
        defines.append("POMO_WITH_UP_NEXT")
    branch_hooks = [
        BranchHook(0x088270, 0xE3A00F49, "pomo_boot_hook", "bl"),
        BranchHook(0x150568, 0xEAFFFFBA, "pomo_background_hook", "b"),
        BranchHook(0x0C61E4, 0xE92D4030, "pomo_set_clock", "b"),
        BranchHook(0x0DA84C, 0xE92D40FE, "pomo_set_zone", "b"),
    ]
    if not with_stopwatch and not with_screen_lock and not with_lyrics and not with_search:
        branch_hooks.append(BranchHook(0x08C678, 0xEB002D46, "pomo_dispatch", "bl"))
    rel_vtable_edits = [
        RelVtableEdit(0x0257FC, 0x0257AC, 0x0004B684, "pomo_property"),
    ]
    if not with_stopwatch and not with_screen_lock and not with_screensaver and not with_lyrics and not with_search:
        rel_vtable_edits.insert(
            0, RelVtableEdit(0x0257D0, 0x0257AC, 0x000571A8, "pomo_ui_event")
        )
    return FeatureSpec(
        name="pomodoro",
        c_sources=(cdir / "runtime.c", cdir / "ui.c"),
        asm_sources=(cdir / "hooks.S",),
        include_dirs=(cdir,),
        defines=tuple(defines),
        keep_symbols=(
            "pomo_boot_hook",
            "pomo_background_hook",
            "pomo_set_clock",
            "pomo_set_zone",
            "pomo_dispatch",
            "pomo_ui_event",
            "pomo_property",
            "pomo_alarms",
            "pomo_state",
            "pomo_ui_timer",
            "pomo_ui_visible",
        ),
        branch_hooks=tuple(branch_hooks),
        insn_edits=(
            InsnEdit(0x02E668, 0xE3570005, "cmp r7, #6"),
            InsnEdit(0x088264, 0xE3500005, "cmp r0, #6"),
        ),
        ptr_edits=(
            PtrEdit(0x02E7A8, 0x103C9884, "pomo_alarms"),
            PtrEdit(0x03C5BC, 0x103C9884, "pomo_alarms"),
            PtrEdit(0x0882BC, 0x103C9884, "pomo_alarms"),
            PtrEdit(0x0B7BD8, 0x103C9884, "pomo_alarms"),
            PtrEdit(0x0C6364, 0x103C9884, "pomo_alarms"),
            PtrEdit(0x150574, 0x103C9884, "pomo_alarms"),
        ),
        rel_vtable_edits=tuple(rel_vtable_edits),
        resource_mutator=mutate_pomodoro_resources,
    )


def build_clock_shortcuts_feature() -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 Clock Main Menu shortcuts & indented customization."""
    cdir = PATCHES_DIR / "clock_pomodoro"
    return FeatureSpec(
        name="clock_shortcuts",
        asm_sources=(cdir / "home_shortcuts.S",),
        keep_symbols=(
            "pomo_home_mask",
            "pomo_home_alarm_mask",
            "pomo_home_sleep_mask",
            "pomo_home_date_mask",
            "pomo_home_getter",
        ),
        branch_hooks=(
            BranchHook(0x068850, 0xEA00003F, "pomo_home_mask", "b"),
            BranchHook(0x06889C, 0xEA00002C, "pomo_home_alarm_mask", "b"),
            BranchHook(0x0688A0, 0xEA00002B, "pomo_home_sleep_mask", "b"),
            BranchHook(0x0688A4, 0xEA00002A, "pomo_home_date_mask", "b"),
            BranchHook(0x06FFE0, 0x1A000292, "pomo_home_getter", "bne"),
        ),
        insn_edits=(
            InsnEdit(0x06FF58, 0xEA0002B4, "b 0x7099c"),
            InsnEdit(0x0C5290, 0xEA000304, "b 0xc5e40"),
            InsnEdit(0x0C52F4, 0xEA0002EB, "b 0xc5e40"),
            InsnEdit(0x0C52F8, 0xEA0002EA, "b 0xc5e40"),
            InsnEdit(0x0C52FC, 0xEA0002E9, "b 0xc5e40"),
        ),
        resource_mutator=mutate_clock_shortcuts_resources,
    )


def build_about_battery_feature(with_header_battery: bool = False) -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 Settings -> About live battery percentage."""
    bdir = PATCHES_DIR / "about_battery"
    cdir = PATCHES_DIR / "common"
    keep_syms = [
        "about_battery_get_prop_hook",
        "about_battery_notify_hook",
        "about_battery_format",
    ]
    if not with_header_battery:
        keep_syms.extend((
            "g_batt_state",
            "batt_adc_q4_to_pct",
            "batt_pct_poll_sample",
            "batt_pct_get_current",
        ))
    return FeatureSpec(
        name="about_battery",
        c_sources=(
            (bdir / "about_battery.c",)
            if with_header_battery
            else (cdir / "battery_pct.c", bdir / "about_battery.c")
        ),
        asm_sources=(bdir / "about_battery_hooks.S",),
        include_dirs=(cdir,),
        defines=("ABOUT_BATTERY_WITH_HEADER_BATTERY",) if with_header_battery else (),
        keep_symbols=tuple(keep_syms),
        branch_hooks=(
            ()
            if with_header_battery
            else (
                BranchHook(0x071710, 0xE3A07000, "about_battery_get_prop_hook", "b"),
                BranchHook(0x099DB8, 0xEA00FBB2, "about_battery_notify_hook", "b"),
            )
        ),
        resource_mutator=mutate_about_battery_resources,
    )


def build_play_next_feature(
    with_gapless: bool = False,
    with_media_filter: bool = False,
    with_queue_actions: bool = False,
    with_browse_actions: bool = False,
    with_artist_chrono: bool = False,
    with_browse_backstack: bool = False,
    with_up_next: bool = False,
    with_playlist_actions: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 track-list Hold-Center Play Next."""
    defines: list[str] = []
    keep_syms = ["play_next_dispatch"]
    if with_gapless:
        defines.append("PLAY_NEXT_WITH_GAPLESS")
    if with_media_filter:
        defines.append("PLAY_NEXT_WITH_MEDIA_FILTER")
    if with_queue_actions:
        defines.append("PLAY_NEXT_WITH_QUEUE_ACTIONS")
    if with_browse_actions:
        defines.append("PLAY_NEXT_WITH_BROWSE_ACTIONS")
        if with_browse_backstack:
            defines.append("PLAY_NEXT_WITH_BROWSE_BACKSTACK")
    if with_artist_chrono:
        defines.append("PLAY_NEXT_WITH_ARTIST_CHRONO")
    if with_up_next:
        defines.append("PLAY_NEXT_WITH_UP_NEXT")
        keep_syms.append("play_next_detach_otg_queue")
    if with_playlist_actions:
        defines.append("PLAY_NEXT_WITH_PLAYLIST_ACTIONS")
        if "play_next_detach_otg_queue" not in keep_syms:
            keep_syms.append("play_next_detach_otg_queue")
    return FeatureSpec(
        name="play_next",
        c_sources=(PATCHES_DIR / "play_next" / "play_next.c",),
        defines=tuple(defines),
        keep_symbols=tuple(keep_syms),
        ptr_edits=(PtrEdit(0x1C7EDC, 0x000ABD98, "play_next_dispatch"),),
        resource_mutator=mutate_play_next_resources,
    )


def build_queue_actions_feature() -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 Play Last & Album-list Hold-Center queue actions."""
    return FeatureSpec(
        name="queue_actions",
        resource_mutator=mutate_queue_actions_resources,
    )


def build_playlist_actions_feature() -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 Music->Playlists Hold-Center action sheet."""
    return FeatureSpec(
        name="playlist_actions",
        resource_mutator=mutate_playlist_actions_resources,
    )


def build_browse_actions_feature() -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 Track/OTG/Album Hold-Center Browse Album & Artist."""
    return FeatureSpec(
        name="browse_actions",
        resource_mutator=mutate_browse_actions_resources,
    )


def build_header_battery_feature(
    with_about_battery: bool = False,
    with_skip_guard: bool = False,
    with_media_actions: bool = False,
    with_alarm_light: bool = False,
    with_volume_limit: bool = False,
    with_jack_resume: bool = False,
    with_hw_tone: bool = False,
    with_artist_chrono: bool = False,
    with_iem_audio: bool = False,
    with_bt_accessory: bool = False,
    with_display_opts: bool = False,
    with_stopwatch: bool = False,
    with_screensaver: bool = False,
    with_screen_lock: bool = False,
    with_hold_menu: bool = False,
    with_lyrics: bool = False,
    with_search: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 live header-bar battery percentage."""
    hdir = PATCHES_DIR / "header_battery"
    defines: list[str] = []
    if with_about_battery:
        defines.append("HEADER_BATTERY_NEXT_ABOUT_BATTERY")
    if with_skip_guard:
        defines.append("HEADER_BATTERY_NEXT_SKIP_GUARD")
    elif with_media_actions:
        defines.append("HEADER_BATTERY_NEXT_MEDIA_ACTIONS")
    elif with_alarm_light:
        defines.append("HEADER_BATTERY_NEXT_ALARM_LIGHT")
    elif with_volume_limit:
        defines.append("HEADER_BATTERY_NEXT_VOLUME_LIMIT")
    branch_hooks = [
        BranchHook(0x03BEB4, 0xE92D4038, "header_battery_select_hook", "b"),
        BranchHook(0x0DA800, 0xE92D40F8, "header_battery_update_all_hook", "b"),
        BranchHook(0x099D4C, 0xE92D4010, "header_battery_notify_entry_hook", "b"),
        BranchHook(0x099DB8, 0xEA00FBB2, "header_battery_notify_tail_hook", "b"),
        BranchHook(0x071710, 0xE3A07000, "header_battery_media_get_hook", "b"),
    ]
    if (
        not with_jack_resume
        and not with_hw_tone
        and not with_artist_chrono
        and not with_iem_audio
        and not with_bt_accessory
        and not with_display_opts
        and not with_stopwatch
        and not with_screensaver
        and not with_screen_lock
        and not with_hold_menu
        and not with_lyrics
        and not with_search
    ):
        branch_hooks.extend([
            BranchHook(0x070A30, 0xE3A00000, "header_battery_settings_get_hook", "b"),
            BranchHook(0x0C5EA8, 0xE3A08000, "header_battery_settings_set_hook", "b"),
        ])
    cdir = PATCHES_DIR / "common"
    keep_syms = [
        "header_battery_select_hook",
        "header_battery_update_all_hook",
        "header_battery_update_all",
        "header_battery_notify_entry_hook",
        "header_battery_notify_tail_hook",
        "header_battery_media_get_hook",
        "header_battery_settings_get_hook",
        "header_battery_settings_set_hook",
        "header_battery_select",
        "header_battery_poll_gate",
        "header_battery_is_enabled",
        "header_battery_format",
        "header_battery_set",
        "g_batt_state",
        "batt_adc_q4_to_pct",
        "batt_pct_get_state",
        "batt_pct_poll_sample",
        "batt_pct_get_current",
    ]
    if with_about_battery:
        keep_syms.extend(["header_battery_about_show_row", "header_battery_sync_about"])
    return FeatureSpec(
        name="header_battery",
        c_sources=(cdir / "battery_pct.c", hdir / "header_battery.c"),
        asm_sources=(hdir / "header_battery_hooks.S",),
        include_dirs=(cdir,),
        defines=tuple(defines),
        keep_symbols=tuple(keep_syms),
        branch_hooks=tuple(branch_hooks),
        resource_mutator=lambda comp, _ab=with_about_battery: mutate_header_battery_resources(
            comp, with_about_battery=_ab
        ),
    )


def build_sleep_eot_feature(
    with_gapless: bool = False,
    with_bt_accessory: bool = False,
    with_up_next: bool = False,
    with_lyrics: bool = False,
    with_screensaver: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 End-of-Track Sleep Timer."""
    sdir = PATCHES_DIR / "sleep_eot"
    branch_hooks = [
        BranchHook(0x0705AC, 0xE1510000, "sleep_eot_settings_get_hook", "b"),
        BranchHook(0x0C5A40, 0xE1D500B0, "sleep_eot_settings_set_hook", "b"),
        BranchHook(0x08549C, 0xEB00735F, "sleep_eot_early_advance_hook", "bl"),
        BranchHook(0x0854DC, 0xEB00734F, "sleep_eot_eof_advance_hook", "bl"),
    ]
    if not with_bt_accessory:
        branch_hooks.insert(2, BranchHook(0x0CA444, 0xE92D4010, "sleep_eot_do_sleep_hook", "b"))
    keep_syms = [
        "sleep_eot_settings_get_hook",
        "sleep_eot_settings_set_hook",
        "sleep_eot_do_sleep_hook",
        "sleep_eot_early_advance_hook",
        "sleep_eot_eof_advance_hook",
        "sleep_eot_settings_set",
        "sleep_eot_on_natural_eof",
        "g_sleep_eot_armed",
    ]
    if with_gapless:
        branch_hooks.append(BranchHook(0x085330, 0xE1A00006, "sleep_eot_monitor_hook", "bl"))
        keep_syms.append("sleep_eot_monitor_hook")
    defines: list[str] = []
    if with_gapless:
        defines.append("SLEEP_EOT_WITH_GAPLESS")
    if with_screensaver and not with_bt_accessory:
        defines.append("SLEEP_EOT_WITH_SCREENSAVER")
    if with_up_next and not with_bt_accessory:
        defines.append("SLEEP_EOT_WITH_UP_NEXT")
    if with_lyrics and not with_bt_accessory:
        defines.append("SLEEP_EOT_WITH_LYRICS")
    return FeatureSpec(
        name="sleep_eot",
        c_sources=(sdir / "sleep_eot.c",),
        asm_sources=(sdir / "sleep_eot_hooks.S",),
        defines=tuple(defines),
        keep_symbols=tuple(keep_syms),
        branch_hooks=tuple(branch_hooks),
        resource_mutator=mutate_sleep_eot_resources,
    )


def build_media_restart_feature() -> FeatureSpec:
    """Return the modular FeatureSpec for Spoken-Word Now Playing Start Over (0:00 seek + bookmark reset)."""
    return FeatureSpec(
        name="media_restart",
        c_sources=(PATCHES_DIR / "media_restart" / "media_restart.c",),
        keep_symbols=("media_restart_artist",),
        ptr_edits=(PtrEdit(0x1C7EBC, 0x000BEAFC, "media_restart_artist"),),
        resource_mutator=mutate_media_restart_resources,
    )


def build_jack_resume_feature(
    with_header_battery: bool = False,
    with_skip_guard: bool = False,
    with_media_actions: bool = False,
    with_alarm_light: bool = False,
    with_volume_limit: bool = False,
    with_hw_tone: bool = False,
    with_artist_chrono: bool = False,
    with_iem_audio: bool = False,
    with_bt_accessory: bool = False,
    with_display_opts: bool = False,
    with_stopwatch: bool = False,
    with_screensaver: bool = False,
    with_screen_lock: bool = False,
    with_hold_menu: bool = False,
    with_lyrics: bool = False,
    with_search: bool = False,
    with_gapless: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for 3-state Headphone Jack Mode & auto-resume."""
    jdir = PATCHES_DIR / "jack_resume"
    defines: list[str] = []
    if with_gapless:
        defines.append("JACK_RESUME_WITH_GAPLESS")
    if with_header_battery:
        defines.append("JACK_RESUME_NEXT_HEADER_BATTERY")
    elif with_skip_guard:
        defines.append("JACK_RESUME_NEXT_SKIP_GUARD")
    elif with_media_actions:
        defines.append("JACK_RESUME_NEXT_MEDIA_ACTIONS")
    elif with_alarm_light:
        defines.append("JACK_RESUME_NEXT_ALARM_LIGHT")
    elif with_volume_limit:
        defines.append("JACK_RESUME_NEXT_VOLUME_LIMIT")
    branch_hooks = [
        BranchHook(0x07AA6C, 0xE92D4010, "jack_resume_jack_hook", "b"),
        BranchHook(0x0A2E00, 0xE92D40F8, "jack_resume_toggle_pause_hook", "b"),
        BranchHook(0x0A2EC0, 0xE92D4FF0, "jack_resume_play_item_hook", "b"),
        BranchHook(0x0A410C, 0xE92D4038, "jack_resume_stop_hook", "b"),
        BranchHook(0x14FD94, 0xEBFEDAB1, "jack_resume_monitor_hook", "b"),
        BranchHook(0x14FDE0, 0xEBFD279F, "jack_resume_post_hook", "bl"),
        BranchHook(0x07D0D4, 0xEBFF0672, "jack_resume_reconcile_hook", "bl"),
    ]
    if (
        not with_hw_tone
        and not with_artist_chrono
        and not with_iem_audio
        and not with_bt_accessory
        and not with_display_opts
        and not with_stopwatch
        and not with_screensaver
        and not with_screen_lock
        and not with_hold_menu
        and not with_lyrics
        and not with_search
    ):
        branch_hooks.extend([
            BranchHook(0x070A30, 0xE3A00000, "jack_resume_settings_get_hook", "b"),
            BranchHook(0x0C5EA8, 0xE3A08000, "jack_resume_settings_set_hook", "b"),
        ])
    return FeatureSpec(
        name="jack_resume",
        c_sources=(jdir / "jack_resume.c",),
        asm_sources=(jdir / "jack_resume_hooks.S",),
        defines=tuple(defines),
        keep_symbols=(
            "jack_resume_jack_hook",
            "jack_resume_toggle_pause_hook",
            "jack_resume_play_item_hook",
            "jack_resume_stop_hook",
            "jack_resume_monitor_hook",
            "jack_resume_post_hook",
            "jack_resume_reconcile_hook",
            "jack_resume_settings_get_hook",
            "jack_resume_settings_set_hook",
            "jack_resume_debounce",
            "jack_resume_post_sensor",
            "jack_resume_on_jack",
            "jack_resume_reconcile",
            "jack_resume_set",
            "g_jack_paused",
        ),
        branch_hooks=tuple(branch_hooks),
        resource_mutator=mutate_jack_resume_resources,
    )


def build_np_spoken_meta_feature(with_up_next: bool = False) -> FeatureSpec:
    """Return the modular FeatureSpec for Podcast release dates & Audiobook chapter/part metadata."""
    ndir = PATCHES_DIR / "np_spoken_meta"
    return FeatureSpec(
        name="np_spoken_meta",
        c_sources=(ndir / "np_spoken_meta.c",),
        asm_sources=(ndir / "np_spoken_meta_hooks.S",),
        defines=("NP_META_WITH_UP_NEXT",) if with_up_next else (),
        keep_symbols=(
            "np_meta_line2_hook",
            "np_meta_line3_hook",
            "np_meta_counter_hook",
            "np_meta_refresh_hook",
            "np_format_hfs_date",
            "np_meta_fill_counter",
            "np_meta_fill_line2",
            "np_meta_fill_line3",
            "np_meta_on_refresh",
            "g_np_meta",
        ),
        branch_hooks=(
            BranchHook(0x0714C8, 0xE2851E40, "np_meta_line2_hook", "b"),
            BranchHook(0x0714D8, 0xE2851E40, "np_meta_line3_hook", "b"),
            BranchHook(0x07154C, 0xEBFFE176, "np_meta_counter_hook", "b"),
            BranchHook(0x0CAAE0, 0xE92D4038, "np_meta_refresh_hook", "b"),
        ),
        insn_edits=(
            InsnEdit(0x08D57C, 0x13100001, "tstne r0, #0x11"),
            InsnEdit(0x0D9524, 0x0A000003, "b 0x000D9538"),
        ),
        resource_mutator=mutate_np_spoken_meta_resources,
    )


def build_hw_tone_feature(
    with_jack_resume: bool = False,
    with_header_battery: bool = False,
    with_skip_guard: bool = False,
    with_media_actions: bool = False,
    with_alarm_light: bool = False,
    with_volume_limit: bool = False,
    with_artist_chrono: bool = False,
    with_iem_audio: bool = False,
    with_bt_accessory: bool = False,
    with_display_opts: bool = False,
    with_stopwatch: bool = False,
    with_screensaver: bool = False,
    with_screen_lock: bool = False,
    with_hold_menu: bool = False,
    with_lyrics: bool = False,
    with_search: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for PP5022 COP Shelving Biquad EQ & zero-clipping Tone Control."""
    hdir = PATCHES_DIR / "hw_tone"
    defines: list[str] = []
    if with_iem_audio:
        defines.append("HW_TONE_WITH_IEM_AUDIO")
    if with_bt_accessory:
        defines.append("HW_TONE_WITH_BT_ACC")
    if with_artist_chrono:
        defines.append("HW_TONE_NEXT_PREFS_ARTIST_CHRONO")
    elif with_volume_limit:
        defines.append("HW_TONE_NEXT_PREFS_VOLUME_LIMIT")
    if with_jack_resume:
        defines.append("HW_TONE_NEXT_JACK_RESUME")
    elif with_header_battery:
        defines.append("HW_TONE_NEXT_HEADER_BATTERY")
    elif with_skip_guard:
        defines.append("HW_TONE_NEXT_SKIP_GUARD")
    elif with_media_actions:
        defines.append("HW_TONE_NEXT_MEDIA_ACTIONS")
    elif with_alarm_light:
        defines.append("HW_TONE_NEXT_ALARM_LIGHT")
    elif with_volume_limit:
        defines.append("HW_TONE_NEXT_VOLUME_LIMIT")
    branch_hooks = [
        BranchHook(0x151424, 0xEBFB3E19, "hw_tone_pcm_hook", "bl"),
        BranchHook(0x14E8B8, 0xE92D4070, "hw_tone_output_stop_hook", "b"),
        BranchHook(0x13B504, 0xE59F1010, "hw_tone_reset_outptrs_hook", "b"),
    ]
    if not with_iem_audio and not with_bt_accessory and not with_display_opts and not with_screensaver and not with_screen_lock and not with_hold_menu:
        branch_hooks.extend([
            BranchHook(0x0AF228, 0xE8BD8070, "hw_tone_prefs_load_hook", "b"),
            BranchHook(0x088CCC, 0xE8BD8038, "hw_tone_prefs_reset_hook", "b"),
        ])
    if (
        not with_artist_chrono
        and not with_iem_audio
        and not with_bt_accessory
        and not with_display_opts
        and not with_stopwatch
        and not with_screensaver
        and not with_screen_lock
        and not with_hold_menu
        and not with_lyrics
        and not with_search
    ):
        branch_hooks.extend([
            BranchHook(0x070A30, 0xE3A00000, "hw_tone_settings_get_hook", "b"),
            BranchHook(0x0C5EA8, 0xE3A08000, "hw_tone_settings_set_hook", "b"),
        ])
    return FeatureSpec(
        name="hw_tone",
        c_sources=(hdir / "hw_tone.c",),
        asm_sources=(hdir / "hw_tone_hooks.S", hdir / "hw_tone_dsp.S"),
        defines=tuple(defines),
        keep_symbols=(
            "hw_tone_pcm_hook",
            "hw_tone_output_stop_hook",
            "hw_tone_reset_outptrs_hook",
            "hw_tone_prefs_load_hook",
            "hw_tone_prefs_reset_hook",
            "hw_tone_settings_get_hook",
            "hw_tone_settings_set_hook",
            "hw_tone_sync_prefs",
            "hw_tone_process_pcm",
            "hw_tone_get",
            "hw_tone_get_preset_bmap",
            "hw_tone_is_preset_active",
            "hw_tone_set",
            "hw_tone_biquad_ch",
            "hw_tone_biquad_mono",
            "hw_tone_shelf1_ch",
            "hw_tone_adaptive_ch",
            "hw_tone_adaptive_mono",
            "g_tone_bank",
            "g_tone_cfg",
            "g_tone_reset_seq",
            "g_tone_state",
        ),
        branch_hooks=tuple(branch_hooks),
        insn_edits=(
            InsnEdit(0x049C14, 0xE5D018E8, "mov r1, #0"),
            InsnEdit(0x0A3C4C, 0xE2010001, "mov r0, #0"),
            InsnEdit(0x0A3C58, 0xE00000A1, "mov r0, #0"),
            InsnEdit(0x0A3CBC, 0xE92D41F0, "b 0x000A3C34"),
        ),
        resource_mutator=mutate_hw_tone_resources,
    )


def build_artist_chrono_feature(
    with_media_filter: bool = False,
    with_letters_scroll: bool = False,
    with_disc_headings: bool = False,
    with_hw_tone: bool = False,
    with_jack_resume: bool = False,
    with_header_battery: bool = False,
    with_skip_guard: bool = False,
    with_media_actions: bool = False,
    with_alarm_light: bool = False,
    with_volume_limit: bool = False,
    with_iem_audio: bool = False,
    with_bt_accessory: bool = False,
    with_display_opts: bool = False,
    with_stopwatch: bool = False,
    with_screensaver: bool = False,
    with_screen_lock: bool = False,
    with_hold_menu: bool = False,
    with_lyrics: bool = False,
    with_search: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 chronological Artist albums & All-songs ordering."""
    adir = PATCHES_DIR / "artist_chrono"
    defines: list[str] = []
    if with_media_filter:
        defines.append("ARTIST_CHRONO_WITH_MEDIA_FILTER")
    if with_letters_scroll:
        defines.append("ARTIST_CHRONO_WITH_LETTERS_SCROLL")
        if with_disc_headings:
            defines.append("ARTIST_CHRONO_WHEEL_NEXT_DISCS")
    if with_volume_limit:
        defines.append("ARTIST_CHRONO_NEXT_PREFS_VOLUME_LIMIT")
    if with_hw_tone:
        defines.append("ARTIST_CHRONO_NEXT_HW_TONE")
    elif with_jack_resume:
        defines.append("ARTIST_CHRONO_NEXT_JACK_RESUME")
    elif with_header_battery:
        defines.append("ARTIST_CHRONO_NEXT_HEADER_BATTERY")
    elif with_skip_guard:
        defines.append("ARTIST_CHRONO_NEXT_SKIP_GUARD")
    elif with_media_actions:
        defines.append("ARTIST_CHRONO_NEXT_MEDIA_ACTIONS")
    elif with_alarm_light:
        defines.append("ARTIST_CHRONO_NEXT_ALARM_LIGHT")
    elif with_volume_limit:
        defines.append("ARTIST_CHRONO_NEXT_VOLUME_LIMIT")

    branch_hooks = [
        BranchHook(0x048F58, 0xEB023C84, "artist_chrono_album_index_hook", "bl"),
        BranchHook(0x04A7DC, 0xEB023663, "artist_chrono_songs_index_hook", "bl"),
        BranchHook(0x047980, 0xE92D4FFF, "artist_chrono_copy_matching_hook", "b"),
        BranchHook(0x0463F8, 0xE92D4FF8, "artist_chrono_copy_nth_hook", "b"),
    ]
    if not with_iem_audio and not with_bt_accessory and not with_display_opts and not with_stopwatch and not with_screensaver and not with_screen_lock and not with_hold_menu and not with_lyrics and not with_search:
        branch_hooks.extend([
            BranchHook(0x070A30, 0xE3A00000, "artist_chrono_settings_get_hook", "b"),
            BranchHook(0x0C5EA8, 0xE3A08000, "artist_chrono_settings_set_hook", "b"),
        ])
    if not with_hw_tone and not with_iem_audio and not with_bt_accessory and not with_display_opts and not with_screensaver and not with_screen_lock and not with_hold_menu:
        branch_hooks.extend([
            BranchHook(0x0AF228, 0xE8BD8070, "artist_chrono_prefs_load_hook", "b"),
            BranchHook(0x088CCC, 0xE8BD8038, "artist_chrono_prefs_reset_hook", "b"),
        ])
    keep_syms = [
        "artist_chrono_album_index_hook",
        "artist_chrono_songs_index_hook",
        "artist_chrono_copy_matching_hook",
        "artist_chrono_copy_nth_hook",
        "artist_chrono_settings_get_hook",
        "artist_chrono_settings_set_hook",
        "artist_chrono_prefs_load_hook",
        "artist_chrono_prefs_reset_hook",
        "artist_chrono_sort_album_index",
        "artist_chrono_sort_songs_index",
        "artist_chrono_copy_matching",
        "artist_chrono_copy_nth",
        "artist_chrono_is_all_songs",
        "artist_chrono_nth_song",
        "artist_chrono_set",
    ]
    if with_letters_scroll:
        branch_hooks.append(BranchHook(0x0824F0, 0xE3550000, "artist_chrono_wheel_hook", "b"))
        keep_syms.extend(["artist_chrono_wheel_hook", "artist_chrono_should_bypass_letters"])

    return FeatureSpec(
        name="artist_chrono",
        c_sources=(adir / "artist_chrono.c",),
        asm_sources=(adir / "artist_chrono_hooks.S",),
        defines=tuple(defines),
        keep_symbols=tuple(keep_syms),
        branch_hooks=tuple(branch_hooks),
        resource_mutator=mutate_artist_chrono_resources,
    )


def build_browse_backstack_feature(
    with_screen_lock: bool = False,
    with_screensaver: bool = False,
    with_search: bool = False,
    with_lyrics: bool = False,
    with_stopwatch: bool = False,
    with_np_actions: bool = False,
    with_gapless: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 single-detour browse backstack restore."""
    bdir = PATCHES_DIR / "browse_backstack"
    bb_defs: list[str] = []
    if with_gapless:
        bb_defs.append("BB_WITH_GAPLESS")
    if with_screen_lock:
        bb_defs.append("BB_WITH_SCREEN_LOCK")
    if with_screensaver:
        bb_defs.append("BB_WITH_SCREENSAVER")
    if with_search:
        bb_defs.append("BB_WITH_SEARCH")
    if with_lyrics:
        bb_defs.append("BB_WITH_LYRICS")
    if with_stopwatch:
        bb_defs.append("BB_WITH_STOPWATCH")
    if with_np_actions:
        bb_defs.append("BB_WITH_NP_ACTIONS")
    if with_screen_lock or with_screensaver or with_search or with_lyrics or with_stopwatch or with_np_actions:
        bb_defs.append("BB_WITH_MODAL_MASK")
    return FeatureSpec(
        name="browse_backstack",
        c_sources=(bdir / "browse_backstack.c",),
        asm_sources=(bdir / "browse_backstack_hooks.S",),
        defines=tuple(bb_defs),
        keep_symbols=(
            "bb_pop_pre_trampoline",
            "bb_pop_post_trampoline",
            "bb_query_clear_all_trampoline",
            "bb_same_view_trampoline",
            "browse_backstack_is_active",
            "bb_capture_before_browse",
            "bb_discard_snap",
            "bb_unwind_to_detour_base",
            "bb_reset_dest_list",
            "bb_reset_all",
            "bb_on_pop_pre",
            "bb_on_pop_post",
            "g_browse_snap",
            "g_bb_pending",
        ),
        branch_hooks=(
            BranchHook(0x0A4F10, 0xE5940104, "bb_pop_pre_trampoline", "bl"),
            BranchHook(0x0A4F7C, 0xE1A01006, "bb_pop_post_trampoline", "bl"),
            BranchHook(0x0CC988, 0xE92D40F8, "bb_query_clear_all_trampoline", "b"),
            BranchHook(0x0D59B0, 0xE1A06000, "bb_same_view_trampoline", "b"),
        ),
        resource_mutator=mutate_browse_backstack_resources,
    )


def build_up_next_feature(
    with_gapless: bool = False,
    with_skip_shuffle: bool = False,
    with_np_spoken_meta: bool = False,
    with_stopwatch: bool = False,
    with_pomodoro: bool = False,
    with_bt_accessory: bool = False,
    with_sleep_eot: bool = False,
    with_screen_lock: bool = False,
    with_screensaver: bool = False,
    with_lyrics: bool = False,
    with_search: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 Live Playing Queue viewer & queue editor."""
    udir = PATCHES_DIR / "up_next"
    defines: list[str] = []
    if with_gapless:
        defines.append("UP_NEXT_WITH_GAPLESS")
    if with_skip_shuffle:
        defines.append("UP_NEXT_WITH_SKIP_SHUFFLE")
    if with_np_spoken_meta:
        defines.append("UP_NEXT_WITH_NP_SPOKEN_META")
    if with_bt_accessory:
        defines.append("UP_NEXT_WITH_BT_ACCESSORY")
    if with_sleep_eot:
        defines.append("UP_NEXT_WITH_SLEEP_EOT")
    if with_screensaver and not with_bt_accessory and not with_sleep_eot:
        defines.append("UP_NEXT_WITH_SCREENSAVER")
    if with_lyrics and not with_bt_accessory and not with_sleep_eot:
        defines.append("UP_NEXT_WITH_LYRICS")

    keep_syms = [
        "up_next_get_prop_hook",
        "up_next_get_indexed_prop_hook",
        "up_next_ui_refresh_hook",
        "up_next_get_prop",
        "up_next_get_indexed_prop",
        "up_next_on_track_changed",
        "up_next_on_progress_tick",
        "up_next_on_playback_active",
        "up_next_on_sleep",
        "up_next_ui_event",
        "up_next_dispatch",
        "g_up_next",
    ]
    branch_hooks = [
        BranchHook(0x070FA8, 0xE92D43F0, "up_next_get_prop_hook", "b"),
        BranchHook(0x06C350, 0xE92D41F0, "up_next_get_indexed_prop_hook", "b"),
        BranchHook(0x0D96CC, 0xE1A00004, "up_next_ui_refresh_hook", "b"),
    ]
    if not with_np_spoken_meta:
        keep_syms.append("up_next_tick_hook")
        branch_hooks.append(BranchHook(0x0CAAE0, 0xE92D4038, "up_next_tick_hook", "b"))
    if not with_bt_accessory and not with_sleep_eot:
        keep_syms.append("up_next_do_sleep_hook")
        branch_hooks.append(BranchHook(0x0CA444, 0xE92D4010, "up_next_do_sleep_hook", "b"))

    rel_vtable_edits: list[RelVtableEdit] = []
    if not with_stopwatch and not with_pomodoro and not with_screen_lock and not with_screensaver and not with_lyrics and not with_search:
        defines.append("UP_NEXT_OWN_UI_EVENT")
        rel_vtable_edits.append(
            RelVtableEdit(0x0257D0, 0x0257AC, 0x000571A8, "up_next_ui_event")
        )

    return FeatureSpec(
        name="up_next",
        c_sources=(udir / "up_next.c",),
        asm_sources=(udir / "up_next_hooks.S",),
        defines=tuple(defines),
        keep_symbols=tuple(keep_syms),
        branch_hooks=tuple(branch_hooks),
        rel_vtable_edits=tuple(rel_vtable_edits),
        resource_mutator=mutate_up_next_resources,
    )


def build_skip_shuffle_feature(with_media_filter: bool = False) -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 iTunesDB mhit+0xA5 Skip When Shuffling."""
    sdir = PATCHES_DIR / "skip_shuffle"
    extra_keep = () if with_media_filter else ("skip_shuffle_mhit_hook",)
    extra_hooks = (
        ()
        if with_media_filter
        else (BranchHook(0x0B05E8, 0xE5C400A6, "skip_shuffle_mhit_hook", "b"),)
    )
    return FeatureSpec(
        name="skip_shuffle",
        c_sources=(sdir / "skip_shuffle.c",),
        asm_sources=(sdir / "skip_shuffle_hooks.S",),
        defines=("SKIP_SHUFFLE_WITH_MEDIA_FILTER",) if with_media_filter else (),
        keep_symbols=(
            "skip_shuffle_elig_hook",
            "skip_shuffle_stock_elig",
            "skip_shuffle_pick_hook",
            "skip_shuffle_pick_initial",
            *extra_keep,
        ),
        branch_hooks=(
            BranchHook(0x0A4D28, 0xE92D4010, "skip_shuffle_elig_hook", "b"),
            BranchHook(0x0A16F0, 0xE1B05000, "skip_shuffle_pick_hook", "b"),
            *extra_hooks,
        ),
    )


def build_smart_scrobble_feature() -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 Path A scrub-proof smart scrobble."""
    sdir = PATCHES_DIR / "smart_scrobble"
    return FeatureSpec(
        name="smart_scrobble",
        c_sources=(sdir / "smart_scrobble.c",),
        asm_sources=(sdir / "smart_scrobble_hooks.S",),
        keep_symbols=(
            "smart_scrobble_tick_hook",
            "smart_scrobble_eof_entry_hook",
            "smart_scrobble_eof_tail_hook",
            "smart_scrobble_seek_hook",
            "smart_scrobble_play_hook",
            "smart_scrobble_on_tick",
            "smart_scrobble_on_eof_pre",
            "smart_scrobble_on_seek",
            "smart_scrobble_on_play_start",
            "g_smart_scrobble",
        ),
        branch_hooks=(
            BranchHook(0x085154, 0x0B015663, "smart_scrobble_tick_hook", "bleq"),
            BranchHook(0x0A2220, 0xE92D40F8, "smart_scrobble_eof_entry_hook", "b"),
            BranchHook(0x0A22EC, 0xE3500000, "smart_scrobble_eof_tail_hook", "b"),
            BranchHook(0x0A3FC8, 0xE1A00005, "smart_scrobble_seek_hook", "b"),
            BranchHook(0x0A2FF0, 0xE590126C, "smart_scrobble_play_hook", "b"),
        ),
    )


def build_iem_audio_feature(
    with_artist_chrono: bool = False,
    with_hw_tone: bool = False,
    with_jack_resume: bool = False,
    with_header_battery: bool = False,
    with_skip_guard: bool = False,
    with_media_actions: bool = False,
    with_alarm_light: bool = False,
    with_volume_limit: bool = False,
    with_bt_accessory: bool = False,
    with_display_opts: bool = False,
    with_stopwatch: bool = False,
    with_screensaver: bool = False,
    with_screen_lock: bool = False,
    with_hold_menu: bool = False,
    with_lyrics: bool = False,
    with_search: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 WM8711LG + PP5022 COP Audio Output engine."""
    idir = PATCHES_DIR / "iem_audio"
    defines: list[str] = []
    if with_volume_limit:
        defines.append("IEM_WITH_VOLUME_LIMIT")
    if with_bt_accessory:
        defines.append("IEM_WITH_BT_ACC")
    if with_hw_tone:
        defines.append("IEM_WITH_HW_TONE")
        defines.append("IEM_NEXT_HW_TONE_PREFS")
    elif with_artist_chrono:
        defines.append("IEM_NEXT_PREFS_ARTIST_CHRONO")
    elif with_volume_limit:
        defines.append("IEM_NEXT_PREFS_VOLUME_LIMIT")
    for cname, enabled in (
        ("ARTIST_CHRONO", with_artist_chrono),
        ("HW_TONE", with_hw_tone),
        ("JACK_RESUME", with_jack_resume),
        ("HEADER_BATTERY", with_header_battery),
        ("SKIP_GUARD", with_skip_guard),
        ("MEDIA_ACTIONS", with_media_actions),
        ("ALARM_LIGHT", with_alarm_light),
        ("VOLUME_LIMIT", with_volume_limit),
    ):
        if enabled:
            defines.append(f"IEM_NEXT_{cname}")
            break
    keep_syms = [
        "iem_audio_wm8711_vol_hook",
        "iem_audio_hp_init_hook",
        "iem_audio_hp_change_hook",
        "iem_audio_prefs_load_hook",
        "iem_audio_prefs_reset_hook",
        "iem_audio_settings_get_hook",
        "iem_audio_settings_set_hook",
        "iem_audio_wm8711_vol",
        "iem_audio_reapply_live",
        "iem_audio_process_pcm",
        "iem_audio_on_hp_change",
        "iem_audio_sync_prefs",
        "iem_audio_reset_prefs",
        "iem_audio_get",
        "iem_audio_set",
        "g_iem_desired_cfg",
        "g_iem_hp_plugged",
        "g_iem_prefs_raw",
        "g_iem_last_vol",
        "g_iem_str_buf",
    ]
    branch_hooks = [
        BranchHook(0x14FD78, 0xE5850004, "iem_audio_hp_init_hook", "bl"),
        BranchHook(0x14FDC0, 0xE5854004, "iem_audio_hp_change_hook", "bl"),
    ]
    if not with_bt_accessory:
        branch_hooks.insert(0, BranchHook(0x146440, 0xE92D407C, "iem_audio_wm8711_vol_hook", "b"))
    if not with_bt_accessory and not with_display_opts and not with_screensaver and not with_screen_lock and not with_hold_menu:
        branch_hooks.extend([
            BranchHook(0x0AF228, 0xE8BD8070, "iem_audio_prefs_load_hook", "b"),
            BranchHook(0x088CCC, 0xE8BD8038, "iem_audio_prefs_reset_hook", "b"),
        ])
    if not with_bt_accessory and not with_display_opts and not with_stopwatch and not with_screensaver and not with_screen_lock and not with_hold_menu and not with_lyrics and not with_search:
        branch_hooks.extend([
            BranchHook(0x070A30, 0xE3A00000, "iem_audio_settings_get_hook", "b"),
            BranchHook(0x0C5EA8, 0xE3A08000, "iem_audio_settings_set_hook", "b"),
        ])
    if with_hw_tone or with_bt_accessory:
        keep_syms.append("k_iem_hdb_q15")
    if not with_hw_tone:
        keep_syms.insert(1, "iem_audio_pcm_hook")
        pcm_idx = 0 if with_bt_accessory else 1
        branch_hooks.insert(pcm_idx, BranchHook(0x151424, 0xEBFB3E19, "iem_audio_pcm_hook", "bl"))
    return FeatureSpec(
        name="iem_audio",
        c_sources=(idir / "iem_audio.c",),
        asm_sources=(idir / "iem_audio_hooks.S",),
        defines=tuple(defines),
        keep_symbols=tuple(keep_syms),
        branch_hooks=tuple(branch_hooks),
        resource_mutator=mutate_iem_audio_resources,
    )


def build_bt_accessory_feature(
    with_iem_audio: bool = False,
    with_artist_chrono: bool = False,
    with_hw_tone: bool = False,
    with_jack_resume: bool = False,
    with_header_battery: bool = False,
    with_skip_guard: bool = False,
    with_media_actions: bool = False,
    with_alarm_light: bool = False,
    with_volume_limit: bool = False,
    with_sleep_eot: bool = False,
    with_display_opts: bool = False,
    with_stopwatch: bool = False,
    with_up_next: bool = False,
    with_screensaver: bool = False,
    with_screen_lock: bool = False,
    with_hold_menu: bool = False,
    with_lyrics: bool = False,
    with_search: bool = False,
    with_np_actions: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 30-pin Bluetooth adapter power & digital Line-Out volume."""
    bdir = PATCHES_DIR / "bt_accessory"
    defines: list[str] = []
    if with_iem_audio:
        defines.append("BT_ACC_WITH_IEM_AUDIO")
    if with_hw_tone:
        defines.append("BT_ACC_WITH_HW_TONE")
    if with_volume_limit:
        defines.append("BT_ACC_WITH_VOLUME_LIMIT")
    if with_sleep_eot:
        defines.append("BT_ACC_WITH_SLEEP_EOT")
    if with_up_next:
        defines.append("BT_ACC_WITH_UP_NEXT")
    if with_screensaver:
        defines.append("BT_ACC_WITH_SCREENSAVER")
    if with_screen_lock:
        defines.append("BT_ACC_WITH_SCREEN_LOCK")
    if with_np_actions:
        defines.append("BT_ACC_WITH_NP_ACTIONS")
    if with_lyrics:
        defines.append("BT_ACC_WITH_LYRICS")
    if not with_iem_audio and not with_hw_tone and with_artist_chrono:
        defines.append("BT_ACC_NEXT_PREFS_ARTIST_CHRONO")
    elif not with_iem_audio and not with_hw_tone and with_volume_limit:
        defines.append("BT_ACC_NEXT_PREFS_VOLUME_LIMIT")
    for cname, enabled in (
        ("IEM_AUDIO", with_iem_audio),
        ("ARTIST_CHRONO", with_artist_chrono),
        ("HW_TONE", with_hw_tone),
        ("JACK_RESUME", with_jack_resume),
        ("HEADER_BATTERY", with_header_battery),
        ("SKIP_GUARD", with_skip_guard),
        ("MEDIA_ACTIONS", with_media_actions),
        ("ALARM_LIGHT", with_alarm_light),
        ("VOLUME_LIMIT", with_volume_limit),
    ):
        if enabled:
            defines.append(f"BT_ACC_NEXT_{cname}")
            break
    keep_syms = [
        "bt_acc_power_hook",
        "bt_acc_do_sleep_hook",
        "bt_acc_deep_sleep_hook",
        "bt_acc_wake_hook",
        "bt_acc_wm8711_vol_hook",
        "bt_acc_prefs_load_hook",
        "bt_acc_prefs_reset_hook",
        "bt_acc_settings_get_hook",
        "bt_acc_settings_set_hook",
        "bt_acc_current_raw_vol",
        "bt_acc_on_vol_change",
        "bt_acc_refresh_lo",
        "bt_acc_sync_prefs",
        "bt_acc_reset_prefs",
        "bt_acc_on_sleep",
        "bt_acc_on_wake",
        "bt_acc_get",
        "bt_acc_set",
        "bt_acc_process_pcm",
        "g_bt_flags",
        "g_bt_lo_cfg",
    ]
    branch_hooks = [
        BranchHook(0x1054D8, 0xE92D4038, "bt_acc_power_hook", "b"),
        BranchHook(0x0CA444, 0xE92D4010, "bt_acc_do_sleep_hook", "b"),
        BranchHook(0x0CA2B4, 0xE92D4030, "bt_acc_deep_sleep_hook", "b"),
        BranchHook(0x0CC330, 0xEBFF3685, "bt_acc_wake_hook", "bl"),
        BranchHook(0x146440, 0xE92D407C, "bt_acc_wm8711_vol_hook", "b"),
    ]
    if not with_display_opts and not with_screensaver and not with_screen_lock and not with_hold_menu:
        branch_hooks.extend([
            BranchHook(0x0AF228, 0xE8BD8070, "bt_acc_prefs_load_hook", "b"),
            BranchHook(0x088CCC, 0xE8BD8038, "bt_acc_prefs_reset_hook", "b"),
        ])
    if not with_display_opts and not with_stopwatch and not with_screensaver and not with_screen_lock and not with_hold_menu and not with_lyrics and not with_search:
        branch_hooks.extend([
            BranchHook(0x070A30, 0xE3A00000, "bt_acc_settings_get_hook", "b"),
            BranchHook(0x0C5EA8, 0xE3A08000, "bt_acc_settings_set_hook", "b"),
        ])
    if not with_hw_tone and not with_iem_audio:
        keep_syms.append("bt_acc_pcm_hook")
        branch_hooks.append(BranchHook(0x151424, 0xEBFB3E19, "bt_acc_pcm_hook", "bl"))
    if not with_iem_audio:
        keep_syms.extend(["bt_acc_hp_init_hook", "bt_acc_hp_change_hook", "bt_acc_on_hp_change", "g_bt_hp_plugged"])
        branch_hooks.extend([
            BranchHook(0x14FD78, 0xE5850004, "bt_acc_hp_init_hook", "bl"),
            BranchHook(0x14FDC0, 0xE5854004, "bt_acc_hp_change_hook", "bl"),
        ])
    return FeatureSpec(
        name="bt_accessory",
        c_sources=(bdir / "bt_accessory.c",),
        asm_sources=(bdir / "bt_accessory_hooks.S",),
        defines=tuple(defines),
        keep_symbols=tuple(keep_syms),
        branch_hooks=tuple(branch_hooks),
        resource_mutator=mutate_bt_accessory_resources,
    )


def build_display_opts_feature(
    with_album_view: bool = False,
    with_menu_scroll: bool = False,
    with_bt_accessory: bool = False,
    with_iem_audio: bool = False,
    with_artist_chrono: bool = False,
    with_hw_tone: bool = False,
    with_jack_resume: bool = False,
    with_header_battery: bool = False,
    with_skip_guard: bool = False,
    with_media_actions: bool = False,
    with_alarm_light: bool = False,
    with_volume_limit: bool = False,
    with_stopwatch: bool = False,
    with_screensaver: bool = False,
    with_screen_lock: bool = False,
    with_hold_menu: bool = False,
    with_lyrics: bool = False,
    with_search: bool = False,
) -> FeatureSpec:
    """Return the internal FeatureSpec for Display Options (Now Playing 3/2-Line & 5-speed Text Speed)."""
    ddir = PATCHES_DIR / "display_opts"
    defines: list[str] = []
    if with_album_view:
        defines.append("DISPLAY_OPTS_WITH_ALBUM_VIEW")
    if with_menu_scroll:
        defines.append("DISPLAY_OPTS_WITH_MENU_SCROLL")
    for cname, enabled in (
        ("BT_ACC", with_bt_accessory),
        ("IEM_AUDIO", with_iem_audio),
        ("HW_TONE", with_hw_tone),
        ("ARTIST_CHRONO", with_artist_chrono),
        ("VOLUME_LIMIT", with_volume_limit),
    ):
        if enabled:
            defines.append(f"DISPLAY_OPTS_NEXT_PREFS_{cname}")
            break
    for cname, enabled in (
        ("BT_ACC", with_bt_accessory),
        ("IEM_AUDIO", with_iem_audio),
        ("ARTIST_CHRONO", with_artist_chrono),
        ("HW_TONE", with_hw_tone),
        ("JACK_RESUME", with_jack_resume),
        ("HEADER_BATTERY", with_header_battery),
        ("SKIP_GUARD", with_skip_guard),
        ("MEDIA_ACTIONS", with_media_actions),
        ("ALARM_LIGHT", with_alarm_light),
        ("VOLUME_LIMIT", with_volume_limit),
    ):
        if enabled:
            defines.append(f"DISPLAY_OPTS_NEXT_{cname}")
            break

    keep_syms = [
        "display_opts_prefs_load_hook",
        "display_opts_prefs_reset_hook",
        "display_opts_settings_get_hook",
        "display_opts_settings_set_hook",
        "display_opts_sync_prefs",
        "display_opts_reset_prefs",
        "display_opts_get",
        "display_opts_set",
        "g_display_opts",
    ]
    branch_hooks: list[BranchHook] = []
    if not with_screensaver and not with_screen_lock and not with_hold_menu:
        branch_hooks.extend([
            BranchHook(0x0AF228, 0xE8BD8070, "display_opts_prefs_load_hook", "b"),
            BranchHook(0x088CCC, 0xE8BD8038, "display_opts_prefs_reset_hook", "b"),
        ])
    if not with_stopwatch and not with_screensaver and not with_screen_lock and not with_hold_menu and not with_lyrics and not with_search:
        branch_hooks.extend([
            BranchHook(0x070A30, 0xE3A00000, "display_opts_settings_get_hook", "b"),
            BranchHook(0x0C5EA8, 0xE3A08000, "display_opts_settings_set_hook", "b"),
        ])
    if with_album_view:
        keep_syms.extend(["np_layout_init_hook", "np_layout_reload_hook", "np_layout_apply", "display_opts_on_view_ready"])
        branch_hooks.extend([
            BranchHook(0x0492D8, 0xE5940018, "np_layout_init_hook", "b"),
            BranchHook(0x0DC3D4, 0xE92D4010, "np_layout_reload_hook", "b"),
        ])
    if with_menu_scroll:
        keep_syms.extend(["menu_scroll_draw_hook", "menu_scroll_sched_hook", "display_opts_sched_menu"])
        branch_hooks.extend([
            BranchHook(0x05948C, 0xE92D43F0, "menu_scroll_draw_hook", "b"),
            BranchHook(0x0CB914, 0xE1A00005, "menu_scroll_sched_hook", "b"),
        ])
    return FeatureSpec(
        name="display_opts",
        c_sources=(ddir / "display_opts.c",),
        asm_sources=(ddir / "display_opts_hooks.S",),
        defines=tuple(defines),
        keep_symbols=tuple(keep_syms),
        branch_hooks=tuple(branch_hooks),
        resource_mutator=mutate_display_opts_resources,
    )


def build_i18n_feature() -> FeatureSpec:
    """Return the modular FeatureSpec for 1.4.1 multi-language localization (Scenario A3)."""
    return FeatureSpec(
        name="i18n",
        resource_mutator=mutate_i18n_resources,
    )


def build_settings_submenus_feature() -> FeatureSpec:
    """Return the pure-resource FeatureSpec for Settings Sound/Display/Playback submenus."""
    return FeatureSpec(
        name="settings_submenus",
        resource_mutator=mutate_settings_submenus_resources,
    )


def build_stopwatch_feature(
    with_pomodoro: bool = False,
    with_i18n: bool = False,
    with_display_opts: bool = False,
    with_bt_accessory: bool = False,
    with_iem_audio: bool = False,
    with_artist_chrono: bool = False,
    with_hw_tone: bool = False,
    with_jack_resume: bool = False,
    with_header_battery: bool = False,
    with_skip_guard: bool = False,
    with_media_actions: bool = False,
    with_alarm_light: bool = False,
    with_volume_limit: bool = False,
    with_up_next: bool = False,
    with_screensaver: bool = False,
    with_screen_lock: bool = False,
    with_hold_menu: bool = False,
    with_lyrics: bool = False,
    with_search: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for Phase 32A Extras -> Stopwatch & extensible Main Menu pin."""
    sdir = PATCHES_DIR / "stopwatch"
    defines: list[str] = []
    if with_pomodoro:
        defines.append("STOPWATCH_WITH_POMODORO")
    if with_up_next:
        defines.append("STOPWATCH_WITH_UP_NEXT")
    if with_screen_lock:
        defines.append("STOPWATCH_WITH_SCREEN_LOCK")
    if with_search:
        defines.append("STOPWATCH_WITH_SEARCH")
    if with_i18n:
        defines.append("ENABLE_I18N")
    for cname, enabled in (
        ("DISPLAY_OPTS", with_display_opts),
        ("BT_ACC", with_bt_accessory),
        ("IEM_AUDIO", with_iem_audio),
        ("ARTIST_CHRONO", with_artist_chrono),
        ("HW_TONE", with_hw_tone),
        ("JACK_RESUME", with_jack_resume),
        ("HEADER_BATTERY", with_header_battery),
        ("SKIP_GUARD", with_skip_guard),
        ("MEDIA_ACTIONS", with_media_actions),
        ("ALARM_LIGHT", with_alarm_light),
        ("VOLUME_LIMIT", with_volume_limit),
    ):
        if enabled:
            defines.append(f"STOPWATCH_NEXT_{cname}")
            break
    branch_hooks = [
        BranchHook(0x068840, 0xEA000043, "home_mask_ext_hook", "b"),
    ]
    if not with_screen_lock and not with_lyrics and not with_search:
        branch_hooks.append(BranchHook(0x08C678, 0xEB002D46, "stopwatch_dispatch", "bl"))
    if not with_screensaver and not with_screen_lock and not with_hold_menu and not with_lyrics and not with_search:
        branch_hooks.extend([
            BranchHook(0x070A30, 0xE3A00000, "stopwatch_settings_get_hook", "b"),
            BranchHook(0x0C5EA8, 0xE3A08000, "stopwatch_settings_set_hook", "b"),
        ])
    rel_vtable_edits: list[RelVtableEdit] = []
    if not with_screensaver and not with_screen_lock and not with_lyrics and not with_search:
        rel_vtable_edits.append(
            RelVtableEdit(0x0257D0, 0x0257AC, 0x000571A8, "stopwatch_ui_event")
        )
    if not with_lyrics and not with_search:
        rel_vtable_edits.append(
            RelVtableEdit(0x0212C4, 0x021260, 0x00037354, "stopwatch_bmpview_paint_hook")
        )
    return FeatureSpec(
        name="stopwatch",
        c_sources=(sdir / "stopwatch.c",),
        asm_sources=(sdir / "stopwatch_hooks.S",),
        defines=tuple(defines),
        keep_symbols=(
            "home_mask_ext_hook",
            "stopwatch_settings_get_hook",
            "stopwatch_settings_set_hook",
            "stopwatch_bmpview_paint_hook",
            "stopwatch_dispatch",
            "stopwatch_ui_event",
            "stopwatch_paint",
            "stopwatch_udivmod",
            "stopwatch_advance",
            "stopwatch_start_pause",
            "stopwatch_lap",
            "stopwatch_reset",
            "stopwatch_scroll",
            "stopwatch_format_cs",
            "stopwatch_on_disk_mode",
            "g_sw",
        ),
        branch_hooks=tuple(branch_hooks),
        rel_vtable_edits=tuple(rel_vtable_edits),
        resource_mutator=mutate_stopwatch_resources,
    )


def build_screen_lock_feature(
    with_i18n: bool = False,
    with_stopwatch: bool = False,
    with_pomodoro: bool = False,
    with_up_next: bool = False,
    with_display_opts: bool = False,
    with_bt_accessory: bool = False,
    with_iem_audio: bool = False,
    with_artist_chrono: bool = False,
    with_hw_tone: bool = False,
    with_jack_resume: bool = False,
    with_header_battery: bool = False,
    with_skip_guard: bool = False,
    with_media_actions: bool = False,
    with_alarm_light: bool = False,
    with_volume_limit: bool = False,
    with_browse_backstack: bool = False,
    with_hold_menu: bool = False,
    with_screensaver: bool = False,
    with_lyrics: bool = False,
    with_search: bool = False,
    with_np_actions: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for Phase 33 Extras -> Screen Lock."""
    ldir = PATCHES_DIR / "screen_lock"
    defines: list[str] = []
    if with_np_actions:
        defines.append("SL_WITH_NP_CTX_TIMEOUT")
    if with_i18n:
        defines.append("ENABLE_I18N")
    if with_stopwatch:
        defines.append("SL_WITH_STOPWATCH")
    if with_pomodoro:
        defines.append("SL_WITH_POMODORO")
    if with_up_next:
        defines.append("SL_WITH_UP_NEXT")
    if with_bt_accessory:
        defines.append("SL_WITH_BT_ACCESSORY")
    if with_browse_backstack:
        defines.append("SL_WITH_BROWSE_BACKSTACK")
    if with_screensaver:
        defines.append("SL_WITH_SCREENSAVER")
    if with_search:
        defines.append("SL_WITH_SEARCH")
    if with_lyrics:
        defines.append("SL_WITH_LYRICS")

    for cname, enabled in (
        ("SCREENSAVER", with_screensaver),
        ("DISPLAY_OPTS", with_display_opts),
        ("BT_ACC", with_bt_accessory),
        ("IEM_AUDIO", with_iem_audio),
        ("HW_TONE", with_hw_tone),
        ("ARTIST_CHRONO", with_artist_chrono),
        ("VOLUME_LIMIT", with_volume_limit),
    ):
        if enabled:
            defines.append(f"SL_NEXT_PREFS_{cname}")
            break

    for cname, enabled in (
        ("SCREENSAVER", with_screensaver),
        ("STOPWATCH", with_stopwatch),
        ("DISPLAY_OPTS", with_display_opts),
        ("BT_ACC", with_bt_accessory),
        ("IEM_AUDIO", with_iem_audio),
        ("ARTIST_CHRONO", with_artist_chrono),
        ("HW_TONE", with_hw_tone),
        ("JACK_RESUME", with_jack_resume),
        ("HEADER_BATTERY", with_header_battery),
        ("SKIP_GUARD", with_skip_guard),
        ("MEDIA_ACTIONS", with_media_actions),
        ("ALARM_LIGHT", with_alarm_light),
        ("VOLUME_LIMIT", with_volume_limit),
    ):
        if enabled:
            defines.append(f"SL_NEXT_{cname}")
            break

    for cname, enabled in (
        ("STOPWATCH", with_stopwatch),
        ("POMODORO", with_pomodoro),
        ("UP_NEXT", with_up_next),
    ):
        if enabled:
            defines.append(f"SL_NEXT_UI_{cname}")
            break

    keep_syms = [
        "screen_lock_prefs_load_hook",
        "screen_lock_prefs_reset_hook",
        "screen_lock_settings_get_hook",
        "screen_lock_settings_set_hook",
        "screen_lock_input_hook",
        "screen_lock_dispatch",
        "screen_lock_ui_event",
        "screen_lock_paint",
        "screen_lock_sync_prefs",
        "screen_lock_reset_prefs",
        "screen_lock_is_view_open",
        "screen_lock_try_push_pending",
        "screen_lock_maybe_arm_boot_timer",
        "screen_lock_on_db_loaded",
        "screen_lock_on_wake",
        "screen_lock_on_disk_mode",
        "screen_lock_on_event",
        "g_screen_locked",
        "g_sl",
    ]
    branch_hooks = []
    if not with_hold_menu:
        branch_hooks.extend([
            BranchHook(0x0AF228, 0xE8BD8070, "screen_lock_prefs_load_hook", "b"),
            BranchHook(0x088CCC, 0xE8BD8038, "screen_lock_prefs_reset_hook", "b"),
        ])
    if not with_hold_menu and not with_lyrics and not with_search:
        branch_hooks.extend([
            BranchHook(0x070A30, 0xE3A00000, "screen_lock_settings_get_hook", "b"),
            BranchHook(0x0C5EA8, 0xE3A08000, "screen_lock_settings_set_hook", "b"),
        ])
    branch_hooks.append(BranchHook(0x0A9658, 0xE92D4038, "screen_lock_input_hook", "b"))
    if not with_lyrics and not with_search:
        branch_hooks.append(BranchHook(0x08C678, 0xEB002D46, "screen_lock_dispatch", "bl"))
    rel_vtable_edits: list[RelVtableEdit] = []
    if not with_screensaver and not with_lyrics and not with_search:
        rel_vtable_edits.append(
            RelVtableEdit(0x0257D0, 0x0257AC, 0x000571A8, "screen_lock_ui_event")
        )
    if not with_stopwatch:
        keep_syms.extend(["screen_lock_home_mask_hook", "screen_lock_bmpview_paint_hook"])
        branch_hooks.append(BranchHook(0x068840, 0xEA000043, "screen_lock_home_mask_hook", "b"))
        if not with_lyrics and not with_search:
            rel_vtable_edits.append(
                RelVtableEdit(0x0212C4, 0x021260, 0x00037354, "screen_lock_bmpview_paint_hook")
            )
    keep_syms.append("screen_lock_window_draw_hook")
    if not with_screensaver:
        branch_hooks.append(BranchHook(0x0DB9E0, 0xE92D40F0, "screen_lock_window_draw_hook", "b"))
    keep_syms.append("screen_lock_restore_hook")
    branch_hooks.append(BranchHook(0x0CC2CC, 0xE59F1030, "screen_lock_restore_hook", "b"))
    if not with_bt_accessory:
        keep_syms.append("screen_lock_wake_hook")
        branch_hooks.append(BranchHook(0x0CC330, 0xEBFF3685, "screen_lock_wake_hook", "bl"))
    if not with_browse_backstack:
        keep_syms.append("screen_lock_unmount_hook")
        branch_hooks.append(BranchHook(0x0CC988, 0xE92D40F8, "screen_lock_unmount_hook", "b"))

    return FeatureSpec(
        name="screen_lock",
        c_sources=(ldir / "screen_lock.c",),
        asm_sources=(ldir / "screen_lock_hooks.S",),
        include_dirs=(ldir,),
        defines=tuple(defines),
        keep_symbols=tuple(keep_syms),
        branch_hooks=tuple(branch_hooks),
        rel_vtable_edits=tuple(rel_vtable_edits),
        resource_mutator=mutate_screen_lock_resources,
    )


def build_lyrics_feature(
    with_gapless: bool = False,
    with_hold_menu: bool = False,
    with_screen_lock: bool = False,
    with_screensaver: bool = False,
    with_stopwatch: bool = False,
    with_pomodoro: bool = False,
    with_up_next: bool = False,
    with_sleep_eot: bool = False,
    with_display_opts: bool = False,
    with_bt_accessory: bool = False,
    with_iem_audio: bool = False,
    with_artist_chrono: bool = False,
    with_hw_tone: bool = False,
    with_jack_resume: bool = False,
    with_header_battery: bool = False,
    with_skip_guard: bool = False,
    with_media_actions: bool = False,
    with_alarm_light: bool = False,
    with_volume_limit: bool = False,
    with_search: bool = False,
    with_browse_backstack: bool = False,
    with_np_actions: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for Phase 34B Now Playing Embedded Lyrics."""
    ldir = PATCHES_DIR / "lyrics"
    defines: list[str] = []
    if with_screen_lock:
        defines.append("LYRICS_WITH_SCREEN_LOCK")
    if with_screensaver:
        defines.append("LYRICS_WITH_SCREENSAVER")
    if with_gapless:
        defines.append("LYRICS_WITH_GAPLESS")
    if with_browse_backstack:
        defines.append("LYRICS_WITH_BROWSE_BACKSTACK")
    if with_search:
        defines.append("LYRICS_WITH_SEARCH")
    if with_stopwatch:
        defines.append("LYRICS_WITH_STOPWATCH")
    if with_np_actions:
        defines.append("LYRICS_WITH_NP_ACTIONS")
    if with_bt_accessory:
        defines.append("LYRICS_WITH_BT_ACCESSORY")
    if with_sleep_eot:
        defines.append("LYRICS_WITH_SLEEP_EOT")
    if with_up_next:
        defines.append("LYRICS_WITH_UP_NEXT")
    has_do_sleep_owner = with_bt_accessory or with_sleep_eot or with_up_next

    for cname, enabled in (
        ("HOLD_MENU", with_hold_menu),
        ("SCREEN_LOCK", with_screen_lock),
        ("SCREENSAVER", with_screensaver),
        ("STOPWATCH", with_stopwatch),
        ("DISPLAY_OPTS", with_display_opts),
        ("BT_ACC", with_bt_accessory),
        ("IEM_AUDIO", with_iem_audio),
        ("ARTIST_CHRONO", with_artist_chrono),
        ("HW_TONE", with_hw_tone),
        ("JACK_RESUME", with_jack_resume),
        ("HEADER_BATTERY", with_header_battery),
        ("SKIP_GUARD", with_skip_guard),
        ("MEDIA_ACTIONS", with_media_actions),
        ("ALARM_LIGHT", with_alarm_light),
        ("VOLUME_LIMIT", with_volume_limit),
    ):
        if enabled:
            defines.append(f"LYRICS_NEXT_SETTINGS_{cname}")
            break

    for cname, enabled in (
        ("STOPWATCH", with_stopwatch),
        ("SCREEN_LOCK", with_screen_lock),
    ):
        if enabled:
            defines.append(f"LYRICS_NEXT_PAINT_{cname}")
            break

    for cname, enabled in (
        ("SCREEN_LOCK", with_screen_lock),
        ("STOPWATCH", with_stopwatch),
        ("POMODORO", with_pomodoro),
    ):
        if enabled:
            defines.append(f"LYRICS_NEXT_DISP_{cname}")
            break

    for cname, enabled in (
        ("SCREEN_LOCK", with_screen_lock),
        ("STOPWATCH", with_stopwatch),
        ("POMODORO", with_pomodoro),
        ("UP_NEXT", with_up_next),
    ):
        if enabled:
            defines.append(f"LYRICS_NEXT_UI_{cname}")
            break

    return FeatureSpec(
        name="lyrics",
        c_sources=(ldir / "lyrics.c",),
        asm_sources=(ldir / "lyrics_hooks.S",),
        defines=tuple(defines),
        keep_symbols=(
            "lyrics_settings_get_hook",
            "lyrics_settings_set_hook",
            "lyrics_bmpview_paint_hook",
            "lyrics_progress_tick_hook",
            "lyrics_dispatch",
            "lyrics_ui_event",
            "lyrics_settings_get",
            "lyrics_settings_set",
            "lyrics_paint",
            "lyrics_on_progress_tick",
            "lyrics_on_sleep",
            "lyrics_wake_keep",
            "lyrics_on_disk_mode",
            "lyrics_ensure_loaded",
            "lyrics_load_fd",
            "lyrics_get_audible_track",
            "lyrics_seek64_safe",
            "lyrics_udiv",
            "g_lyr",
            *(
                ("lyrics_unmount_hook",)
                if (not with_browse_backstack and not with_screen_lock and not with_search)
                else ()
            ),
            *(("lyrics_do_sleep_hook",) if not has_do_sleep_owner else ()),
        ),
        branch_hooks=(
            *((
                BranchHook(0x070A30, 0xE3A00000, "lyrics_settings_get_hook", "b"),
                BranchHook(0x0C5EA8, 0xE3A08000, "lyrics_settings_set_hook", "b"),
                BranchHook(0x08C678, 0xEB002D46, "lyrics_dispatch", "bl"),
            ) if not with_search else ()),
            BranchHook(0x0CFBD8, 0xE92D4038, "lyrics_progress_tick_hook", "b"),
            *(
                (BranchHook(0x0CC988, 0xE92D40F8, "lyrics_unmount_hook", "b"),)
                if (not with_browse_backstack and not with_screen_lock and not with_search)
                else ()
            ),
            *(
                (BranchHook(0x0CA444, 0xE92D4010, "lyrics_do_sleep_hook", "b"),)
                if not has_do_sleep_owner
                else ()
            ),
        ),
        rel_vtable_edits=(
            *(
                (RelVtableEdit(0x0212C4, 0x021260, 0x00037354, "lyrics_bmpview_paint_hook"),)
                if not with_search
                else ()
            ),
            *(
                (RelVtableEdit(0x0257D0, 0x0257AC, 0x000571A8, "lyrics_ui_event"),)
                if (not with_search and not with_screensaver)
                else ()
            ),
        ),
        resource_mutator=mutate_lyrics_resources,
    )


def build_search_feature(
    with_screen_lock: bool = False,
    with_screensaver: bool = False,
    with_gapless: bool = False,
    with_play_next: bool = False,
    with_browse_backstack: bool = False,
    with_lyrics: bool = False,
    with_hold_menu: bool = False,
    with_stopwatch: bool = False,
    with_pomodoro: bool = False,
    with_up_next: bool = False,
    with_display_opts: bool = False,
    with_bt_accessory: bool = False,
    with_iem_audio: bool = False,
    with_artist_chrono: bool = False,
    with_hw_tone: bool = False,
    with_jack_resume: bool = False,
    with_header_battery: bool = False,
    with_skip_guard: bool = False,
    with_media_actions: bool = False,
    with_alarm_light: bool = False,
    with_volume_limit: bool = False,
    with_np_actions: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for Phase 35B Music -> Search."""
    sdir = PATCHES_DIR / "search"
    defines: list[str] = []
    if with_screen_lock:
        defines.append("SEARCH_WITH_SCREEN_LOCK")
    if with_screensaver:
        defines.append("SEARCH_WITH_SCREENSAVER")
    if with_gapless:
        defines.append("SEARCH_WITH_GAPLESS")
    if with_play_next:
        defines.append("SEARCH_WITH_PLAY_NEXT")
    if with_stopwatch:
        defines.append("SEARCH_WITH_STOPWATCH")
    if with_browse_backstack:
        defines.append("SEARCH_WITH_BROWSE_BACKSTACK")
    if with_lyrics:
        defines.append("SEARCH_WITH_LYRICS")
    if with_pomodoro:
        defines.append("SEARCH_WITH_POMODORO")
    if with_up_next:
        defines.append("SEARCH_WITH_UP_NEXT")
    if with_np_actions:
        defines.append("SEARCH_WITH_NP_ACTIONS")

    for cname, enabled in (
        ("LYRICS", with_lyrics),
        ("HOLD_MENU", with_hold_menu),
        ("SCREEN_LOCK", with_screen_lock),
        ("SCREENSAVER", with_screensaver),
        ("STOPWATCH", with_stopwatch),
        ("DISPLAY_OPTS", with_display_opts),
        ("BT_ACC", with_bt_accessory),
        ("IEM_AUDIO", with_iem_audio),
        ("ARTIST_CHRONO", with_artist_chrono),
        ("HW_TONE", with_hw_tone),
        ("JACK_RESUME", with_jack_resume),
        ("HEADER_BATTERY", with_header_battery),
        ("SKIP_GUARD", with_skip_guard),
        ("MEDIA_ACTIONS", with_media_actions),
        ("ALARM_LIGHT", with_alarm_light),
        ("VOLUME_LIMIT", with_volume_limit),
    ):
        if enabled:
            defines.append(f"SEARCH_NEXT_SETTINGS_{cname}")
            break

    for cname, enabled in (
        ("LYRICS", with_lyrics),
        ("STOPWATCH", with_stopwatch),
        ("SCREEN_LOCK", with_screen_lock),
    ):
        if enabled:
            defines.append(f"SEARCH_NEXT_PAINT_{cname}")
            break

    for cname, enabled in (
        ("LYRICS", with_lyrics),
        ("SCREEN_LOCK", with_screen_lock),
        ("STOPWATCH", with_stopwatch),
        ("POMODORO", with_pomodoro),
    ):
        if enabled:
            defines.append(f"SEARCH_NEXT_DISP_{cname}")
            break

    for cname, enabled in (
        ("LYRICS", with_lyrics),
        ("SCREEN_LOCK", with_screen_lock),
        ("STOPWATCH", with_stopwatch),
        ("POMODORO", with_pomodoro),
        ("UP_NEXT", with_up_next),
    ):
        if enabled:
            defines.append(f"SEARCH_NEXT_UI_{cname}")
            break

    keep_syms = [
        "search_settings_get_hook",
        "search_settings_set_hook",
        "search_bmpview_paint_hook",
        "search_dispatch",
        "search_dispatch_slow",
        "search_ui_event",
        "search_ui_event_slow",
        "search_vm_action",
        "search_run_query",
        "search_utf16_to_safe_utf8",
        "search_paint",
        "search_on_disk_mode",
        "search_udiv",
        "g_search",
    ]
    branch_hooks = [
        BranchHook(0x070A30, 0xE3A00000, "search_settings_get_hook", "b"),
        BranchHook(0x0C5EA8, 0xE3A08000, "search_settings_set_hook", "b"),
        BranchHook(0x08C678, 0xEB002D46, "search_dispatch", "bl"),
    ]
    if not with_stopwatch and not with_screen_lock:
        keep_syms.append("search_home_mask_hook")
        branch_hooks.append(BranchHook(0x068840, 0xEA000043, "search_home_mask_hook", "b"))
    if not with_browse_backstack and not with_screen_lock:
        keep_syms.append("search_unmount_hook")
        branch_hooks.append(BranchHook(0x0CC988, 0xE92D40F8, "search_unmount_hook", "b"))

    return FeatureSpec(
        name="search",
        c_sources=(sdir / "search.c",),
        asm_sources=(sdir / "search_hooks.S",),
        defines=tuple(defines),
        keep_symbols=tuple(keep_syms),
        branch_hooks=tuple(branch_hooks),
        rel_vtable_edits=(
            RelVtableEdit(0x0212C4, 0x021260, 0x00037354, "search_bmpview_paint_hook"),
            RelVtableEdit(0x0257D0, 0x0257AC, 0x000571A8, "search_ui_event"),
        ),
        resource_mutator=mutate_search_resources,
    )


def build_screensaver_feature(
    with_hold_menu: bool = False,
    with_screen_lock: bool = False,
    with_search: bool = False,
    with_lyrics: bool = False,
    with_stopwatch: bool = False,
    with_pomodoro: bool = False,
    with_up_next: bool = False,
    with_sleep_eot: bool = False,
    with_display_opts: bool = False,
    with_bt_accessory: bool = False,
    with_iem_audio: bool = False,
    with_artist_chrono: bool = False,
    with_hw_tone: bool = False,
    with_jack_resume: bool = False,
    with_header_battery: bool = False,
    with_about_battery: bool = False,
    with_skip_guard: bool = False,
    with_media_actions: bool = False,
    with_alarm_light: bool = False,
    with_volume_limit: bool = False,
    with_browse_backstack: bool = False,
    with_np_actions: bool = False,
) -> FeatureSpec:
    """Return the modular FeatureSpec for Phase 41B Settings -> Display -> Screensaver (0x620F..0x6217)."""
    sdir = PATCHES_DIR / "screensaver"
    cdir = PATCHES_DIR / "common"
    defines: list[str] = []
    if with_screen_lock:
        defines.append("SCREENSAVER_WITH_SCREEN_LOCK")
    elif with_np_actions:
        defines.append("SCREENSAVER_WITH_NP_CTX_TIMEOUT")
    if with_bt_accessory:
        defines.append("SCREENSAVER_SLEEP_PIGGYBACK")
    has_dosleep_owner = with_bt_accessory or with_sleep_eot or with_up_next or with_lyrics
    if has_dosleep_owner:
        defines.append("SCREENSAVER_DOSLEEP_PIGGYBACK")
    has_wake_owner = with_bt_accessory or with_screen_lock
    if has_wake_owner:
        defines.append("SCREENSAVER_WAKE_PIGGYBACK")
    has_unmount_owner = with_browse_backstack or with_screen_lock or with_search or with_lyrics
    if has_unmount_owner:
        defines.append("SCREENSAVER_UNMOUNT_PIGGYBACK")
    else:
        if with_stopwatch:
            defines.append("SCREENSAVER_WITH_STOPWATCH")
        if with_np_actions:
            defines.append("SCREENSAVER_WITH_NP_ACTIONS")

    for cname, enabled in (
        ("DISPLAY_OPTS", with_display_opts),
        ("BT_ACC", with_bt_accessory),
        ("IEM_AUDIO", with_iem_audio),
        ("HW_TONE", with_hw_tone),
        ("ARTIST_CHRONO", with_artist_chrono),
        ("VOLUME_LIMIT", with_volume_limit),
    ):
        if enabled:
            defines.append(f"SCREENSAVER_NEXT_PREFS_{cname}")
            break

    for cname, enabled in (
        ("STOPWATCH", with_stopwatch),
        ("DISPLAY_OPTS", with_display_opts),
        ("BT_ACC", with_bt_accessory),
        ("IEM_AUDIO", with_iem_audio),
        ("ARTIST_CHRONO", with_artist_chrono),
        ("HW_TONE", with_hw_tone),
        ("JACK_RESUME", with_jack_resume),
        ("HEADER_BATTERY", with_header_battery),
        ("SKIP_GUARD", with_skip_guard),
        ("MEDIA_ACTIONS", with_media_actions),
        ("ALARM_LIGHT", with_alarm_light),
        ("VOLUME_LIMIT", with_volume_limit),
    ):
        if enabled:
            defines.append(f"SCREENSAVER_NEXT_{cname}")
            break

    for cname, enabled in (
        ("LYRICS", with_lyrics),
        ("SCREEN_LOCK", with_screen_lock),
        ("STOPWATCH", with_stopwatch),
        ("POMODORO", with_pomodoro),
        ("UP_NEXT", with_up_next),
    ):
        if enabled:
            defines.append(f"SCREENSAVER_NEXT_UI_{cname}")
            break

    has_batt_owner = with_header_battery or with_about_battery
    c_sources = (sdir / "screensaver.c",) if has_batt_owner else (cdir / "battery_pct.c", sdir / "screensaver.c")
    keep_syms = [
        "screensaver_prefs_load_hook",
        "screensaver_prefs_reset_hook",
        "screensaver_settings_get_hook",
        "screensaver_settings_set_hook",
        "screensaver_window_draw_hook",
        "screensaver_sync_prefs",
        "screensaver_reset_prefs",
        "screensaver_get",
        "screensaver_set",
        "screensaver_set_external_inhibit",
        "screensaver_is_inhibited",
        "screensaver_maybe_arm_boot_timer",
        "screensaver_activate",
        "screensaver_dismiss",
        "screensaver_dismiss_for_lock",
        "screensaver_check_and_repaint",
        "screensaver_on_window_draw",
        "screensaver_on_event",
        "screensaver_ui_event",
        "screensaver_on_sleep",
        "screensaver_on_wake",
        "screensaver_on_usb_mount",
        "screensaver_on_db_loaded",
        "g_screensaver_active",
        "g_ss",
        "batt_pct_format_buf",
    ]
    if not has_batt_owner:
        keep_syms.extend([
            "g_batt_state",
            "batt_adc_q4_to_pct",
            "batt_pct_get_state",
            "batt_pct_poll_sample",
            "batt_pct_get_current",
        ])

    branch_hooks: list[BranchHook] = [
        BranchHook(0x0DB9E0, 0xE92D40F0, "screensaver_window_draw_hook", "b"),
    ]
    if not with_hold_menu and not with_screen_lock:
        branch_hooks.extend([
            BranchHook(0x0AF228, 0xE8BD8070, "screensaver_prefs_load_hook", "b"),
            BranchHook(0x088CCC, 0xE8BD8038, "screensaver_prefs_reset_hook", "b"),
        ])
    if not with_search and not with_lyrics and not with_hold_menu and not with_screen_lock:
        branch_hooks.extend([
            BranchHook(0x070A30, 0xE3A00000, "screensaver_settings_get_hook", "b"),
            BranchHook(0x0C5EA8, 0xE3A08000, "screensaver_settings_set_hook", "b"),
        ])
    if not with_screen_lock:
        keep_syms.extend(["screensaver_input_hook", "screensaver_restore_hook"])
        branch_hooks.extend([
            BranchHook(0x0A9658, 0xE92D4038, "screensaver_input_hook", "b"),
            BranchHook(0x0CC2CC, 0xE59F1030, "screensaver_restore_hook", "b"),
        ])
    if not with_bt_accessory:
        keep_syms.append("screensaver_deep_sleep_hook")
        branch_hooks.append(BranchHook(0x0CA2B4, 0xE92D4030, "screensaver_deep_sleep_hook", "b"))
    if not has_dosleep_owner:
        keep_syms.append("screensaver_do_sleep_hook")
        branch_hooks.append(BranchHook(0x0CA444, 0xE92D4010, "screensaver_do_sleep_hook", "b"))
    if not has_wake_owner:
        keep_syms.append("screensaver_wake_hook")
        branch_hooks.append(BranchHook(0x0CC330, 0xEBFF3685, "screensaver_wake_hook", "bl"))
    if not has_unmount_owner:
        keep_syms.append("screensaver_unmount_hook")
        branch_hooks.append(BranchHook(0x0CC988, 0xE92D40F8, "screensaver_unmount_hook", "b"))

    rel_vtable_edits = (
        (RelVtableEdit(0x0257D0, 0x0257AC, 0x000571A8, "screensaver_ui_event"),)
        if not with_search
        else ()
    )

    return FeatureSpec(
        name="screensaver",
        c_sources=c_sources,
        asm_sources=(sdir / "screensaver_hooks.S",),
        include_dirs=(sdir, cdir),
        defines=tuple(defines),
        keep_symbols=tuple(keep_syms),
        branch_hooks=tuple(branch_hooks),
        rel_vtable_edits=rel_vtable_edits,
        resource_mutator=mutate_screensaver_resources,
    )


FEATURE_REGISTRY = {
    "album_view": build_album_view_feature,
    "gapless": build_gapless_feature,
    "menu_scroll": build_menu_scroll_feature,
    "artists_comp": build_artists_comp_feature,
    "hold_menu": build_hold_menu_feature,
    "volume_limit": build_volume_limit_feature,
    "perf_fixes": build_perf_fixes_feature,
    "np_actions": build_np_actions_feature,
    "sleep_shortcut": build_sleep_shortcut_feature,
    "otg_actions": build_otg_actions_feature,
    "letters_scroll": build_letters_scroll_feature,
    "disc_headings": build_disc_headings_feature,
    "scroll_hotpaths": build_scroll_hotpaths_feature,
    "lcd_serialization": build_lcd_serialization_feature,
    "timer_recovery": build_timer_recovery_feature,
    "alarm_light": build_alarm_light_feature,
    "alarm_pattern": build_alarm_pattern_feature,
    "pomodoro": build_pomodoro_feature,
    "clock_shortcuts": build_clock_shortcuts_feature,
    "media_filter": build_media_filter_feature,
    "media_actions": build_media_actions_feature,
    "skip_guard": build_skip_guard_feature,
    "about_battery": build_about_battery_feature,
    "play_next": build_play_next_feature,
    "queue_actions": build_queue_actions_feature,
    "browse_actions": build_browse_actions_feature,
    "header_battery": build_header_battery_feature,
    "sleep_eot": build_sleep_eot_feature,
    "media_restart": build_media_restart_feature,
    "jack_resume": build_jack_resume_feature,
    "np_spoken_meta": build_np_spoken_meta_feature,
    "hw_tone": build_hw_tone_feature,
    "artist_chrono": build_artist_chrono_feature,
    "browse_backstack": build_browse_backstack_feature,
    "up_next": build_up_next_feature,
    "smart_scrobble": build_smart_scrobble_feature,
    "iem_audio": build_iem_audio_feature,
    "playlist_actions": build_playlist_actions_feature,
    "bt_accessory": build_bt_accessory_feature,
    "i18n": build_i18n_feature,
    "skip_shuffle": build_skip_shuffle_feature,
    "stopwatch": build_stopwatch_feature,
    "screen_lock": build_screen_lock_feature,
    "lyrics": build_lyrics_feature,
    "search": build_search_feature,
    "screensaver": build_screensaver_feature,
    "settings_submenus": build_settings_submenus_feature,
}


def run_cmd(cmd: list[str]) -> None:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(
            f"Command failed ({res.returncode}): {' '.join(cmd)}\n"
            f"stdout:\n{res.stdout}\nstderr:\n{res.stderr}"
        )


def assemble_at(
    asm_source: str | None,
    vma: int,
    tmp_dir: Path,
    tag: str,
    syms: dict[str, int] | None = None,
    file_path: Path | None = None,
) -> bytes:
    """Assemble ARMv4T assembly at exact VMA using arm-none-eabi-as/ld/objcopy."""
    src = file_path if file_path is not None else (tmp_dir / f"{tag}.s")
    if file_path is None:
        assert asm_source is not None
        src.write_text(asm_source, encoding="utf-8")
    obj = tmp_dir / f"{tag}.o"
    elf = tmp_dir / f"{tag}.elf"
    raw = tmp_dir / f"{tag}.bin"

    run_cmd([
        "arm-none-eabi-as",
        "-march=armv4t",
        "-mcpu=arm7tdmi",
        str(src),
        "-o",
        str(obj),
    ])

    ld_cmd = [
        "arm-none-eabi-ld",
        "-Ttext",
        f"0x{vma:x}",
        str(obj),
        "-o",
        str(elf),
    ]
    if syms:
        for k, val in sorted(syms.items()):
            ld_cmd.extend(["--defsym", f"{k}=0x{val:x}"])
    run_cmd(ld_cmd)

    run_cmd([
        "arm-none-eabi-objcopy",
        "-O",
        "binary",
        "-j",
        ".text",
        str(elf),
        str(raw),
    ])
    return raw.read_bytes()


def compile_and_link_features(
    features: list[FeatureSpec],
    out_elf: Path,
    tmp_dir: Path,
    target: TargetConfig | None = None,
) -> tuple[bytes, int, dict[str, int], dict[str, int]]:
    """Compile all selected feature sources and link into a single ARMv4T ELF."""
    tgt = target if target is not None else TARGETS["mini2g"]
    objects: list[Path] = []
    keep_syms: list[str] = []

    for feat in features:
        inc_flags = [f"-I{d}" for d in feat.include_dirs]
        def_flags = [f"-D{tgt.cpp_define}", *(f"-D{d}" for d in feat.defines)]
        for idx, src in enumerate(feat.c_sources + feat.asm_sources):
            obj = tmp_dir / f"{feat.name}_{idx}_{src.stem}.o"
            lang_flags = ["-x", "assembler-with-cpp"] if src.suffix.lower() == ".s" else []
            cmd = [
                "arm-none-eabi-gcc",
                *CFLAGS_COMMON,
                *lang_flags,
                *inc_flags,
                *def_flags,
                "-c",
                str(src),
                "-o",
                str(obj),
            ]
            run_cmd(cmd)
            objects.append(obj)
        keep_syms.extend(feat.keep_symbols)

    if not objects:
        if out_elf.exists():
            out_elf.unlink()
        return b"", 0, {}, {"text": 0, "rodata": 0, "text_rodata": 0, "bss": 0, "elf_bytes": 0}

    feat_names = {f.name for f in features}
    modal_mask_features = {"np_actions", "stopwatch", "screen_lock", "lyrics", "search", "screensaver"}
    if feat_names & modal_mask_features:
        mm_obj = tmp_dir / "common_modal_mask.o"
        run_cmd([
            "arm-none-eabi-gcc",
            *CFLAGS_COMMON,
            f"-D{tgt.cpp_define}",
            "-c",
            str(PATCHES_DIR / "common" / "modal_mask.c"),
            "-o",
            str(mm_obj),
        ])
        objects.append(mm_obj)
        keep_syms.extend(["g_modal_gate_bytes", "g_active_modal_mask", "g_ss_idle_armed"])

    rendered_ld = tmp_dir / "linker.ld"
    run_cmd([
        "arm-none-eabi-gcc",
        "-E",
        "-P",
        "-x",
        "c",
        f"-I{PATCHES_DIR}",
        f"-D{tgt.cpp_define}",
        str(PATCHES_DIR / "linker.ld"),
        "-o",
        str(rendered_ld),
    ])

    ld_cmd = [
        "arm-none-eabi-ld",
        "-T",
        str(rendered_ld),
        "-e",
        keep_syms[0],
        *[arg for s in keep_syms for arg in ("-u", s)],
        "-o",
        str(out_elf),
        *(str(o) for o in objects),
    ]
    run_cmd(ld_cmd)

    raw_elf = out_elf.read_bytes()
    with out_elf.open("rb") as f:
        elf = ELFFile(f)
        if elf["e_machine"] != "EM_ARM":
            raise ValueError(f"Unexpected ELF machine: {elf['e_machine']}")
        text_sec = elf.get_section_by_name(".text")
        bss_sec = elf.get_section_by_name(".bss")
        data_sec = elf.get_section_by_name(".data")
        if text_sec is None or bss_sec is None:
            raise ValueError("Missing .text or .bss section in linked ELF")
        if text_sec["sh_addr"] != tgt.text_base:
            raise ValueError(f"Unexpected .text addr 0x{text_sec['sh_addr']:x}")
        if bss_sec["sh_addr"] != tgt.bss_base or bss_sec["sh_type"] != "SHT_NOBITS":
            raise ValueError(f"Unexpected .bss addr/type 0x{bss_sec['sh_addr']:x}")
        if data_sec is not None and data_sec["sh_size"] != 0:
            raise ValueError("Non-empty .data section is unsupported")
        if text_sec["sh_size"] % 4 or bss_sec["sh_size"] % 4:
            raise ValueError("Unaligned .text or .bss size")

        payload = text_sec.data()
        bss_size = int(bss_sec["sh_size"])
        symtab = elf.get_section_by_name(".symtab")
        symbols: dict[str, int] = {}
        for sym in symtab.iter_symbols():
            if sym["st_shndx"] != "SHN_UNDEF" and sym.name:
                stype = sym["st_info"]["type"]
                sbind = sym["st_info"]["bind"]
                if stype == "STT_FUNC" and (sym["st_value"] & 1):
                    raise ValueError(f"Thumb function symbol unsupported on ARMv4T: {sym.name}")
                if sbind == "STB_GLOBAL" and stype in ("STT_FUNC", "STT_OBJECT", "STT_NOTYPE"):
                    symbols[sym.name] = int(sym["st_value"])

    expected_bss = (
        (21176 if "gapless" in feat_names else 0)
        + (4 if (feat_names & modal_mask_features) else 0)
        + (60 if "np_actions" in feat_names else 0)
        + (8 if "volume_limit" in feat_names else 0)
        + (4 if "lcd_serialization" in feat_names else 0)
        + (4 if "alarm_pattern" in feat_names else 0)
        + (720 if "pomodoro" in feat_names else 0)
        + (4 if "play_next" in feat_names else 0)
        + (8 if ("about_battery" in feat_names or "header_battery" in feat_names or "screensaver" in feat_names) else 0)
        + (4 if "sleep_eot" in feat_names else 0)
        + (4 if "jack_resume" in feat_names else 0)
        + (16 if "np_spoken_meta" in feat_names else 0)
        + (436 if "hw_tone" in feat_names else 0)
        + (2712 if "browse_backstack" in feat_names else 0)
        + (152 if "up_next" in feat_names else 0)
        + (24 if "smart_scrobble" in feat_names else 0)
        + (28 if "iem_audio" in feat_names else 0)
        + ((8 if "iem_audio" in feat_names else 12) if "bt_accessory" in feat_names else 0)
        + (4 if ("album_view" in feat_names or "menu_scroll" in feat_names) else 0)
        + (356 if "stopwatch" in feat_names else 0)
        + (88 if "screen_lock" in feat_names else 0)
        + (4 if "hold_menu" in feat_names else 0)
        + (7316 if "lyrics" in feat_names else 0)
        + (976 if "search" in feat_names else 0)
        + (100 if "screensaver" in feat_names else 0)
    )
    if bss_size != expected_bss:
        raise ValueError(f"Unexpected .bss size {bss_size}B (expected {expected_bss}B)")
    if tgt.bss_base + bss_size >= tgt.bss_heap_guard:
        raise ValueError(
            f"SDRAM .bss end 0x{tgt.bss_base + bss_size:08X} reaches or exceeds heap floor 0x{tgt.bss_heap_guard:08X}"
        )

    text_end_sym = symbols.get("__enhanced_text_end", tgt.text_base + len(payload))
    text_only_bytes = text_end_sym - tgt.text_base
    rodata_bytes = len(payload) - text_only_bytes
    if text_only_bytes < 0 or rodata_bytes < 0:
        raise ValueError(f"Invalid __enhanced_text_end 0x{text_end_sym:X} for payload len {len(payload)}")

    sec_sizes = {
        "text": text_only_bytes,
        "rodata": rodata_bytes,
        "text_rodata": len(payload),
        "bss": bss_size,
        "elf_bytes": len(raw_elf),
    }
    return payload, bss_size, symbols, sec_sizes


def check_album_view_non_collision(
    offset: int, length: int, target: TargetConfig | None = None
) -> None:
    tgt = target if target is not None else TARGETS["mini2g"]
    end = offset + length
    for s, e in tgt.album_view_spans:
        if offset < e and end > s:
            raise ValueError(
                f"Patch range 0x{offset:06X}..0x{end:06X} collides with Album View span 0x{s:06X}..0x{e:06X}"
            )


def normalize_to_stock_osos(
    raw_osos: bytes, target: TargetConfig | None = None
) -> tuple[bytes, str]:
    """Validate 1.4.1 OSOS input and normalize legacy clean_album inputs back to stock 1.4.1."""
    tgt = target if target is not None else _infer_target_from_osos(raw_osos)
    if len(raw_osos) != tgt.orig_osos_len or raw_osos[-4:] != END_MARKER:
        raise ValueError(
            f"Unexpected input OSOS length/end marker (len=0x{len(raw_osos):X}, tail={raw_osos[-4:].hex()})"
        )
    digest = hashlib.sha256(raw_osos).hexdigest()
    if digest == tgt.stock_osos_sha256:
        return raw_osos, "stock_141"
    if tgt.clean_album_osos_sha256 is not None and digest == tgt.clean_album_osos_sha256:
        buf = bytearray(raw_osos)
        data_base = tgt.pixo_root + word(raw_osos, tgt.pixo_root + 4)
        if data_base != tgt.pixo_data_base:
            raise ValueError(f"Unexpected Pixo data_base 0x{data_base:X}")
        view_entries: dict[int, tuple[int, int]] = {}
        for i in range(word(raw_osos, tgt.pixo_root + 8)):
            hdr = tgt.pixo_root + 12 + 16 * i
            if raw_osos[hdr : hdr + 4][::-1] == b"View":
                cnt = word(raw_osos, hdr + 4)
                tbl = tgt.pixo_root + word(raw_osos, hdr + 12)
                for key, rel_off, size in struct.iter_unpack("<III", raw_osos[tbl : tbl + 12 * cnt]):
                    view_entries[key] = (tgt.pixo_data_base + rel_off, size)
                break
        if not view_entries:
            raise ValueError("Missing View directory while normalizing clean_album OSOS")

        def _get_v(vid: int) -> bytes:
            off, sz = view_entries[vid]
            return bytes(buf[off : off + sz])

        def _put_v(vid: int, blob: bytes) -> None:
            off, sz = view_entries[vid]
            if len(blob) != sz:
                raise ValueError(f"Size mismatch normalizing View 0x{vid:04X}")
            buf[off : off + sz] = blob

        apply_album_view_to_views(_get_v, _put_v, revert=True)
        norm = bytes(buf)
        if hashlib.sha256(norm).hexdigest() != tgt.stock_osos_sha256:
            raise ValueError("Normalized OSOS SHA-256 mismatch against canonical stock 1.4.1")
        return norm, "clean_album_normalized"
    raise ValueError(
        f"Unsupported input OSOS SHA-256 {digest}; expected stock {tgt.name} 1.4.1 "
        f"({tgt.stock_osos_sha256})"
    )


def apply_album_view_to_osos(
    stock_osos: bytes, target: TargetConfig | None = None
) -> bytes:
    """Derive canonical clean_album OSOS in memory directly from stock 1.4.1 OSOS."""
    tgt = target if target is not None else _infer_target_from_osos(stock_osos)
    if len(stock_osos) != tgt.orig_osos_len or hashlib.sha256(stock_osos).hexdigest() != tgt.stock_osos_sha256:
        raise ValueError(f"apply_album_view_to_osos requires canonical stock {tgt.name} 1.4.1 OSOS")
    composer = PixoResourceComposer(stock_osos, target=tgt)
    mutate_album_view_resources(composer)
    out = bytearray(stock_osos)
    composer.emit(out)
    res = bytes(out)
    if tgt.clean_album_osos_sha256 is not None and hashlib.sha256(res).hexdigest() != tgt.clean_album_osos_sha256:
        raise ValueError("Derived album_osos SHA-256 mismatch against expected clean_album OSOS")
    return res


def compose_resources(
    stock_osos: bytes,
    features: list[FeatureSpec],
    target: TargetConfig | None = None,
) -> PixoResourceComposer:
    """Validate canonical stock OSOS and execute Pixo resource mutators in stage order."""
    tgt = target if target is not None else _infer_target_from_osos(stock_osos)
    if len(stock_osos) != tgt.orig_osos_len or stock_osos[-4:] != END_MARKER:
        raise ValueError(f"Unexpected stock {tgt.name} 1.4.1 OSOS length or end marker")
    if hashlib.sha256(stock_osos).hexdigest() != tgt.stock_osos_sha256:
        raise ValueError(f"Input OSOS SHA-256 mismatch against canonical stock {tgt.name} 1.4.1 OSOS")

    composer = PixoResourceComposer(stock_osos, target=tgt)
    composer.meta["enabled_features"] = {f.name for f in features}
    feat_by_name = {f.name: f for f in features}
    for stage_name in CANONICAL_RESOURCE_STAGE_ORDER:
        feat = feat_by_name.get(stage_name)
        if feat is not None and feat.resource_mutator is not None:
            feat.resource_mutator(composer)
    for feat in features:
        if feat.name not in CANONICAL_RESOURCE_STAGE_ORDER and feat.resource_mutator is not None:
            feat.resource_mutator(composer)

    if "album_view" in feat_by_name:
        _apply_hw34_atom_1867_fix(composer)

    validate_tcmd_profile(stock_osos, composer.get("TCmd", 0x2380), target=tgt)
    return composer


def apply_features(
    stock_osos: bytes,
    features: list[FeatureSpec],
    payload: bytes,
    bss_size: int,
    symbols: dict[str, int],
    composer: PixoResourceComposer,
    tmp_dir: Path,
    target: TargetConfig | None = None,
) -> tuple[bytearray, dict, int]:
    """Extend OSOS, emit composed resources, verify original words, and apply assembled patches."""
    tgt = target if target is not None else composer.target
    extended = bytearray(stock_osos[: tgt.text_base]) + payload

    resource_log = composer.emit(extended)
    resource_tail_bytes = int(resource_log["resource_tail_bytes"])

    extended.extend(END_MARKER)
    if len(extended) > tgt.text_limit or len(extended) % 4 != 0:
        raise ValueError(
            f"Extended OSOS 0x{len(extended):X} exceeds 0x{tgt.text_limit:X} or is unaligned"
        )

    # Update the 5 startup/scatter words
    startup_updates = {
        0x0000E8: len(extended),
        0x0002E8: 0x04000000 + len(extended) - 4,
        0x0004A8: 0x04000000 + len(extended) - 4,
        tgt.scatter_bss_off: 0x000C8104 + bss_size,
        0x0004B0: tgt.bss_base + bss_size,
    }
    for off, exp, desc in tgt.startup_patches:
        actual = word(extended, off)
        if actual != exp:
            raise ValueError(
                f"Unexpected startup/scatter word at 0x{off:06X} ({desc}): "
                f"got 0x{actual:08X}, expected 0x{exp:08X}"
            )
        struct.pack_into("<I", extended, off, startup_updates[off])

    all_defsyms: dict[str, int] = dict(symbols)
    for feat in features:
        all_defsyms.update(feat.defsyms)

    applied_log: dict[str, object] = {
        "branch_hooks": [],
        "overlay_jumps": [],
        "inline_blocks": [],
        "insn_edits": [],
        "ptr_edits": [],
        "rel_vtable_edits": [],
        "resources": resource_log,
    }

    seen_patch_sites: dict[int, str] = {}
    for feat in features:
        for site_off, desc in (
            *((h.offset, f"branch_hook:{h.symbol}") for h in feat.branch_hooks),
            *((ov.offset, f"overlay_jump:{ov.symbol}") for ov in feat.overlay_jumps),
            *((e.offset, f"insn_edit:{e.asm_line}") for e in feat.insn_edits),
            *((p.offset, f"ptr_edit:{p.symbol}") for p in feat.ptr_edits),
            *((rv.offset, f"rel_vtable:{rv.symbol}") for rv in feat.rel_vtable_edits),
        ):
            if site_off in seen_patch_sites:
                raise ValueError(
                    f"Duplicate patch site 0x{site_off:06X}: {seen_patch_sites[site_off]} vs {desc}"
                )
            seen_patch_sites[site_off] = desc

    for feat in features:
        for idx, blk in enumerate(feat.inline_blocks):
            check_album_view_non_collision(blk.offset, len(blk.expected_words) * 4, target=tgt)
            for w_i, exp in enumerate(blk.expected_words):
                at = blk.offset + w_i * 4
                got = word(extended, at)
                if got != exp:
                    raise ValueError(
                        f"Inline block mismatch at 0x{at:06X}: got 0x{got:08X}, expected 0x{exp:08X}"
                    )
            blob = assemble_at(
                None,
                blk.offset,
                tmp_dir,
                f"{feat.name}_inline_{idx}",
                syms=all_defsyms,
                file_path=blk.asm_path,
            )
            if len(blob) != len(blk.expected_words) * 4:
                raise ValueError(
                    f"Inline block {blk.asm_path.name} assembled to {len(blob)}B, "
                    f"expected {len(blk.expected_words) * 4}B"
                )
            extended[blk.offset : blk.offset + len(blob)] = blob
            applied_log["inline_blocks"].append({
                "offset": f"0x{blk.offset:06X}",
                "length": len(blob),
                "source": str(blk.asm_path.relative_to(ROOT)),
            })

        for idx, edit in enumerate(feat.insn_edits):
            check_album_view_non_collision(edit.offset, 4, target=tgt)
            got = word(extended, edit.offset)
            if got != edit.expected:
                raise ValueError(
                    f"Instruction edit mismatch at 0x{edit.offset:06X}: "
                    f"got 0x{got:08X}, expected 0x{edit.expected:08X}"
                )
            asm_src = f".syntax unified\n.arch armv4t\n.arm\n.text\n    {edit.asm_line}\n"
            blob = assemble_at(asm_src, edit.offset, tmp_dir, f"{feat.name}_edit_{idx}")
            if len(blob) != 4:
                raise ValueError(f"Expected 4B edit at 0x{edit.offset:06X}, got {len(blob)}B")
            extended[edit.offset : edit.offset + 4] = blob
            applied_log["insn_edits"].append({
                "offset": f"0x{edit.offset:06X}",
                "asm": edit.asm_line,
                "word": f"0x{struct.unpack('<I', blob)[0]:08X}",
            })

        for idx, hook in enumerate(feat.branch_hooks):
            check_album_view_non_collision(hook.offset, 4, target=tgt)
            got = word(extended, hook.offset)
            if got != hook.expected:
                raise ValueError(
                    f"Branch hook mismatch at 0x{hook.offset:06X} ({hook.symbol}): "
                    f"got 0x{got:08X}, expected 0x{hook.expected:08X}"
                )
            target_addr = symbols[hook.symbol]
            asm_src = (
                f".syntax unified\n.arch armv4t\n.arm\n.text\n"
                f"    {hook.mnemonic} {hook.symbol}\n"
            )
            blob = assemble_at(
                asm_src,
                hook.offset,
                tmp_dir,
                f"{feat.name}_hook_{idx}",
                syms={hook.symbol: target_addr},
            )
            if len(blob) != 4:
                raise ValueError(f"Expected 4B branch at 0x{hook.offset:06X}, got {len(blob)}B")
            encoded_word = struct.unpack("<I", blob)[0]
            expected_top_byte = {
                "b": 0xEA,
                "bl": 0xEB,
                "beq": 0x0A,
                "bne": 0x1A,
                "bhi": 0x8A,
                "bleq": 0x0B,
                "blne": 0x1B,
            }
            if (
                hook.mnemonic in expected_top_byte
                and (encoded_word >> 24) != expected_top_byte[hook.mnemonic]
            ):
                raise ValueError(
                    f"Unexpected ARM opcode for {hook.mnemonic} at 0x{hook.offset:06X}: 0x{encoded_word:08X}"
                )
            extended[hook.offset : hook.offset + 4] = blob
            applied_log["branch_hooks"].append({
                "offset": f"0x{hook.offset:06X}",
                "mnemonic": hook.mnemonic,
                "symbol": hook.symbol,
                "target": f"0x{target_addr:08X}",
                "word": f"0x{encoded_word:08X}",
            })

        for idx, ov in enumerate(feat.overlay_jumps):
            check_album_view_non_collision(ov.offset, 8, target=tgt)
            got0 = word(extended, ov.offset)
            got1 = word(extended, ov.offset + 4)
            if got0 != ov.expected_w0 or got1 != ov.expected_w1:
                raise ValueError(
                    f"Overlay jump mismatch at 0x{ov.offset:06X} ({ov.symbol}): "
                    f"got (0x{got0:08X}, 0x{got1:08X}), expected (0x{ov.expected_w0:08X}, 0x{ov.expected_w1:08X})"
                )
            target_addr = symbols[ov.symbol]
            asm_src = (
                f".syntax unified\n.arch armv4t\n.arm\n.text\n"
                f"    ldr pc, [pc, #-4]\n"
                f"    .word {ov.symbol}\n"
            )
            blob = assemble_at(
                asm_src,
                ov.offset,
                tmp_dir,
                f"{feat.name}_ov_{idx}",
                syms={ov.symbol: target_addr},
            )
            if len(blob) != 8:
                raise ValueError(f"Expected 8B overlay jump at 0x{ov.offset:06X}")
            extended[ov.offset : ov.offset + 8] = blob
            applied_log["overlay_jumps"].append({
                "offset": f"0x{ov.offset:06X}",
                "symbol": ov.symbol,
                "target": f"0x{target_addr:08X}",
            })

        for ptr in feat.ptr_edits:
            check_album_view_non_collision(ptr.offset, 4, target=tgt)
            got = word(extended, ptr.offset)
            if got != ptr.expected:
                raise ValueError(
                    f"Pointer edit mismatch at 0x{ptr.offset:06X} ({ptr.symbol}): "
                    f"got 0x{got:08X}, expected 0x{ptr.expected:08X}"
                )
            target_addr = symbols[ptr.symbol]
            in_text = tgt.text_base <= target_addr < tgt.text_base + len(payload)
            in_bss = tgt.bss_base <= target_addr < tgt.bss_base + bss_size
            if target_addr % 4 != 0 or not (in_text or in_bss):
                raise ValueError(f"Invalid ARM pointer target 0x{target_addr:08X} for {ptr.symbol}")
            struct.pack_into("<I", extended, ptr.offset, target_addr)
            applied_log["ptr_edits"].append({
                "offset": f"0x{ptr.offset:06X}",
                "symbol": ptr.symbol,
                "expected": f"0x{ptr.expected:08X}",
                "target": f"0x{target_addr:08X}",
            })

        for rv in feat.rel_vtable_edits:
            check_album_view_non_collision(rv.offset, 4, target=tgt)
            got = word(extended, rv.offset)
            if got != rv.expected:
                raise ValueError(
                    f"RelVtableEdit mismatch at 0x{rv.offset:06X} ({rv.symbol}): "
                    f"got 0x{got:08X}, expected 0x{rv.expected:08X}"
                )
            target_addr = symbols[rv.symbol]
            if target_addr % 4 != 0 or not (tgt.text_base <= target_addr < tgt.text_base + len(payload)):
                raise ValueError(f"Invalid ARM vtable target 0x{target_addr:08X} for {rv.symbol}")
            rel = (target_addr - rv.vtable_base) & 0xFFFFFFFF
            struct.pack_into("<I", extended, rv.offset, rel)
            applied_log["rel_vtable_edits"].append({
                "offset": f"0x{rv.offset:06X}",
                "vtable_base": f"0x{rv.vtable_base:08X}",
                "symbol": rv.symbol,
                "expected": f"0x{rv.expected:08X}",
                "rel": f"0x{rel:08X}",
                "target": f"0x{target_addr:08X}",
            })

    return extended, applied_log, resource_tail_bytes


@dataclass
class AtaEntry:
    slot: int
    magic: bytes
    tag: bytes
    entry_id: int
    dev_offset: int
    file_offset: int
    length: int
    addr: int
    entry_pt: int
    chksum: int
    vers: int
    load_addr: int

    def tag_str(self) -> str:
        return self.tag[::-1].decode("ascii", errors="replace")

    def to_dict(self, new_dev_offset: int | None = None, new_length: int | None = None, new_chksum: int | None = None) -> dict:
        dev = self.dev_offset if new_dev_offset is None else new_dev_offset
        ln = self.length if new_length is None else new_length
        chk = self.chksum if new_chksum is None else new_chksum
        return {
            "slot": self.slot,
            "tag": self.tag_str(),
            "raw_tag": self.tag.decode("ascii", errors="replace"),
            "id": self.entry_id,
            "dev_offset": f"0x{dev:06X}",
            "file_offset": f"0x{dev + SECTOR:06X}",
            "len": ln,
            "checksum": f"0x{chk:08X}",
            "vers": f"0x{self.vers:X}",
        }


def align512(n: int) -> int:
    return ((n + SECTOR - 1) // SECTOR) * SECTOR


def _rel_or_abs(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def load_ata_image_bytes(path: Path) -> tuple[bytes, dict | None]:
    """Load raw !ATA image bytes, transparently extracting Firmware-* from .ipsw ZIP archives."""
    raw = path.read_bytes()
    if raw[:4] != b"PK\x03\x04":
        return raw, None

    with zipfile.ZipFile(io.BytesIO(raw), "r") as zf:
        infos = zf.infolist()
        fw_infos = [
            info for info in infos if not info.is_dir() and Path(info.filename).name.startswith("Firmware-")
        ]
        if len(fw_infos) != 1:
            raise ValueError(
                f"Expected exactly 1 Firmware-* member in {path}, found {[i.filename for i in fw_infos]}"
            )
        fw_info = fw_infos[0]
        ata_bytes = zf.read(fw_info.filename)
        members = []
        for info in infos:
            members.append({
                "filename": info.filename,
                "is_dir": info.is_dir(),
                "compress_type": info.compress_type,
                "date_time": info.date_time,
                "external_attr": info.external_attr,
                "create_system": info.create_system,
                "data": None if (info.is_dir() or info.filename == fw_info.filename) else zf.read(info.filename),
            })
    return ata_bytes, {"firmware_member": fw_info.filename, "members": members}


def write_ata_image_bytes(
    path: Path,
    ata_bytes: bytes,
    ipsw_meta: dict | None,
    default_firmware_member: str = "Firmware-7.1.4.1",
) -> bytes:
    """Write raw !ATA bytes or repack an .ipsw ZIP archive when path ends with .ipsw."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() != ".ipsw":
        path.write_bytes(ata_bytes)
        return ata_bytes

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        if ipsw_meta is not None:
            fw_name = ipsw_meta["firmware_member"]
            for m in ipsw_meta["members"]:
                zi = zipfile.ZipInfo(filename=m["filename"], date_time=m["date_time"])
                zi.compress_type = m["compress_type"]
                zi.external_attr = m["external_attr"]
                zi.create_system = m["create_system"]
                if m["is_dir"]:
                    zf.writestr(zi, b"")
                elif m["filename"] == fw_name:
                    zf.writestr(zi, ata_bytes, compress_type=m["compress_type"])
                else:
                    zf.writestr(zi, m["data"], compress_type=m["compress_type"])
        else:
            zi = zipfile.ZipInfo(filename=default_firmware_member, date_time=(2005, 2, 23, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(zi, ata_bytes, compress_type=zipfile.ZIP_DEFLATED)
    out_zip = buf.getvalue()
    path.write_bytes(out_zip)
    return out_zip


def parse_ata_container(
    raw: bytes,
    target: TargetConfig | None = None,
    *,
    allow_patched: bool = False,
) -> dict:
    """Parse and validate any Apple v3 !ATA firmware container (MacPod, WinPod, raw, compact)."""
    min_osos = target.orig_osos_len if target is not None else min(t.orig_osos_len for t in TARGETS.values())
    if len(raw) < OSOS_FILE_OFFSET + min_osos:
        raise ValueError(f"Input image too small ({len(raw)} B) for 1.4.1 OSOS")
    if raw[HEADER_MAGIC_OFFSET : HEADER_MAGIC_OFFSET + 4] != b"]ih[":
        raise ValueError(f"Missing Apple [hi] magic at 0x{HEADER_MAGIC_OFFSET:X}")
    dir_off_raw, hdr_sz, fmt_ver = struct.unpack_from("<IHH", raw, HEADER_DIR_INFO_OFFSET)
    if dir_off_raw != 0x4000 or fmt_ver != 3:
        raise ValueError(
            f"Unsupported Apple firmware directory header: dir_off=0x{dir_off_raw:X}, "
            f"hdr_sz=0x{hdr_sz:X}, fmt_ver={fmt_ver}"
        )
    vol_base = SECTOR
    dir_base = dir_off_raw + vol_base

    entries: list[AtaEntry] = []
    for slot in range(DIR_SLOTS):
        rec_off = dir_base + slot * DIR_RECORD_SIZE
        magic, tag, eid, dev_off, length, addr, entry_pt, chksum, vers, load_addr = struct.unpack_from(
            "<4s4sIIIIIIII", raw, rec_off
        )
        if magic == b"!ATA":
            file_off = dev_off + vol_base
            if dev_off % SECTOR != 0 or length == 0 or file_off + length > len(raw):
                raise ValueError(
                    f"Out-of-bounds/unaligned !ATA slot {slot} ({tag!r}): "
                    f"dev=0x{dev_off:X}, len=0x{length:X}, img_len=0x{len(raw):X}"
                )
            entries.append(
                AtaEntry(
                    slot=slot,
                    magic=magic,
                    tag=tag,
                    entry_id=eid,
                    dev_offset=dev_off,
                    file_offset=file_off,
                    length=length,
                    addr=addr,
                    entry_pt=entry_pt,
                    chksum=chksum,
                    vers=vers,
                    load_addr=load_addr,
                )
            )
        elif magic != b"\x00\x00\x00\x00":
            raise ValueError(f"Unexpected non-!ATA magic {magic!r} at slot {slot} (0x{rec_off:X})")

    osos_entries = [e for e in entries if e.tag in (b"soso", b"osos")]
    if len(osos_entries) != 1:
        raise ValueError(f"Expected 1 soso/osos entry, found {len(osos_entries)}")
    osos = osos_entries[0]

    dpua_entries = [e for e in entries if e.tag in (b"dpua", b"aupd")]
    if len(dpua_entries) > 1:
        raise ValueError(f"Expected at most 1 dpua/aupd entry, found {len(dpua_entries)}")

    tgt = target
    if tgt is None:
        for cand in TARGETS.values():
            if osos.length == cand.orig_osos_len:
                tgt = cand
                break
        if tgt is None and allow_patched and dpua_entries:
            de = dpua_entries[0]
            d_sha = hashlib.sha256(raw[de.file_offset : de.file_offset + de.length]).hexdigest()
            for cand in TARGETS.values():
                if any(d_sha == v_sha for _, _, v_sha, _, _ in cand.dpua_variants):
                    tgt = cand
                    break
        if tgt is None:
            raise ValueError(
                f"Unexpected stock OSOS geometry: dev=0x{osos.dev_offset:X}, "
                f"file=0x{osos.file_offset:X}, len=0x{osos.length:X}"
            )

    if osos.dev_offset != 0x4400 or osos.file_offset != OSOS_FILE_OFFSET:
        raise ValueError(
            f"Unexpected {tgt.name} OSOS geometry: dev=0x{osos.dev_offset:X}, "
            f"file=0x{osos.file_offset:X}, len=0x{osos.length:X}"
        )
    if not allow_patched and osos.length != tgt.orig_osos_len:
        raise ValueError(
            f"Unexpected stock {tgt.name} OSOS geometry: dev=0x{osos.dev_offset:X}, "
            f"file=0x{osos.file_offset:X}, len=0x{osos.length:X} (expected 0x{tgt.orig_osos_len:X})"
        )
    if allow_patched and not (tgt.orig_osos_len <= osos.length <= tgt.text_limit):
        raise ValueError(
            f"Patched {tgt.name} OSOS length 0x{osos.length:X} out of bounds "
            f"[0x{tgt.orig_osos_len:X}, 0x{tgt.text_limit:X}]"
        )

    osos_slice = raw[osos.file_offset : osos.file_offset + osos.length]
    osos_calc = sum(osos_slice) & 0xFFFFFFFF
    if osos_calc != osos.chksum:
        raise ValueError(
            f"Input OSOS checksum mismatch: stored=0x{osos.chksum:08X}, calc=0x{osos_calc:08X}"
        )
    if osos.length == tgt.orig_osos_len:
        stock_osos, input_osos_variant = normalize_to_stock_osos(osos_slice, target=tgt)
    else:
        if len(osos_slice) % 4 != 0 or osos_slice[-4:] != END_MARKER:
            raise ValueError("Patched OSOS unaligned or missing 55AA55AA end marker")
        stock_osos, input_osos_variant = b"", "patched"

    if not dpua_entries:
        dpua_entry = None
        dpua_variant = "absent"
        dpua_sha256 = None
        dpua_stored_chk = None
    else:
        dpua_entry = dpua_entries[0]
        dpua_bytes = raw[dpua_entry.file_offset : dpua_entry.file_offset + dpua_entry.length]
        dpua_sum = sum(dpua_bytes) & 0xFFFFFFFF
        dpua_sha256 = hashlib.sha256(dpua_bytes).hexdigest()
        dpua_stored_chk = dpua_entry.chksum
        dpua_variant = None
        for v_name, v_len, v_sha, v_sum, v_chk in tgt.dpua_variants:
            if (
                dpua_entry.length == v_len
                and dpua_sha256 == v_sha
                and dpua_sum == v_sum
                and dpua_stored_chk == v_chk
            ):
                dpua_variant = v_name
                break
        if dpua_variant is None:
            raise ValueError(
                f"Unrecognized or corrupted {tgt.name} dpua payload (len=0x{dpua_entry.length:X}, "
                f"sha={dpua_sha256[:16]}..., sum=0x{dpua_sum:08X}, chk=0x{dpua_stored_chk:08X})"
            )

    if len(raw) == MACPOD_32M_SIZE:
        kind = "macpod_32m"
    elif len(raw) == WINPOD_39M_SIZE:
        kind = "winpod_39m"
    elif len(raw) >= FIXED_PARTITION_MIN_SIZE and len(raw) % SECTOR == 0:
        kind = "partition_raw"
    else:
        kind = "compact_ata"

    return {
        "target": tgt.name,
        "orig_osos_len": tgt.orig_osos_len,
        "kind": kind,
        "input_size": len(raw),
        "vol_base": vol_base,
        "dir_base": dir_base,
        "fmt_ver": fmt_ver,
        "entries": entries,
        "osos_entry": osos,
        "dpua_entry": dpua_entry,
        "stock_osos": stock_osos,
        "input_osos_variant": input_osos_variant,
        "dpua_variant": dpua_variant,
        "dpua_sha256": dpua_sha256,
        "dpua_stored_chk": dpua_stored_chk,
    }


def repack_ata_container(
    base_raw: bytes,
    parsed: dict,
    extended_osos: bytes,
    target: TargetConfig | None = None,
) -> tuple[bytearray, dict]:
    """Repack extended OSOS into any !ATA container with collision-driven shifting and hibe removal."""
    tgt = target if target is not None else TARGETS[parsed.get("target", "mini2g")]
    if len(extended_osos) < tgt.orig_osos_len or len(extended_osos) > tgt.text_limit:
        raise ValueError(f"Extended OSOS size 0x{len(extended_osos):X} out of valid bounds")
    if len(extended_osos) % 4 != 0 or extended_osos[-4:] != END_MARKER:
        raise ValueError("Extended OSOS unaligned or missing 55AA55AA end marker")

    kind = parsed["kind"]
    vol_base = int(parsed["vol_base"])
    dir_base = int(parsed["dir_base"])
    entries: list[AtaEntry] = parsed["entries"]
    osos: AtaEntry = parsed["osos_entry"]

    orig_osos_end = osos.file_offset + tgt.orig_osos_len
    orig_osos_end_aligned = align512(orig_osos_end)
    extra = len(extended_osos) - tgt.orig_osos_len
    new_osos_end = osos.file_offset + len(extended_osos)
    new_osos_end_aligned = align512(new_osos_end)

    dropped_hibe = [e for e in entries if e is not osos and e.tag in (b"ebih", b"hibe")]
    kept_after = sorted(
        (e for e in entries if e is not osos and e.tag not in (b"ebih", b"hibe")),
        key=lambda e: e.dev_offset,
    )

    prev_limit = orig_osos_end_aligned
    for e in kept_after:
        if e.dev_offset < orig_osos_end_aligned:
            raise ValueError(
                f"Entry {e.tag_str()} at dev=0x{e.dev_offset:X} sits below OSOS end 0x{orig_osos_end_aligned:X}"
            )
        if e.dev_offset < prev_limit:
            raise ValueError(
                f"Overlapping !ATA entry {e.tag_str()} at dev=0x{e.dev_offset:X} < 0x{prev_limit:X}"
            )
        prev_limit = align512(e.file_offset + e.length)

    cursor = new_osos_end_aligned
    plan: list[tuple[AtaEntry, int]] = []
    for idx, e in enumerate(kept_after):
        if idx == 0 and extra > 0 and e.dev_offset == orig_osos_end_aligned:
            new_dev = orig_osos_end_aligned + align512(extra)
        elif e.dev_offset < cursor:
            new_dev = cursor
        else:
            new_dev = e.dev_offset
        plan.append((e, new_dev))
        cursor = align512(new_dev + vol_base + e.length)

    needed_end = cursor
    if kind == "compact_ata":
        out_size = align512(max(len(base_raw), needed_end))
        out = bytearray(base_raw)
        if out_size > len(out):
            out.extend(bytes(out_size - len(out)))
    else:
        if needed_end > len(base_raw):
            raise ValueError(
                f"Fixed {kind} partition overflow: needed 0x{needed_end:X} > size 0x{len(base_raw):X}"
            )
        out = bytearray(base_raw)

    # Move kept entries in descending dev_offset order so overlapping shifts never clobber sources
    for idx in range(len(plan) - 1, -1, -1):
        e, new_dev = plan[idx]
        if new_dev == e.dev_offset:
            continue
        delta = new_dev - e.dev_offset
        src_end = (
            min(len(base_raw), align512(e.file_offset + e.length))
            if kind == "compact_ata"
            else (e.file_offset + e.length)
        )
        if idx == 0 and extra > 0 and e.dev_offset == orig_osos_end_aligned:
            src_start = orig_osos_end
            out[src_start + delta : src_end + delta] = base_raw[src_start:src_end]
        else:
            src_start = e.dev_offset
            out[new_dev : new_dev + (src_end - src_start)] = base_raw[src_start:src_end]

    # Write extended OSOS and zero alignment slack ONLY when OSOS expanded
    out[osos.file_offset : new_osos_end] = extended_osos
    if extra > 0:
        if plan and plan[0][0].dev_offset == orig_osos_end_aligned:
            base_shift = plan[0][1] - plan[0][0].dev_offset
            out[new_osos_end : orig_osos_end + base_shift] = bytes(base_shift - extra)
        else:
            out[new_osos_end : new_osos_end_aligned] = bytes(new_osos_end_aligned - new_osos_end)

    # Rewrite !ATA directory contiguously from slot 0 (hole-free)
    new_osos_chk = sum(extended_osos) & 0xFFFFFFFF
    final_records: list[tuple[AtaEntry, int, int, int]] = [
        (osos, osos.dev_offset, len(extended_osos), new_osos_chk),
        *((e, new_dev, e.length, e.chksum) for e, new_dev in plan),
    ]
    max_orig_slot = max(e.slot for e in entries)
    for slot_idx, (e, dev_off, ln, chk) in enumerate(final_records):
        struct.pack_into(
            "<4s4sIIIIIIII",
            out,
            dir_base + slot_idx * DIR_RECORD_SIZE,
            e.magic,
            e.tag,
            e.entry_id,
            dev_off,
            ln,
            e.addr,
            e.entry_pt,
            chk,
            e.vers,
            e.load_addr,
        )
    for slot_idx in range(len(final_records), max_orig_slot + 1):
        rec_off = dir_base + slot_idx * DIR_RECORD_SIZE
        out[rec_off : rec_off + DIR_RECORD_SIZE] = EMPTY_DIR_SLOT

    dpua_shift = 0
    new_dpua_dev = None
    new_dpua_file = None
    for e, new_dev in plan:
        if e.tag in (b"dpua", b"aupd"):
            dpua_shift = new_dev - e.dev_offset
            new_dpua_dev = new_dev
            new_dpua_file = new_dev + vol_base
            break

    container_entries = []
    for slot_idx, (e, dev_off, ln, chk) in enumerate(final_records):
        d = e.to_dict(new_dev_offset=dev_off, new_length=ln, new_chksum=chk)
        d["slot"] = slot_idx
        d["shifted_bytes"] = dev_off - e.dev_offset
        container_entries.append(d)

    invalidated = [
        {**e.to_dict(), "reason": "hibernate_incompatible_with_patched_osos"}
        for e in dropped_hibe
    ]

    return out, {
        "osos_checksum": new_osos_chk,
        "dpua_shift_bytes": dpua_shift,
        "new_dpua_dev_offset": new_dpua_dev,
        "new_dpua_file_offset": new_dpua_file,
        "entries": container_entries,
        "invalidated_entries": invalidated,
        "output_size": len(out),
    }


def repack_mdfw(base_mdfw: bytes, extended_osos: bytes) -> tuple[bytearray, int, int]:
    """Compatibility wrapper over parse_ata_container + repack_ata_container."""
    parsed = parse_ata_container(base_mdfw)
    out, info = repack_ata_container(base_mdfw, parsed, extended_osos)
    return out, int(info["dpua_shift_bytes"]), int(info["osos_checksum"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--target",
        choices=tuple(TARGETS.keys()),
        default="mini2g",
        help="Target iPod hardware profile (default: mini2g)",
    )
    parser.add_argument(
        "--features",
        default=DEFAULT_FEATURES,
        help=f"Comma-separated list of features to enable (default: {DEFAULT_FEATURES})",
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=None,
        help="Input Apple !ATA partition dump (MacPod 32MiB, WinPod 39MiB, compact !ATA), .ipsw archive, or raw stock OSOS",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output full !ATA partition image (for ipodpatcher -r/-w) or .ipsw archive",
    )
    parser.add_argument(
        "--osos-output",
        type=Path,
        default=None,
        help="Standalone raw OSOS binary output (for ipodpatcher -wb / emulator, distinct from 8B-header .ipod)",
    )
    parser.add_argument("--elf", type=Path, default=None)
    parser.add_argument("--manifest", type=Path, default=None)
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--skip-verify", action="store_true")
    args = parser.parse_args()

    target = TARGETS[args.target]
    input_path = args.input if args.input is not None else target.default_input
    output_path = args.output if args.output is not None else target.default_output
    osos_out = args.osos_output if args.osos_output is not None else target.default_osos_output
    elf_out = args.elf if args.elf is not None else target.default_elf
    manifest_out = args.manifest if args.manifest is not None else target.default_manifest
    report_out = Path(
        os.path.abspath(args.report if args.report is not None else target.default_report)
    )
    report_out.parent.mkdir(parents=True, exist_ok=True)

    feature_names = [f.strip() for f in args.features.split(",") if f.strip()]
    if len(set(feature_names)) != len(feature_names):
        raise ValueError(f"Duplicate feature(s) in --features: {feature_names}")
    unknown = [f for f in feature_names if f not in FEATURE_REGISTRY]
    if unknown:
        raise ValueError(f"Unknown feature(s): {unknown}. Available: {sorted(FEATURE_REGISTRY)}")
    feature_set = set(feature_names)
    for name in feature_names:
        for dep in FEATURE_DEPENDENCIES.get(name, ()):
            if dep not in feature_set:
                raise ValueError(f"Feature {name!r} requires dependency {dep!r}")
    has_display_opts = ("album_view" in feature_set or "menu_scroll" in feature_set)

    def instantiate_feature(name: str) -> FeatureSpec:
        if name == "gapless":
            return build_gapless_feature(
                with_letters=("letters_scroll" in feature_set),
                with_sleep_eot=("sleep_eot" in feature_set),
                with_jack_resume=("jack_resume" in feature_set),
                with_backstack=("browse_backstack" in feature_set),
            )
        if name == "artists_comp":
            return build_artists_comp_feature(with_media_filter=("media_filter" in feature_set))
        if name == "media_filter":
            return build_media_filter_feature(
                with_artists_comp=("artists_comp" in feature_set),
                with_skip_shuffle=("skip_shuffle" in feature_set),
            )
        if name == "volume_limit":
            upstream_prefs = any(
                f in feature_set
                for f in ("hold_menu", "screen_lock", "screensaver", "bt_accessory", "iem_audio", "hw_tone", "artist_chrono")
            ) or has_display_opts
            upstream_settings = any(
                f in feature_set
                for f in (
                    "search",
                    "lyrics",
                    "hold_menu",
                    "screen_lock",
                    "screensaver",
                    "stopwatch",
                    "bt_accessory",
                    "iem_audio",
                    "artist_chrono",
                    "hw_tone",
                    "jack_resume",
                    "header_battery",
                    "skip_guard",
                    "media_actions",
                    "alarm_light",
                )
            ) or has_display_opts
            return build_volume_limit_feature(
                with_iem_audio=("iem_audio" in feature_set),
                with_bt_accessory=("bt_accessory" in feature_set),
                has_upstream_prefs=upstream_prefs,
                has_upstream_settings=upstream_settings,
            )
        if name == "np_actions":
            return build_np_actions_feature(
                with_otg=("otg_actions" in feature_set),
                with_media_actions=("media_actions" in feature_set),
                with_media_restart=("media_restart" in feature_set),
                with_browse_backstack=("browse_backstack" in feature_set),
                with_screen_lock=("screen_lock" in feature_set),
                with_screensaver=("screensaver" in feature_set),
                with_bt_accessory=("bt_accessory" in feature_set),
            )
        if name == "otg_actions":
            return build_otg_actions_feature(
                with_media_actions=("media_actions" in feature_set),
            )
        if name == "hold_menu":
            return build_hold_menu_feature(
                with_screen_lock=("screen_lock" in feature_set),
                with_screensaver=("screensaver" in feature_set),
                with_stopwatch=("stopwatch" in feature_set),
                with_display_opts=has_display_opts,
                with_bt_accessory=("bt_accessory" in feature_set),
                with_iem_audio=("iem_audio" in feature_set),
                with_artist_chrono=("artist_chrono" in feature_set),
                with_hw_tone=("hw_tone" in feature_set),
                with_jack_resume=("jack_resume" in feature_set),
                with_header_battery=("header_battery" in feature_set),
                with_skip_guard=("skip_guard" in feature_set),
                with_media_actions=("media_actions" in feature_set),
                with_alarm_light=("alarm_light" in feature_set),
                with_volume_limit=("volume_limit" in feature_set),
                with_lyrics=("lyrics" in feature_set),
                with_search=("search" in feature_set),
            )
        if name == "alarm_light":
            return build_alarm_light_feature(
                with_media_actions=("media_actions" in feature_set),
                with_skip_guard=(
                    has_display_opts
                    or "skip_guard" in feature_set
                    or "header_battery" in feature_set
                    or "jack_resume" in feature_set
                    or "hw_tone" in feature_set
                    or "artist_chrono" in feature_set
                    or "iem_audio" in feature_set
                    or "bt_accessory" in feature_set
                ),
                with_stopwatch=("stopwatch" in feature_set),
                with_screensaver=("screensaver" in feature_set),
                with_screen_lock=("screen_lock" in feature_set),
                with_hold_menu=("hold_menu" in feature_set),
                with_volume_limit=("volume_limit" in feature_set),
                with_lyrics=("lyrics" in feature_set),
                with_search=("search" in feature_set),
            )
        if name == "media_actions":
            return build_media_actions_feature(
                with_otg=("otg_actions" in feature_set),
                with_alarm_light=("alarm_light" in feature_set),
                with_volume_limit=("volume_limit" in feature_set),
                with_skip_guard=(
                    has_display_opts
                    or "skip_guard" in feature_set
                    or "header_battery" in feature_set
                    or "jack_resume" in feature_set
                    or "hw_tone" in feature_set
                    or "artist_chrono" in feature_set
                    or "iem_audio" in feature_set
                    or "bt_accessory" in feature_set
                ),
                with_stopwatch=("stopwatch" in feature_set),
                with_screensaver=("screensaver" in feature_set),
                with_screen_lock=("screen_lock" in feature_set),
                with_hold_menu=("hold_menu" in feature_set),
                with_lyrics=("lyrics" in feature_set),
                with_search=("search" in feature_set),
            )
        if name == "skip_guard":
            return build_skip_guard_feature(
                with_media_actions=("media_actions" in feature_set),
                with_alarm_light=("alarm_light" in feature_set),
                with_volume_limit=("volume_limit" in feature_set),
                with_header_battery=(
                    has_display_opts
                    or "header_battery" in feature_set
                    or "jack_resume" in feature_set
                    or "hw_tone" in feature_set
                    or "artist_chrono" in feature_set
                    or "iem_audio" in feature_set
                    or "bt_accessory" in feature_set
                ),
                with_stopwatch=("stopwatch" in feature_set),
                with_screensaver=("screensaver" in feature_set),
                with_screen_lock=("screen_lock" in feature_set),
                with_hold_menu=("hold_menu" in feature_set),
                with_lyrics=("lyrics" in feature_set),
                with_search=("search" in feature_set),
            )
        if name == "about_battery":
            return build_about_battery_feature(
                with_header_battery=("header_battery" in feature_set),
            )
        if name == "header_battery":
            return build_header_battery_feature(
                with_about_battery=("about_battery" in feature_set),
                with_skip_guard=("skip_guard" in feature_set),
                with_media_actions=("media_actions" in feature_set),
                with_alarm_light=("alarm_light" in feature_set),
                with_volume_limit=("volume_limit" in feature_set),
                with_jack_resume=("jack_resume" in feature_set),
                with_hw_tone=("hw_tone" in feature_set),
                with_artist_chrono=("artist_chrono" in feature_set),
                with_iem_audio=("iem_audio" in feature_set),
                with_bt_accessory=("bt_accessory" in feature_set),
                with_display_opts=has_display_opts,
                with_stopwatch=("stopwatch" in feature_set),
                with_screensaver=("screensaver" in feature_set),
                with_screen_lock=("screen_lock" in feature_set),
                with_hold_menu=("hold_menu" in feature_set),
                with_lyrics=("lyrics" in feature_set),
                with_search=("search" in feature_set),
            )
        if name == "jack_resume":
            return build_jack_resume_feature(
                with_header_battery=("header_battery" in feature_set),
                with_skip_guard=("skip_guard" in feature_set),
                with_media_actions=("media_actions" in feature_set),
                with_alarm_light=("alarm_light" in feature_set),
                with_volume_limit=("volume_limit" in feature_set),
                with_hw_tone=("hw_tone" in feature_set),
                with_artist_chrono=("artist_chrono" in feature_set),
                with_iem_audio=("iem_audio" in feature_set),
                with_bt_accessory=("bt_accessory" in feature_set),
                with_display_opts=has_display_opts,
                with_stopwatch=("stopwatch" in feature_set),
                with_screensaver=("screensaver" in feature_set),
                with_screen_lock=("screen_lock" in feature_set),
                with_hold_menu=("hold_menu" in feature_set),
                with_lyrics=("lyrics" in feature_set),
                with_search=("search" in feature_set),
                with_gapless=("gapless" in feature_set),
            )
        if name == "hw_tone":
            return build_hw_tone_feature(
                with_jack_resume=("jack_resume" in feature_set),
                with_header_battery=("header_battery" in feature_set),
                with_skip_guard=("skip_guard" in feature_set),
                with_media_actions=("media_actions" in feature_set),
                with_alarm_light=("alarm_light" in feature_set),
                with_volume_limit=("volume_limit" in feature_set),
                with_artist_chrono=("artist_chrono" in feature_set),
                with_iem_audio=("iem_audio" in feature_set),
                with_bt_accessory=("bt_accessory" in feature_set),
                with_display_opts=has_display_opts,
                with_stopwatch=("stopwatch" in feature_set),
                with_screensaver=("screensaver" in feature_set),
                with_screen_lock=("screen_lock" in feature_set),
                with_hold_menu=("hold_menu" in feature_set),
                with_lyrics=("lyrics" in feature_set),
                with_search=("search" in feature_set),
            )
        if name == "artist_chrono":
            return build_artist_chrono_feature(
                with_media_filter=("media_filter" in feature_set),
                with_letters_scroll=("letters_scroll" in feature_set),
                with_disc_headings=("disc_headings" in feature_set),
                with_hw_tone=("hw_tone" in feature_set),
                with_jack_resume=("jack_resume" in feature_set),
                with_header_battery=("header_battery" in feature_set),
                with_skip_guard=("skip_guard" in feature_set),
                with_media_actions=("media_actions" in feature_set),
                with_alarm_light=("alarm_light" in feature_set),
                with_volume_limit=("volume_limit" in feature_set),
                with_iem_audio=("iem_audio" in feature_set),
                with_bt_accessory=("bt_accessory" in feature_set),
                with_display_opts=has_display_opts,
                with_stopwatch=("stopwatch" in feature_set),
                with_screensaver=("screensaver" in feature_set),
                with_screen_lock=("screen_lock" in feature_set),
                with_hold_menu=("hold_menu" in feature_set),
                with_lyrics=("lyrics" in feature_set),
                with_search=("search" in feature_set),
            )
        if name == "iem_audio":
            return build_iem_audio_feature(
                with_artist_chrono=("artist_chrono" in feature_set),
                with_hw_tone=("hw_tone" in feature_set),
                with_jack_resume=("jack_resume" in feature_set),
                with_header_battery=("header_battery" in feature_set),
                with_skip_guard=("skip_guard" in feature_set),
                with_media_actions=("media_actions" in feature_set),
                with_alarm_light=("alarm_light" in feature_set),
                with_volume_limit=("volume_limit" in feature_set),
                with_bt_accessory=("bt_accessory" in feature_set),
                with_display_opts=has_display_opts,
                with_stopwatch=("stopwatch" in feature_set),
                with_screensaver=("screensaver" in feature_set),
                with_screen_lock=("screen_lock" in feature_set),
                with_hold_menu=("hold_menu" in feature_set),
                with_lyrics=("lyrics" in feature_set),
                with_search=("search" in feature_set),
            )
        if name == "browse_backstack":
            return build_browse_backstack_feature(
                with_screen_lock=("screen_lock" in feature_set),
                with_screensaver=("screensaver" in feature_set),
                with_search=("search" in feature_set),
                with_lyrics=("lyrics" in feature_set),
                with_stopwatch=("stopwatch" in feature_set),
                with_np_actions=("np_actions" in feature_set),
                with_gapless=("gapless" in feature_set),
            )
        if name == "bt_accessory":
            return build_bt_accessory_feature(
                with_iem_audio=("iem_audio" in feature_set),
                with_artist_chrono=("artist_chrono" in feature_set),
                with_hw_tone=("hw_tone" in feature_set),
                with_jack_resume=("jack_resume" in feature_set),
                with_header_battery=("header_battery" in feature_set),
                with_skip_guard=("skip_guard" in feature_set),
                with_media_actions=("media_actions" in feature_set),
                with_alarm_light=("alarm_light" in feature_set),
                with_volume_limit=("volume_limit" in feature_set),
                with_sleep_eot=("sleep_eot" in feature_set),
                with_display_opts=has_display_opts,
                with_stopwatch=("stopwatch" in feature_set),
                with_up_next=("up_next" in feature_set),
                with_screensaver=("screensaver" in feature_set),
                with_screen_lock=("screen_lock" in feature_set),
                with_hold_menu=("hold_menu" in feature_set),
                with_lyrics=("lyrics" in feature_set),
                with_search=("search" in feature_set),
                with_np_actions=("np_actions" in feature_set),
            )
        if name == "letters_scroll":
            return build_letters_scroll_feature(
                with_discs=("disc_headings" in feature_set),
                with_hotpaths=("scroll_hotpaths" in feature_set),
                with_artist_chrono=("artist_chrono" in feature_set),
            )
        if name == "disc_headings":
            return build_disc_headings_feature(
                with_i18n=("i18n" in feature_set),
                with_artist_chrono=("artist_chrono" in feature_set),
            )
        if name == "pomodoro":
            return build_pomodoro_feature(
                with_alarm_pattern=("alarm_pattern" in feature_set),
                with_i18n=("i18n" in feature_set),
                with_stopwatch=("stopwatch" in feature_set),
                with_up_next=("up_next" in feature_set),
                with_screen_lock=("screen_lock" in feature_set),
                with_screensaver=("screensaver" in feature_set),
                with_lyrics=("lyrics" in feature_set),
                with_search=("search" in feature_set),
            )
        if name == "stopwatch":
            return build_stopwatch_feature(
                with_pomodoro=("pomodoro" in feature_set),
                with_i18n=("i18n" in feature_set),
                with_display_opts=has_display_opts,
                with_bt_accessory=("bt_accessory" in feature_set),
                with_iem_audio=("iem_audio" in feature_set),
                with_artist_chrono=("artist_chrono" in feature_set),
                with_hw_tone=("hw_tone" in feature_set),
                with_jack_resume=("jack_resume" in feature_set),
                with_header_battery=("header_battery" in feature_set),
                with_skip_guard=("skip_guard" in feature_set),
                with_media_actions=("media_actions" in feature_set),
                with_alarm_light=("alarm_light" in feature_set),
                with_volume_limit=("volume_limit" in feature_set),
                with_up_next=("up_next" in feature_set),
                with_screensaver=("screensaver" in feature_set),
                with_screen_lock=("screen_lock" in feature_set),
                with_hold_menu=("hold_menu" in feature_set),
                with_lyrics=("lyrics" in feature_set),
                with_search=("search" in feature_set),
            )
        if name == "screen_lock":
            return build_screen_lock_feature(
                with_i18n=("i18n" in feature_set),
                with_stopwatch=("stopwatch" in feature_set),
                with_pomodoro=("pomodoro" in feature_set),
                with_up_next=("up_next" in feature_set),
                with_display_opts=has_display_opts,
                with_bt_accessory=("bt_accessory" in feature_set),
                with_iem_audio=("iem_audio" in feature_set),
                with_artist_chrono=("artist_chrono" in feature_set),
                with_hw_tone=("hw_tone" in feature_set),
                with_jack_resume=("jack_resume" in feature_set),
                with_header_battery=("header_battery" in feature_set),
                with_skip_guard=("skip_guard" in feature_set),
                with_media_actions=("media_actions" in feature_set),
                with_alarm_light=("alarm_light" in feature_set),
                with_volume_limit=("volume_limit" in feature_set),
                with_browse_backstack=("browse_backstack" in feature_set),
                with_hold_menu=("hold_menu" in feature_set),
                with_screensaver=("screensaver" in feature_set),
                with_lyrics=("lyrics" in feature_set),
                with_search=("search" in feature_set),
                with_np_actions=("np_actions" in feature_set),
            )
        if name == "lyrics":
            return build_lyrics_feature(
                with_gapless=("gapless" in feature_set),
                with_hold_menu=("hold_menu" in feature_set),
                with_screen_lock=("screen_lock" in feature_set),
                with_screensaver=("screensaver" in feature_set),
                with_stopwatch=("stopwatch" in feature_set),
                with_pomodoro=("pomodoro" in feature_set),
                with_up_next=("up_next" in feature_set),
                with_sleep_eot=("sleep_eot" in feature_set),
                with_display_opts=has_display_opts,
                with_bt_accessory=("bt_accessory" in feature_set),
                with_iem_audio=("iem_audio" in feature_set),
                with_artist_chrono=("artist_chrono" in feature_set),
                with_hw_tone=("hw_tone" in feature_set),
                with_jack_resume=("jack_resume" in feature_set),
                with_header_battery=("header_battery" in feature_set),
                with_skip_guard=("skip_guard" in feature_set),
                with_media_actions=("media_actions" in feature_set),
                with_alarm_light=("alarm_light" in feature_set),
                with_volume_limit=("volume_limit" in feature_set),
                with_search=("search" in feature_set),
                with_browse_backstack=("browse_backstack" in feature_set),
                with_np_actions=("np_actions" in feature_set),
            )
        if name == "search":
            return build_search_feature(
                with_screen_lock=("screen_lock" in feature_set),
                with_screensaver=("screensaver" in feature_set),
                with_gapless=("gapless" in feature_set),
                with_play_next=("play_next" in feature_set),
                with_browse_backstack=("browse_backstack" in feature_set),
                with_lyrics=("lyrics" in feature_set),
                with_hold_menu=("hold_menu" in feature_set),
                with_stopwatch=("stopwatch" in feature_set),
                with_pomodoro=("pomodoro" in feature_set),
                with_up_next=("up_next" in feature_set),
                with_display_opts=has_display_opts,
                with_bt_accessory=("bt_accessory" in feature_set),
                with_iem_audio=("iem_audio" in feature_set),
                with_artist_chrono=("artist_chrono" in feature_set),
                with_hw_tone=("hw_tone" in feature_set),
                with_jack_resume=("jack_resume" in feature_set),
                with_header_battery=("header_battery" in feature_set),
                with_skip_guard=("skip_guard" in feature_set),
                with_media_actions=("media_actions" in feature_set),
                with_alarm_light=("alarm_light" in feature_set),
                with_volume_limit=("volume_limit" in feature_set),
                with_np_actions=("np_actions" in feature_set),
            )
        if name == "screensaver":
            return build_screensaver_feature(
                with_hold_menu=("hold_menu" in feature_set),
                with_screen_lock=("screen_lock" in feature_set),
                with_search=("search" in feature_set),
                with_lyrics=("lyrics" in feature_set),
                with_stopwatch=("stopwatch" in feature_set),
                with_pomodoro=("pomodoro" in feature_set),
                with_up_next=("up_next" in feature_set),
                with_sleep_eot=("sleep_eot" in feature_set),
                with_display_opts=has_display_opts,
                with_bt_accessory=("bt_accessory" in feature_set),
                with_iem_audio=("iem_audio" in feature_set),
                with_artist_chrono=("artist_chrono" in feature_set),
                with_hw_tone=("hw_tone" in feature_set),
                with_jack_resume=("jack_resume" in feature_set),
                with_header_battery=("header_battery" in feature_set),
                with_about_battery=("about_battery" in feature_set),
                with_skip_guard=("skip_guard" in feature_set),
                with_media_actions=("media_actions" in feature_set),
                with_alarm_light=("alarm_light" in feature_set),
                with_volume_limit=("volume_limit" in feature_set),
                with_browse_backstack=("browse_backstack" in feature_set),
                with_np_actions=("np_actions" in feature_set),
            )
        if name == "play_next":
            return build_play_next_feature(
                with_gapless=("gapless" in feature_set),
                with_media_filter=("media_filter" in feature_set),
                with_queue_actions=("queue_actions" in feature_set),
                with_browse_actions=("browse_actions" in feature_set),
                with_artist_chrono=("artist_chrono" in feature_set),
                with_browse_backstack=("browse_backstack" in feature_set),
                with_up_next=("up_next" in feature_set),
                with_playlist_actions=("playlist_actions" in feature_set),
            )
        if name == "np_spoken_meta":
            return build_np_spoken_meta_feature(
                with_up_next=("up_next" in feature_set),
            )
        if name == "up_next":
            return build_up_next_feature(
                with_gapless=("gapless" in feature_set),
                with_skip_shuffle=("skip_shuffle" in feature_set),
                with_np_spoken_meta=("np_spoken_meta" in feature_set),
                with_stopwatch=("stopwatch" in feature_set),
                with_pomodoro=("pomodoro" in feature_set),
                with_bt_accessory=("bt_accessory" in feature_set),
                with_sleep_eot=("sleep_eot" in feature_set),
                with_screen_lock=("screen_lock" in feature_set),
                with_screensaver=("screensaver" in feature_set),
                with_lyrics=("lyrics" in feature_set),
                with_search=("search" in feature_set),
            )
        if name == "skip_shuffle":
            return build_skip_shuffle_feature(
                with_media_filter=("media_filter" in feature_set),
            )
        if name == "sleep_eot":
            return build_sleep_eot_feature(
                with_gapless=("gapless" in feature_set),
                with_bt_accessory=("bt_accessory" in feature_set),
                with_up_next=("up_next" in feature_set),
                with_lyrics=("lyrics" in feature_set),
                with_screensaver=("screensaver" in feature_set),
            )
        return FEATURE_REGISTRY[name]()

    features = [instantiate_feature(name) for name in feature_names]
    if has_display_opts:
        features.append(
            build_display_opts_feature(
                with_album_view=("album_view" in feature_set),
                with_menu_scroll=("menu_scroll" in feature_set),
                with_bt_accessory=("bt_accessory" in feature_set),
                with_iem_audio=("iem_audio" in feature_set),
                with_artist_chrono=("artist_chrono" in feature_set),
                with_hw_tone=("hw_tone" in feature_set),
                with_jack_resume=("jack_resume" in feature_set),
                with_header_battery=("header_battery" in feature_set),
                with_skip_guard=("skip_guard" in feature_set),
                with_media_actions=("media_actions" in feature_set),
                with_alarm_light=("alarm_light" in feature_set),
                with_volume_limit=("volume_limit" in feature_set),
                with_stopwatch=("stopwatch" in feature_set),
                with_screensaver=("screensaver" in feature_set),
                with_screen_lock=("screen_lock" in feature_set),
                with_hold_menu=("hold_menu" in feature_set),
                with_lyrics=("lyrics" in feature_set),
                with_search=("search" in feature_set),
            )
        )

    base_ata, ipsw_meta = load_ata_image_bytes(input_path)
    is_raw_osos = (
        ipsw_meta is None
        and len(base_ata) == target.orig_osos_len
        and base_ata[HEADER_MAGIC_OFFSET : HEADER_MAGIC_OFFSET + 4] != b"]ih["
    )
    if is_raw_osos:
        stock_osos, input_osos_variant = normalize_to_stock_osos(base_ata, target=target)
        parsed = None
    else:
        parsed = parse_ata_container(base_ata, target=target)
        stock_osos = parsed["stock_osos"]
        input_osos_variant = parsed["input_osos_variant"]

    composer = compose_resources(stock_osos, features, target=target)
    for feat in features:
        if feat.name == "pomodoro":
            pomo_open_atom = int(composer.meta["pomo_open_atom"])
            feat.defines = feat.defines + (f"POMO_OPEN_ATOM={pomo_open_atom}",)
        elif feat.name == "stopwatch":
            sw_open_atom = int(composer.meta["sw_open_atom"])
            feat.defines = feat.defines + (f"SW_OPEN_ATOM={sw_open_atom}",)
        elif feat.name == "screen_lock":
            sl_open_atom = int(composer.meta["sl_open_atom"])
            feat.defines = feat.defines + (f"SL_OPEN_ATOM={sl_open_atom}",)
        elif feat.name == "lyrics":
            lyr_open_atom = int(composer.meta["lyr_open_atom"])
            feat.defines = feat.defines + (f"LYR_OPEN_ATOM={lyr_open_atom}",)
        elif feat.name == "search":
            srch_open_atom = int(composer.meta["srch_open_atom"])
            feat.defines = feat.defines + (f"SRCH_OPEN_ATOM={srch_open_atom}",)
    features = resolve_features_for_target(features, target)

    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    elf_out.parent.mkdir(parents=True, exist_ok=True)
    osos_out.parent.mkdir(parents=True, exist_ok=True)
    manifest_out.parent.mkdir(parents=True, exist_ok=True)

    with TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        payload, bss_size, symbols, sec_sizes = compile_and_link_features(
            features, elf_out, tmp_dir, target=target
        )
        extended_osos_ba, applied_log, resource_tail_bytes = apply_features(
            stock_osos, features, payload, bss_size, symbols, composer, tmp_dir, target=target
        )
    extended_osos = bytes(extended_osos_ba)

    sec_sizes["resource_tail"] = resource_tail_bytes
    osos_out.write_bytes(extended_osos)

    if parsed is not None:
        out_ata_ba, repack_info = repack_ata_container(base_ata, parsed, extended_osos, target=target)
        out_ata = bytes(out_ata_ba)
        shift = int(repack_info["dpua_shift_bytes"])
        osos_chk = int(repack_info["osos_checksum"])
        written_out_bytes = write_ata_image_bytes(
            output_path, out_ata, ipsw_meta, default_firmware_member=target.default_ipsw_member
        )
        new_dpua_dev = repack_info["new_dpua_dev_offset"]
        new_dpua_file = repack_info["new_dpua_file_offset"]
        output_field = _rel_or_abs(output_path)
        output_mdfw_sha256 = hashlib.sha256(written_out_bytes).hexdigest()
        container_dict = {
            "kind": parsed["kind"],
            "input_is_ipsw": ipsw_meta is not None,
            "output_is_ipsw": output_path.suffix.lower() == ".ipsw",
            "ipsw_firmware_member": ipsw_meta["firmware_member"] if ipsw_meta is not None else None,
            "input_size": parsed["input_size"],
            "output_size": repack_info["output_size"],
            "output_ata_sha256": hashlib.sha256(out_ata).hexdigest(),
            "dir_base": f"0x{parsed['dir_base']:04X}",
            "vol_base": f"0x{parsed['vol_base']:03X}",
            "fmt_ver": parsed["fmt_ver"],
            "entries": repack_info["entries"],
            "invalidated_entries": repack_info["invalidated_entries"],
        }
        dpua_variant = parsed["dpua_variant"]
        dpua_sha256 = parsed["dpua_sha256"]
        dpua_stored_chk_str = (
            f"0x{parsed['dpua_stored_chk']:08X}" if parsed["dpua_stored_chk"] is not None else None
        )
    else:
        shift = 0
        osos_chk = sum(extended_osos) & 0xFFFFFFFF
        new_dpua_dev = None
        new_dpua_file = None
        output_field = None
        output_mdfw_sha256 = None
        container_dict = {
            "kind": "raw_osos",
            "input_is_ipsw": False,
            "output_is_ipsw": False,
            "ipsw_firmware_member": None,
            "input_size": len(base_ata),
            "output_size": len(extended_osos),
            "output_ata_sha256": None,
            "dir_base": None,
            "vol_base": None,
            "fmt_ver": None,
            "entries": [],
            "invalidated_entries": [],
        }
        dpua_variant = "absent"
        dpua_sha256 = None
        dpua_stored_chk_str = None

    total_headroom = target.text_limit - target.text_base - 4
    remaining_headroom = target.text_limit - len(extended_osos)
    manifest = {
        "target": target.name,
        "hw_ver": target.hw_ver,
        "iram_end": f"0x{target.iram_end:08X}",
        "features": feature_names,
        "input": _rel_or_abs(input_path),
        "output": output_field,
        "elf": _rel_or_abs(elf_out),
        "osos_bin": _rel_or_abs(osos_out),
        "text_base": f"0x{target.text_base:08X}",
        "text_limit": f"0x{target.text_limit:08X}",
        "bss_base": f"0x{target.bss_base:08X}",
        "sections": sec_sizes,
        "orig_osos_len": target.orig_osos_len,
        "new_osos_len": len(extended_osos),
        "added_osos_bytes": len(extended_osos) - target.orig_osos_len,
        "total_tail_budget_bytes": total_headroom,
        "remaining_tail_bytes": remaining_headroom,
        "osos_checksum": f"0x{osos_chk:08X}",
        "output_osos_sha256": hashlib.sha256(extended_osos).hexdigest(),
        "stock_osos_sha256": hashlib.sha256(stock_osos).hexdigest(),
        "input_osos_variant": input_osos_variant,
        "dpua_variant": dpua_variant,
        "dpua_sha256": dpua_sha256,
        "dpua_stored_checksum": dpua_stored_chk_str,
        "dpua_shift_bytes": shift,
        "new_dpua_dev_offset": f"0x{new_dpua_dev:06X}" if new_dpua_dev is not None else None,
        "new_dpua_file_offset": f"0x{new_dpua_file:06X}" if new_dpua_file is not None else None,
        "output_mdfw_sha256": output_mdfw_sha256,
        "container": container_dict,
        "applied": applied_log,
    }
    manifest_out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    out_desc = f"{output_path} + {osos_out}" if parsed is not None else f"{osos_out}"
    print(
        f"Built [{target.name}] {out_desc} "
        f"(container={container_dict['kind']}, features={len(feature_names)}, .text={sec_sizes['text']}B, "
        f".rodata={sec_sizes['rodata']}B, resource_tail={resource_tail_bytes}B, .bss={bss_size}B, "
        f"remaining_tail={remaining_headroom}B / {total_headroom}B, dpua_shift=0x{shift:X})"
    )

    if not args.skip_verify:
        if target.name == "mini2g":
            import verify_build_141

            verify_rc = verify_build_141.run_verification(
                mdfw_path=output_path,
                elf_path=elf_out,
                manifest_path=manifest_out,
                report_path=report_out,
            )
            if verify_rc != 0:
                return verify_rc
        elif target.name == "mini1g":
            import verify_mini1g_m3

            verify_rc = verify_mini1g_m3.run_verification(
                fw_path=output_path if parsed is not None else None,
                osos_path=osos_out,
                elf_path=elf_out,
                manifest_path=manifest_out,
                report_path=report_out,
                require_full_40=False,
            )
            if verify_rc != 0:
                return verify_rc
        else:
            print(
                f"NOTE: Skipping Mini 2G verify_build_141 on --target {target.name}; "
                "no standalone verifier is registered."
            )

    return 0


if __name__ == "__main__":
    sys.exit(main())
