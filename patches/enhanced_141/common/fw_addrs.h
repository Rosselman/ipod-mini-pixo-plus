/* Single-source firmware address table for Pixo OS 1.4.1 (Mini 2G / Mini 1G).
 * Auto-derived from extracted/mini1g_symbol_map.json (plus 4 verified low-ROM entries).
 * Compatible with C, preprocessed GNU ARM assembler (.S), and preprocessed linker.ld.
 * Do NOT add integer type suffixes (u/U) to these macros.
 */
#ifndef ENHANCED_141_COMMON_FW_ADDRS_H
#define ENHANCED_141_COMMON_FW_ADDRS_H

#ifdef TARGET_MINI1G
/* Mini 1G (PP5020, hw_ver == 4, 96 KiB IRAM) */
#define FW_TEXT_BASE               0x0033ECE4
#define FW_TEXT_LIMIT              0x00390000
#define FW_BSS_BASE                0x1452E6A8
#define FW_IRAM_BASE               0x40000000
#define FW_IRAM_END                0x40018000
#define FW_RESET_OUTPTRS_IRAM_ADDR 0x40017E8C

#define FW_A_000000EC            0x000000EC  /* ROM: FW_MEMCPY */
#define FW_A_00000348            0x00000348  /* ROM: FW_SDIV_141 */
#define FW_A_00014C14            0x00014794  /* ROM: bzero */
#define FW_A_00014DCC            0x0001494C  /* ROM: FW_UDIV_141 */
#define FW_A_00015774            0x000152F4  /* ROM: strlen */
#define FW_A_0001BACC            0x0001B64C  /* ROM */
#define FW_A_0001BBAC            0x0001B72C  /* ROM: about_or_header_bat_helper */
#define FW_A_00020C20            0x000207A0  /* ROM: FW_REGISTRY_LOOKUP */
#define FW_A_00020C58            0x000207D8  /* ROM: FW_RING_RELEASE_FN */
#define FW_A_00020C90            0x00020810  /* ROM */
#define FW_A_00022224            0x00021DA4  /* ROM: FW_VTABLE_DRV_PRI */
#define FW_A_000222AC            0x00021E2C  /* ROM: FW_VTABLE_DRV_SEC */
#define FW_A_00022AD0            0x00022650  /* ROM: VTABLE_VIEWPORT_141 */
#define FW_A_00023334            0x00022EB4  /* ROM: VTABLE_MODEL_141 */
#define FW_A_0002398C            0x0002350C  /* ROM: FW_VTABLE_AAC */
#define FW_A_00023A4C            0x000235CC  /* ROM: FW_VTABLE_I2S */
#define FW_A_00024460            0x00023FE0  /* ROM: FW_VTABLE_ALAC */
#define FW_A_00026318            0x00025E98  /* ROM: FW_VTABLE_MEDIA_UI, VTABLE_UI_141 */
#define FW_A_00028CAC            0x0002882C  /* ROM: FW_VTABLE_CONVERTER */
#define FW_A_00028E24            0x000289A4  /* ROM: VTABLE_LIST_141 */
#define FW_A_0002DDB8            0x0002D940  /* ROM */
#define FW_A_00030080            0x0002FC08  /* ROM */
#define FW_A_0003134C            0x00030ED4  /* ROM: FW_STREAM_SKIP_141 */
#define FW_A_00033D28            0x000338B0  /* ROM */
#define FW_A_00038680            0x00038208  /* ROM: Screen::begin_batch */
#define FW_A_000397C8            0x00039350  /* ROM */
#define FW_A_0003BEB4            0x0003BA5C  /* ROM */
#define FW_A_0003C560            0x0003C108  /* ROM */
#define FW_A_0003CC40            0x0003C7E8  /* ROM */
#define FW_A_0003D0E0            0x0003CC88  /* ROM */
#define FW_A_0003D124            0x0003CCCC  /* ROM */
#define FW_A_0003EAA4            0x0003E64C  /* ROM */
#define FW_A_00040CDC            0x00040884  /* ROM */
#define FW_A_00043444            0x00042FEC  /* ROM: TrackCache::acquire */
#define FW_A_000463FC            0x00045FA4  /* ROM */
#define FW_A_00046458            0x00046000  /* ROM */
#define FW_A_00046480            0x00046028  /* ROM */
#define FW_A_00046FAC            0x00046B54  /* ROM */
#define FW_A_00047458            0x00047000  /* ROM: GrafPort::blit_bitmap */
#define FW_A_00047984            0x0004752C  /* ROM */
#define FW_A_00047A58            0x00047600  /* ROM */
#define FW_A_00047A70            0x00047618  /* ROM */
#define FW_A_00047F0C            0x00047AB4  /* ROM */
#define FW_A_000488B0            0x00048458  /* ROM */
#define FW_A_00048A00            0x000485A8  /* ROM */
#define FW_A_00048E3C            0x000489E4  /* ROM */
#define FW_A_00048F3C            0x00048AE4  /* ROM */
#define FW_A_00048F44            0x00048AEC  /* ROM */
#define FW_A_00048F58            0x00048B00  /* ROM */
#define FW_A_0004A7C0            0x0004A368  /* ROM */
#define FW_A_0004A7CC            0x0004A374  /* ROM */
#define FW_A_0004A7E4            0x0004A38C  /* ROM */
#define FW_A_0004B8D8            0x0004B480  /* ROM: FW_READER_READ_141 */
#define FW_A_0004BB8C            0x0004B734  /* ROM: FW_PM_SET_TIMEOUT */
#define FW_A_0004BC5C            0x0004B804  /* ROM: FW_PM_HOLD_AWAKE */
#define FW_A_0004C4B8            0x0004C16C  /* ROM */
#define FW_A_0004C4E0            0x0004C194  /* ROM */
#define FW_A_0004C5EC            0x0004C2A0  /* ROM */
#define FW_A_0004F610            0x0004F2C4  /* ROM */
#define FW_A_000514C8            0x0005117C  /* ROM */
#define FW_A_000514F8            0x000511AC  /* ROM */
#define FW_A_00051AB8            0x0005176C  /* ROM */
#define FW_A_00055438            0x000550EC  /* ROM: MFIL::open timeout exit */
#define FW_A_000576B4            0x00057368  /* ROM: FW_LIST_DRAW_ROW_141 */
#define FW_A_000585B4            0x00058268  /* ROM: BitmapView::paint */
#define FW_A_00058C18            0x000588CC  /* ROM: FW_CTX_DRAW_TEXT_141 */
#define FW_A_00059490            0x00059144  /* ROM */
#define FW_A_00059798            0x0005944C  /* ROM */
#define FW_A_0005AB04            0x0005A7B8  /* ROM: FW_LIST_DRAW_141 */
#define FW_A_0005B224            0x0005AED8  /* ROM */
#define FW_A_0005D010            0x0005CCC4  /* ROM */
#define FW_A_0005E314            0x0005DFC8  /* ROM */
#define FW_A_0005E380            0x0005E034  /* ROM: Screen::end_batch */
#define FW_A_0006019C            0x0005FE50  /* ROM: FW_CLICKER_CLICK_141 */
#define FW_A_000601E4            0x0005FE98  /* ROM */
#define FW_A_00060514            0x000601C8  /* ROM */
#define FW_A_00061848            0x000614FC  /* ROM */
#define FW_A_00061E20            0x00061AD4  /* ROM */
#define FW_A_000623FC            0x000620B0  /* ROM */
#define FW_A_000630AC            0x00062D60  /* ROM */
#define FW_A_00063BC8            0x0006387C  /* ROM: TrackCache::purge_all */
#define FW_A_00064284            0x00063F38  /* ROM: FW_RENDERER_FLASH_SONG_141 */
#define FW_A_00064644            0x000642F8  /* ROM: View::setup_ctx */
#define FW_A_00064848            0x000644FC  /* ROM: FW_LIST_SETUP_CTX_141 */
#define FW_A_00066FC4            0x00066C78  /* ROM */
#define FW_A_00067160            0x00066E14  /* ROM */
#define FW_A_000671F0            0x00066EA4  /* ROM */
#define FW_A_00068830            0x000684E4  /* ROM: Settings::home_mask */
#define FW_A_00068840            0x000684F4  /* ROM: Settings::home_mask_default */
#define FW_A_00068954            0x00068608  /* ROM: Settings::home_mask_ret0 */
#define FW_A_00069038            0x00068CEC  /* ROM */
#define FW_A_000690D8            0x00068D8C  /* ROM */
#define FW_A_000691CC            0x00068E80  /* ROM */
#define FW_A_00069254            0x00068F08  /* ROM */
#define FW_A_00069280            0x00068F34  /* ROM */
#define FW_A_000693D0            0x00069084  /* ROM */
#define FW_A_00069604            0x000692B8  /* ROM: FW_NOW_MS_141 */
#define FW_A_0006966C            0x00069320  /* ROM */
#define FW_A_00069B2C            0x000697E0  /* ROM */
#define FW_A_0006B470            0x0006B124  /* ROM: FW_HDD_IS_SPINNING */
#define FW_A_0006B614            0x0006B2C8  /* ROM: FW_ITEM_AT */
#define FW_A_0006B6C0            0x0006B374  /* ROM */
#define FW_A_0006B7E4            0x0006B498  /* ROM */
#define FW_A_0006BE34            0x0006BAE8  /* ROM */
#define FW_A_0006C354            0x0006C008  /* ROM */
#define FW_A_0006C708            0x0006C3BC  /* ROM: FW_UI_INDEXED_PROP_141 */
#define FW_A_0006D27C            0x0006CF30  /* ROM */
#define FW_A_0006D2F0            0x0006CFA4  /* ROM: PrefsBridge::get_home_mask */
#define FW_A_0006D2FC            0x0006CFB0  /* ROM: Settings::is_home_visible */
#define FW_A_0006E3D0            0x0006E084  /* ROM */
#define FW_A_0006E454            0x0006E108  /* ROM */
#define FW_A_0006E558            0x0006E20C  /* ROM */
#define FW_A_0006E5E4            0x0006E298  /* ROM */
#define FW_A_0006E674            0x0006E328  /* ROM */
#define FW_A_0006E728            0x0006E3DC  /* ROM */
#define FW_A_0006E7CC            0x0006E480  /* ROM */
#define FW_A_0006EB24            0x0006E7D8  /* ROM */
#define FW_A_0006EC8C            0x0006E940  /* ROM: FW_ITEM_RANK */
#define FW_A_0006F044            0x0006ECF8  /* ROM */
#define FW_A_0006F214            0x0006EEC8  /* ROM */
#define FW_A_0006F26C            0x0006EF20  /* ROM */
#define FW_A_0006F6A0            0x0006F36C  /* ROM */
#define FW_A_0006FD6C            0x0006FA38  /* ROM: FW_MODEL_GET_PROP_141 */
#define FW_A_00070440            0x0007010C  /* ROM */
#define FW_A_000705C0            0x0007028C  /* ROM */
#define FW_A_0007099C            0x00070668  /* ROM */
#define FW_A_000709DC            0x000706A8  /* ROM */
#define FW_A_00070A00            0x000706CC  /* ROM */
#define FW_A_00070A20            0x000706EC  /* ROM */
#define FW_A_00070A28            0x000706F4  /* ROM */
#define FW_A_00070A30            0x000706FC  /* ROM */
#define FW_A_00070A34            0x00070700  /* ROM */
#define FW_A_00070E30            0x00070AFC  /* ROM */
#define FW_A_00070FAC            0x00070C78  /* ROM */
#define FW_A_000714CC            0x00071198  /* ROM */
#define FW_A_000714DC            0x000711A8  /* ROM */
#define FW_A_00071550            0x0007121C  /* ROM */
#define FW_A_000716DC            0x000713A8  /* ROM */
#define FW_A_00071714            0x000713E0  /* ROM */
#define FW_A_00072D58            0x00072A24  /* ROM: FW_UI_SONGS_COUNT_141 */
#define FW_A_00073028            0x00072CF4  /* ROM: StringTable::get_ptr */
#define FW_A_000731C0            0x00072E8C  /* ROM */
#define FW_A_00073898            0x00073564  /* ROM */
#define FW_A_00074ADC            0x000747A8  /* ROM */
#define FW_A_00074B28            0x000747F4  /* ROM */
#define FW_A_00074F58            0x00074C24  /* ROM: Track::get_title_ptr */
#define FW_A_0007593C            0x00075608  /* ROM */
#define FW_A_00075DD4            0x00075AA0  /* ROM */
#define FW_A_00075EFC            0x00075BC8  /* ROM */
#define FW_A_00076278            0x00075F44  /* ROM: FW_MP3_XING_PROBE */
#define FW_A_00077A78            0x00077744  /* ROM */
#define FW_A_00078A44            0x00078710  /* ROM */
#define FW_A_00078DA0            0x00078A6C  /* ROM: MediaUI::on_usb_connect+0x2C */
#define FW_A_0007B278            0x0007AF44  /* ROM: FW_LIST_KEY_141 */
#define FW_A_0007C954            0x0007C620  /* ROM */
#define FW_A_0007C958            0x0007C624  /* ROM: renderer ui_event+4 */
#define FW_A_0007D118            0x0007CDE4  /* ROM: MediaUI::timer_tick_poll epilogue */
#define FW_A_0007D1A4            0x0007CE70  /* ROM: MediaUI::timer_tick_poll stock timer */
#define FW_A_0007D4C8            0x0007D194  /* ROM: FW_LIST_EVENT_141 */
#define FW_A_0007EE68            0x0007EB34  /* ROM */
#define FW_A_00082498            0x00082164  /* ROM */
#define FW_A_000824F4            0x000821C0  /* ROM */
#define FW_A_0008255C            0x00082228  /* ROM */
#define FW_A_000831D4            0x00082EA0  /* ROM */
#define FW_A_000834C0            0x0008318C  /* ROM: hal_is_hold_locked */
#define FW_A_0008385C            0x00083528  /* ROM: FW_NOW_US_141 */
#define FW_A_00083874            0x00083540  /* ROM */
#define FW_A_00085344            0x00085010  /* ROM: FW_MONITOR_PLAYING */
#define FW_A_00085498            0x00085164  /* ROM: FW_EARLY_WAKE */
#define FW_A_00087184            0x00086E50  /* ROM: FW_TIMER_INIT_141 */
#define FW_A_0008A5BC            0x0008A288  /* ROM: WheelEvent::get_delta */
#define FW_A_0008A83C            0x0008A508  /* ROM */
#define FW_A_0008C2DC            0x0008BFA8  /* ROM: FW_LIST_INVALIDATE_141 */
#define FW_A_0008C380            0x0008C04C  /* ROM */
#define FW_A_0008C4FC            0x0008C1C8  /* ROM */
#define FW_A_0008C524            0x0008C1F0  /* ROM */
#define FW_A_0008C664            0x0008C330  /* ROM: Script::dispatch_command */
#define FW_A_0008CE88            0x0008CB54  /* ROM */
#define FW_A_0008CF08            0x0008CBD4  /* ROM */
#define FW_A_0008D350            0x0008D01C  /* ROM */
#define FW_A_0008D590            0x0008D25C  /* ROM */
#define FW_A_0008DA7C            0x0008D748  /* ROM: TrackCache::has_busy */
#define FW_A_0008DBF8            0x0008D8C4  /* ROM: Event::get_wheel_delta */
#define FW_A_0008DC64            0x0008D930  /* ROM */
#define FW_A_0008DC80            0x0008D94C  /* ROM */
#define FW_A_0008DDDC            0x0008DAA8  /* ROM */
#define FW_A_0008DE20            0x0008DAEC  /* ROM */
#define FW_A_0008DF4C            0x0008DC18  /* ROM: FW_TITLE_CLASSIFIER_141 */
#define FW_A_0008E9C8            0x0008E694  /* ROM */
#define FW_A_0008E9EC            0x0008E6B8  /* ROM */
#define FW_A_0008EA34            0x0008E700  /* ROM: VFS::get_size_seek */
#define FW_A_0008EA68            0x0008E734  /* ROM */
#define FW_A_0008EAD4            0x0008E7A0  /* ROM */
#define FW_A_0008EB0C            0x0008E7D8  /* ROM: VFS::seek64 (ADS 1.2: r0=fd, r1=off_lo, r2=off_hi) */
#define FW_A_0008EB4C            0x0008E818  /* ROM: VFS::unlink_path */
#define FW_A_0008ECDC            0x0008E9A8  /* ROM */
#define FW_A_0008FB2C            0x0008F7F8  /* ROM */
#define FW_A_0008FB80            0x0008F84C  /* ROM */
#define FW_A_0009155C            0x00091228  /* ROM: RTOS_sleep_ms */
#define FW_A_0009158C            0x00091258  /* ROM */
#define FW_A_0009179C            0x00091468  /* ROM */
#define FW_A_00091A18            0x000916E4  /* ROM */
#define FW_A_00091AFC            0x000917C8  /* ROM */
#define FW_A_00091C00            0x000918CC  /* ROM */
#define FW_A_00092018            0x00091CE4  /* ROM: FW_LIST_GET_SELECTED_141 */
#define FW_A_00092664            0x00092330  /* ROM */
#define FW_A_00092730            0x000923FC  /* ROM */
#define FW_A_00093A78            0x00093744  /* ROM */
#define FW_A_00094A28            0x000946F4  /* ROM */
#define FW_A_000962A0            0x00095F6C  /* ROM: FW_CTX_MEASURE_TEXT_141 */
#define FW_A_0009642C            0x000960F8  /* ROM: FW_TPLY_RELEASE_FN */
#define FW_A_000964E8            0x000961B4  /* ROM */
#define FW_A_000966CC            0x00096398  /* ROM: FW_DB_MALLOC_141 */
#define FW_A_000966D4            0x000963A0  /* ROM: FW_MALLOC */
#define FW_A_000976F8            0x000973C4  /* ROM */
#define FW_A_000978A0            0x0009756C  /* ROM: FW_CTX_MOVE_TO_141 */
#define FW_A_000979CC            0x00097698  /* ROM: Event::classify_key */
#define FW_A_00097B98            0x00097864  /* ROM */
#define FW_A_00097F10            0x00097BDC  /* ROM: Window::next_dirty_rect */
#define FW_A_000985C0            0x0009828C  /* ROM */
#define FW_A_00098E8C            0x00098B58  /* ROM: STOCK_NEXT */
#define FW_A_000992B0            0x00098F7C  /* ROM */
#define FW_A_00099C64            0x00099930  /* ROM */
#define FW_A_00099D4C            0x00099A18  /* ROM */
#define FW_A_00099D50            0x00099A1C  /* ROM */
#define FW_A_0009A21C            0x00099EE8  /* ROM: FW_TMR_MUTEX_LOCK */
#define FW_A_0009A26C            0x00099F38  /* ROM */
#define FW_A_0009A85C            0x0009A528  /* ROM: FW_TMR_MUTEX_UNLOCK */
#define FW_A_0009AB8C            0x0009A858  /* ROM: RTOS::sleep_10ms_wrapper */
#define FW_A_0009A908            0x0009A5D4  /* ROM */
#define FW_A_0009D250            0x0009CF1C  /* ROM */
#define FW_A_0009D37C            0x0009D048  /* ROM */
#define FW_A_0009DA78            0x0009D744  /* ROM */
#define FW_A_0009DE2C            0x0009DAF8  /* ROM: VFS::unmount_try */
#define FW_A_0009F054            0x0009ED20  /* ROM: FW_CTX_FILL_RECT_141 */
#define FW_A_0009F39C            0x0009F068  /* ROM: FW_LIST_VISIBILITY_141 */
#define FW_A_000A1284            0x000A0F50  /* ROM */
#define FW_A_000A16F0            0x000A13BC  /* ROM: play_from_list_pick */
#define FW_A_000A16F4            0x000A13C0  /* ROM */
#define FW_A_000A1D04            0x000A19D0  /* ROM: AudioPlayer::prev */
#define FW_A_000A1D08            0x000A19D4  /* ROM: AudioPlayer::prev+4 */
#define FW_A_000A1DA4            0x000A1A70  /* ROM */
#define FW_A_000A20FC            0x000A1DC8  /* ROM: FW_STAGE_AFTER_BL */
#define FW_A_000A21C4            0x000A1E90  /* ROM: FW_REQUEST_ALLOC_ERR */
#define FW_A_000A21DC            0x000A1EA8  /* ROM: AudioPlayer::dispose_req */
#define FW_A_000A2220            0x000A1EEC  /* ROM */
#define FW_A_000A2224            0x000A1EF0  /* ROM */
#define FW_A_000A22DC            0x000A1FA8  /* ROM: FW_STAGE_RET_3 */
#define FW_A_000A22F0            0x000A1FBC  /* ROM */
#define FW_A_000A2300            0x000A1FCC  /* ROM */
#define FW_A_000A235C            0x000A2028  /* ROM */
#define FW_A_000A2540            0x000A220C  /* ROM */
#define FW_A_000A2598            0x000A2264  /* ROM: FW_FIND_NEXT_ITEM */
#define FW_A_000A2BDC            0x000A28A8  /* ROM: AudioPlayer::skip */
#define FW_A_000A2BE0            0x000A28AC  /* ROM: AudioPlayer::skip+4 */
#define FW_A_000A2CC4            0x000A2990  /* ROM: FW_STAGE_RET_2 */
#define FW_A_000A2E00            0x000A2ACC  /* ROM: AudioPlayer::toggle_pause */
#define FW_A_000A2E04            0x000A2AD0  /* ROM */
#define FW_A_000A2EC0            0x000A2B8C  /* ROM */
#define FW_A_000A2EC4            0x000A2B90  /* ROM */
#define FW_A_000A2FD0            0x000A2C9C  /* ROM: FW_STAGE_RET_1 */
#define FW_A_000A2FF4            0x000A2CC0  /* ROM */
#define FW_A_000A330C            0x000A2FD8  /* ROM: AudioPlayer::skip_prev */
#define FW_A_000A3310            0x000A2FDC  /* ROM: AudioPlayer::skip_prev+4 */
#define FW_A_000A35B0            0x000A327C  /* ROM: AudioPlayer::set_item */
#define FW_A_000A385C            0x000A3528  /* ROM: AudioPlayer::set_item after trch acquire */
#define FW_A_000A3F0C            0x000A3BD8  /* ROM */
#define FW_A_000A3FCC            0x000A3C98  /* ROM */
#define FW_A_000A4008            0x000A3CD4  /* ROM */
#define FW_A_000A410C            0x000A3DD8  /* ROM */
#define FW_A_000A4110            0x000A3DDC  /* ROM */
#define FW_A_000A4768            0x000A4434  /* ROM */
#define FW_A_000A4D28            0x000A49F4  /* ROM: FW_ITEM_ELIG */
#define FW_A_000A4D2C            0x000A49F8  /* ROM */
#define FW_A_000A4E44            0x000A4B10  /* ROM */
#define FW_A_000A5804            0x000A54D0  /* ROM: FW_LIST_REVEAL_TOP_141 */
#define FW_A_000A5EA4            0x000A5B70  /* ROM */
#define FW_A_000A6D2C            0x000A69F8  /* ROM */
#define FW_A_000A6FA0            0x000A6C6C  /* ROM: STOCK_PREV */
#define FW_A_000A965C            0x000A9328  /* ROM: BacklightFilter::on_event+4 */
#define FW_A_000A9700            0x000A93CC  /* ROM */
#define FW_A_000AB500            0x000AB1EC  /* ROM */
#define FW_A_000AB96C            0x000AB658  /* ROM */
#define FW_A_000ABD98            0x000ABA84  /* ROM */
#define FW_A_000AF0DC            0x000AEDC8  /* ROM */
#define FW_A_000B05EC            0x000B02D8  /* ROM */
#define FW_A_000B0A34            0x000B0720  /* ROM */
#define FW_A_000B0A44            0x000B0730  /* ROM: FW_MHIT_LOOP_TEST */
#define FW_A_000B5000            0x000B4CEC  /* ROM: VFS::unmount_data_drive_blocking epilogue */
#define FW_A_000B5294            0x000B4F80  /* ROM: TrackCache::set_lookahead */
#define FW_A_000B185C            0x000B1548  /* ROM */
#define FW_A_000B6D40            0x000B6A2C  /* ROM */
#define FW_A_000B92E4            0x000B8FE4  /* ROM: FW_LIST_REVEAL_SELECTED_141 */
#define FW_A_000B9378            0x000B9078  /* ROM */
#define FW_A_000BD470            0x000BD170  /* ROM */
#define FW_A_000BE920            0x000BE620  /* ROM */
#define FW_A_000BEAFC            0x000BE7FC  /* ROM */
#define FW_A_000BEB34            0x000BE834  /* ROM */
#define FW_A_000BEB6C            0x000BE86C  /* ROM */
#define FW_A_000BFC14            0x000BF914  /* ROM */
#define FW_A_000BFCF4            0x000BF9F4  /* ROM */
#define FW_A_000BFD90            0x000BFA90  /* ROM */
#define FW_A_000C1300            0x000C1000  /* ROM */
#define FW_A_000C1560            0x000C1260  /* ROM */
#define FW_A_000C2AA8            0x000C27A8  /* ROM */
#define FW_A_000C3660            0x000C34C8  /* ROM */
#define FW_A_000C3B40            0x000C39A8  /* ROM: FW_CTX_SET_SURFACE_CLIP_141 */
#define FW_A_000C3DA4            0x000C3C0C  /* ROM: FW_CTX_SET_COLOR_141 */
#define FW_A_000C3DAC            0x000C3C14  /* ROM: FW_CTX_SET_STYLE_141 */
#define FW_A_000C4084            0x000C3EEC  /* ROM */
#define FW_A_000C40BC            0x000C3F24  /* ROM */
#define FW_A_000C4358            0x000C41C0  /* ROM */
#define FW_A_000C4374            0x000C41DC  /* ROM: Settings::set_home_visible */
#define FW_A_000C43E8            0x000C4250  /* ROM */
#define FW_A_000C4574            0x000C43DC  /* ROM */
#define FW_A_000C4650            0x000C44B8  /* ROM */
#define FW_A_000C4AA8            0x000C4910  /* ROM: GrafPort::set_blit_mode */
#define FW_A_000C4BC0            0x000C4A28  /* ROM */
#define FW_A_000C4C20            0x000C4A88  /* ROM */
#define FW_A_000C4CBC            0x000C4B24  /* ROM */
#define FW_A_000C4E74            0x000C4CDC  /* ROM */
#define FW_A_000C5E40            0x000C5CA8  /* ROM: Settings::set_property_home_bool */
#define FW_A_000C5EAC            0x000C5D14  /* ROM */
#define FW_A_000C61E8            0x000C6050  /* ROM */
#define FW_A_000C62E8            0x000C6150  /* ROM */
#define FW_A_000C63FC            0x000C6264  /* ROM */
#define FW_A_000C6BCC            0x000C6A34  /* ROM */
#define FW_A_000C6DB4            0x000C6C1C  /* ROM: FW_TIMER_SET_INTERVAL_141, FW_TMR_SET_PERIOD */
#define FW_A_000C7224            0x000C708C  /* ROM */
#define FW_A_000C83B0            0x000C8218  /* ROM */
#define FW_A_000C94C8            0x000C9330  /* ROM */
#define FW_A_000C996C            0x000C97D4  /* ROM */
#define FW_A_000C9F98            0x000C9E00  /* ROM: FW_LIST_SELECT_141 */
#define FW_A_000C9FB0            0x000C9E18  /* ROM: FW_LIST_SELECT_NOTIFY_141 */
#define FW_A_000CA2B8            0x000CA120  /* ROM */
#define FW_A_000CA448            0x000CA2B0  /* ROM */
#define FW_A_000CAAE0            0x000CA948  /* ROM */
#define FW_A_000CAAE4            0x000CA94C  /* ROM */
#define FW_A_000CB918            0x000CB780  /* ROM */
#define FW_A_000CB96C            0x000CB7D4  /* ROM */
#define FW_A_000CBA30            0x000CB898  /* ROM: FW_TIMER_START_141, FW_TMR_START */
#define FW_A_000CC2CC            0x000CC134  /* ROM: MusicQuery::load_itunesdb epilogue */
#define FW_A_000CC2D0            0x000CC138  /* ROM */
#define FW_A_000CC7F4            0x000CC65C  /* ROM: FW_TIMER_STOP_141 */
#define FW_A_000CC98C            0x000CC7F4  /* ROM */
#define FW_A_000CFBD8            0x000CFA40  /* ROM: on_playback_progress_tick */
#define FW_A_000CFBDC            0x000CFA44  /* ROM */
#define FW_A_000D2060            0x000D1EC8  /* ROM */
#define FW_A_000D2488            0x000D22F0  /* ROM */
#define FW_A_000D24F4            0x000D235C  /* ROM */
#define FW_A_000D254C            0x000D23B4  /* ROM: FW_UI_MALLOC_141 */
#define FW_A_000D3E1C            0x000D3C84  /* ROM: FW_MP3_PROBE_RET */
#define FW_A_000D4C68            0x000D4AD0  /* ROM: FW_DISPATCH_FILE_FALLBACK */
#define FW_A_000D4CB8            0x000D4B20  /* ROM: FW_STAGE_TAIL */
#define FW_A_000D51C0            0x000D5028  /* ROM: FW_TPLY_ELAPSED_MS */
#define FW_A_000D54BC            0x000D5324  /* ROM: tply_stop_engine_global */
#define FW_A_000D5504            0x000D536C  /* ROM: FW_TPLY_DISPOSE */
#define FW_A_000D57E8            0x000D5650  /* ROM */
#define FW_A_000D59B4            0x000D581C  /* ROM */
#define FW_A_000D59E8            0x000D5850  /* ROM */
#define FW_A_000D7E90            0x000D7D30  /* ROM */
#define FW_A_000D7F60            0x000D7E00  /* ROM */
#define FW_A_000D8170            0x000D8010  /* ROM */
#define FW_A_000D89D0            0x000D8870  /* ROM */
#define FW_A_000D8B2C            0x000D89CC  /* ROM */
#define FW_A_000D8B7C            0x000D8A1C  /* ROM */
#define FW_A_000D8C88            0x000D8B28  /* ROM */
#define FW_A_000D92BC            0x000D915C  /* ROM */
#define FW_A_000D9478            0x000D9318  /* ROM */
#define FW_A_000D96D0            0x000D9570  /* ROM */
#define FW_A_000D9AC0            0x000D9960  /* ROM */
#define FW_A_000D9E9C            0x000D9D3C  /* ROM */
#define FW_A_000DA658            0x000DA4F8  /* ROM */
#define FW_A_000DA7B4            0x000DA654  /* ROM */
#define FW_A_000DA850            0x000DA6F0  /* ROM */
#define FW_A_000DAAE8            0x000DA988  /* ROM */
#define FW_A_000DAB64            0x000DAA04  /* ROM */
#define FW_A_000DB3D4            0x000DB274  /* ROM */
#define FW_A_000DB440            0x000DB2E0  /* ROM */
#define FW_A_000DB9E4            0x000DB884  /* ROM: Window::draw_dirty_rects+4 */
#define FW_A_000DC3D8            0x000DC278  /* ROM */
#define FW_A_000DC410            0x000DC2B0  /* ROM: Event::get_keycode */
#define FW_A_000DC470            0x000DC310  /* ROM: FW_LIST_IS_VISIBLE_141 */
#define FW_A_000DC488            0x000DC328  /* ROM: VFS::find_vol */
#define FW_A_000DD88C            0x000DD72C  /* ROM: Preferences::save */
#define FW_A_000E9110            0x000E8FB0  /* ROM: FW_NODE_INIT */
#define FW_A_000E9FF4            0x000E9E94  /* ROM: FW_ACCEL_INIT_141 */
#define FW_A_000EEEF0            0x000EED90  /* ROM: Pixmap::init_from_bmap */
#define FW_A_000EEF50            0x000EEDF0  /* ROM: FW_CTX_INIT_141 */
#define FW_A_000F4ABC            0x000F495C  /* ROM: FW_STR_RELEASE */
#define FW_A_000F6F84            0x000F6E24  /* ROM: FW_ACCEL_DESTROY_141 */
#define FW_A_000F98A4            0x000F9744  /* ROM: FW_CTX_DESTROY_141 */
#define FW_A_000FB7B0            0x000FB650  /* ROM: FW_NODE_ALLOC */
#define FW_A_000FDBAC            0x000FDA4C  /* ROM: FW_FILE_APPEND_CALLEE */
#define FW_A_001054D8            0x00105378  /* ROM */
#define FW_A_001054DC            0x0010537C  /* ROM */
#define FW_A_001056F4            0x00105594  /* ROM */
#define FW_A_00105B9C            0x00105A3C  /* ROM */
#define FW_A_0010600C            0x00105EAC  /* ROM */
#define FW_A_00106860            0x00106700  /* ROM */
#define FW_A_00109F8C            0x00109E1C  /* ROM: FW_OUTPUT_MODE_INIT */
#define FW_A_0010A05C            0x00109EEC  /* ROM: FW_OUTPTR_SKIP_RET */
#define FW_A_0010CE6C            0x0010CCFC  /* ROM: FW_MIXED_CLOSE */
#define FW_A_0010CF04            0x0010CD94  /* ROM: FW_OUTPTR_CALLER */
#define FW_A_0010D308            0x0010D198  /* ROM: FW_RING_CALLER */
#define FW_A_0010D654            0x0010D4E4  /* ROM: FW_DECODER_CMD */
#define FW_A_0010D674            0x0010D504  /* ROM: FW_DECODER_CMD_READ_RET */
#define FW_A_0010DCA0            0x0010DB30  /* ROM: FW_SELECT_FILE_HOOK_CONT */
#define FW_A_0010DCE0            0x0010DB70  /* ROM: FW_IDLE_CLEANUP */
#define FW_A_0010DCE4            0x0010DB74  /* ROM: FW_IDLE_CLEANUP_CONT */
#define FW_A_0010DD90            0x0010DC20  /* ROM: FW_EOF_DRAIN */
#define FW_A_0010DD94            0x0010DC24  /* ROM: FW_EOF_DRAIN_CONT */
#define FW_A_00112544            0x001123D4  /* ROM */
#define FW_A_00114D3C            0x00114BCC  /* ROM */
#define FW_A_0011A278            0x0011A108  /* ROM: FW_TPLY_TIMER_FN */
#define FW_A_001204F8            0x00120388  /* ROM: FW_ACCOUNT_CALLEE */
#define FW_A_001207D4            0x00120664  /* ROM: FW_RESET_DEC_OUT */
#define FW_A_001207E0            0x00120670  /* ROM: FW_RESET_DEC_OUT_CONT */
#define FW_A_001238D0            0x00123760  /* ROM: FW_QUEUE_EMPTY_CHECK */
#define FW_A_00129FEC            0x00129E7C  /* ROM: FW_TXMODE_CONT */
#define FW_A_0012A4C4            0x0012A354  /* ROM: FW_SUBMIT_RESUME */
#define FW_A_0013B504            0x0013B4C0  /* ROM: FW_RESET_OUTPTRS_CALLEE */
#define FW_A_0013B508            0x0013B4C4  /* ROM */
#define FW_A_0013B5C4            0x0013B580  /* ROM: FW_ENGINE_WAKEUP */
#define FW_A_0013C65C            0x0013C618  /* ROM: FW_OUTPUT_RESUME */
#define FW_A_00141744            0x00141700  /* ROM: FW_LIMIT_SLOTS_RESUME */
#define FW_A_00143D0C            0x00143C88  /* ROM: FW_RING_OUTER_AFTER_BL */
#define FW_A_00144AEC            0x00144A68  /* ROM: FW_RING_INNER */
#define FW_A_00144B54            0x00144AD0  /* ROM: FW_RING_INNER_RET */
#define FW_A_0014575C            0x001456D8  /* ROM: FW_SET_ENGINE_STATE */
#define FW_A_00146048            0x00146318  /* ROM: FW_SELECT_FILE_HELPER */
#define FW_A_00146444            0x00146714  /* ROM */
#define FW_A_0014AC08            0x0014AED8  /* ROM */
#define FW_A_0014B47C            0x0014B74C  /* ROM */
#define FW_A_0014B69C            0x0014B96C  /* ROM */
#define FW_A_0014B75C            0x0014BA2C  /* ROM */
#define FW_A_0014B78C            0x0014BA5C  /* ROM */
#define FW_A_0014B8E8            0x0014BBB8  /* ROM */
#define FW_A_0014D07C            0x0014D34C  /* ROM: FW_OUTPUT_START */
#define FW_A_0014DDC4            0x0014E094  /* ROM: FW_STATECAST_CONT */
#define FW_A_0014E8B8            0x0014EB88  /* ROM: FW_OUTPUT_STOP */
#define FW_A_0014E8BC            0x0014EB8C  /* ROM: FW_OUTPUT_STOP_CONT */
#define FW_A_0014FDB4            0x00150084  /* ROM */
#define FW_A_00150458            0x00150728  /* ROM */
#define FW_A_001519C0            0x00151C90  /* ROM: VFS::get_root */
#define FW_A_00156E58            0x00157128  /* ROM */
#define FW_A_10390040            0x10390040  /* SDRAM_CACHED: FW_POST_SLEEP_WAKE_OK */
#define FW_A_103902A4            0x103902A4  /* SDRAM_CACHED */
#define FW_A_103902C2            0x103902C2  /* SDRAM_CACHED */
#define FW_A_1039030C            0x1039030C  /* SDRAM_CACHED */
#define FW_A_10390514            0x10390514  /* SDRAM_CACHED: ADDR_RAW_VOL */
#define FW_A_1039D9CC            0x1039D9FC  /* SDRAM_CACHED: +0 hold_wake_latch, +1 input_init_ready (READ-ONLY) */
#define FW_A_1039E3DC            0x1039E40C  /* SDRAM_CACHED: VFS::handle_table */
#define FW_A_103C9948            0x103C9978  /* SDRAM_CACHED: FW_TPLY_TIMER_BASE */
#define FW_A_103C9EB8            0x103C9EE8  /* SDRAM_CACHED */
#define FW_A_103C9EE4            0x103C9F14  /* SDRAM_CACHED: UI_LOCK */
#define FW_A_103CDC68            0x103CDC98  /* SDRAM_CACHED: SCREEN_SURFACE_PTR_141 */
#define FW_A_103CEC30            0x103CEC60  /* SDRAM_CACHED: FW_TMR_WHEEL_MUTEX, TIMER_LOCK */
#define FW_A_10412A20            0x10412A50  /* SDRAM_CACHED: ADDR_SC_TRIM */
#define FW_A_104194A8            0x104194D8  /* SDRAM_CACHED */
#define FW_A_10419544            0x10419574  /* SDRAM_CACHED: PIEZO */
#define FW_A_10419554            0x10419584  /* SDRAM_CACHED */
#define FW_A_104195E4            0x10419614  /* SDRAM_CACHED: ADDR_ACC_MGR_PTR */
#define FW_A_10419754            0x10419784  /* SDRAM_CACHED: FW_HOLD_OBJ_SLOT (READ-ONLY) */
#define FW_A_10419760            0x10419790  /* SDRAM_CACHED: FW_HP_OBJ_SLOT */
#define FW_A_10419764            0x10419794  /* SDRAM_CACHED: ADDR_HP_DETECT, FW_HP_CACHED_VAL */
#define FW_A_10419796            0x104197C6  /* SDRAM_CACHED */
#define FW_A_10419D18            0x10419D48  /* SDRAM_CACHED: APP_SINGLETON_PTR */
#define FW_A_10419D30            0x10419D60  /* SDRAM_CACHED: ADDR_APP_MGR_VT */
#define FW_A_1041AC70            0x1041ACA0  /* SDRAM_CACHED: TrackCache::mutex */
#define FW_A_1041E7B4            0x1041E7E4  /* SDRAM_CACHED: FW_MEDIA_UI_PTR */
#define FW_A_1041F134            0x1041F16C  /* SDRAM_CACHED */
#define FW_A_1041F17C            0x1041F1B4  /* SDRAM_CACHED */
#define FW_A_1041F1BC            0x1041F1F4  /* SDRAM_CACHED: FW_SENSOR_STATE */
#define FW_A_144A8858            0x144A8890  /* SDRAM_UNCACHED: FW_ENGINE_GLOBAL */
#define FW_A_144AB694            0x144AB6CC  /* SDRAM_UNCACHED: FW_ENGINE_FILE_INFO */
#define FW_A_144B1948            0x144B1980  /* SDRAM_UNCACHED: FW_WIRE_BYTES */
#define FW_A_14503D54            0x14503D8C  /* SDRAM_UNCACHED: WM8711_DRV */
#define FW_A_1452E670            0x1452E6A8  /* SDRAM_UNCACHED: FW_BSS_BASE */
#define FW_A_4000C68C            0x4000A68C  /* IRAM: FW_AAC_DECODER_OBJ */
#define FW_A_4001B4BC            0x400154BC  /* IRAM: FW_SRAM_MAILBOX */
#define FW_A_4001B4F0            0x400154F0  /* IRAM: FW_SRAM_PUBLISH */
#define FW_A_4001B914            0x40015914  /* IRAM: FW_SRAM_PUMP_START */
#define FW_A_4001BA80            0x40015A80  /* IRAM: FW_SRAM_PUBLISH_RESUME */
#define FW_A_4001DA50            0x40017A30  /* IRAM: FW_SRAM_RESERVE_SLOT */
#define FW_A_4001DEAC            0x40017E8C  /* IRAM */

#else
/* Mini 2G (PP5022, hw_ver == 7, 128 KiB IRAM) */
#define FW_TEXT_BASE               0x0033EC3C
#define FW_TEXT_LIMIT              0x00390000
#define FW_BSS_BASE                0x1452E670
#define FW_IRAM_BASE               0x40000000
#define FW_IRAM_END                0x40020000
#define FW_RESET_OUTPTRS_IRAM_ADDR 0x4001DEAC

#define FW_A_000000EC            0x000000EC  /* ROM: FW_MEMCPY */
#define FW_A_00000348            0x00000348  /* ROM: FW_SDIV_141 */
#define FW_A_00014C14            0x00014C14  /* ROM: bzero */
#define FW_A_00014DCC            0x00014DCC  /* ROM: FW_UDIV_141 */
#define FW_A_00015774            0x00015774  /* ROM: strlen */
#define FW_A_0001BACC            0x0001BACC  /* ROM */
#define FW_A_0001BBAC            0x0001BBAC  /* ROM: about_or_header_bat_helper */
#define FW_A_00020C20            0x00020C20  /* ROM: FW_REGISTRY_LOOKUP */
#define FW_A_00020C58            0x00020C58  /* ROM: FW_RING_RELEASE_FN */
#define FW_A_00020C90            0x00020C90  /* ROM */
#define FW_A_00022224            0x00022224  /* ROM: FW_VTABLE_DRV_PRI */
#define FW_A_000222AC            0x000222AC  /* ROM: FW_VTABLE_DRV_SEC */
#define FW_A_00022AD0            0x00022AD0  /* ROM: VTABLE_VIEWPORT_141 */
#define FW_A_00023334            0x00023334  /* ROM: VTABLE_MODEL_141 */
#define FW_A_0002398C            0x0002398C  /* ROM: FW_VTABLE_AAC */
#define FW_A_00023A4C            0x00023A4C  /* ROM: FW_VTABLE_I2S */
#define FW_A_00024460            0x00024460  /* ROM: FW_VTABLE_ALAC */
#define FW_A_00026318            0x00026318  /* ROM: FW_VTABLE_MEDIA_UI, VTABLE_UI_141 */
#define FW_A_00028CAC            0x00028CAC  /* ROM: FW_VTABLE_CONVERTER */
#define FW_A_00028E24            0x00028E24  /* ROM: VTABLE_LIST_141 */
#define FW_A_0002DDB8            0x0002DDB8  /* ROM */
#define FW_A_00030080            0x00030080  /* ROM */
#define FW_A_0003134C            0x0003134C  /* ROM: FW_STREAM_SKIP_141 */
#define FW_A_00033D28            0x00033D28  /* ROM */
#define FW_A_00038680            0x00038680  /* ROM: Screen::begin_batch */
#define FW_A_000397C8            0x000397C8  /* ROM */
#define FW_A_0003BEB4            0x0003BEB4  /* ROM */
#define FW_A_0003C560            0x0003C560  /* ROM */
#define FW_A_0003CC40            0x0003CC40  /* ROM */
#define FW_A_0003D0E0            0x0003D0E0  /* ROM */
#define FW_A_0003D124            0x0003D124  /* ROM */
#define FW_A_0003EAA4            0x0003EAA4  /* ROM */
#define FW_A_00040CDC            0x00040CDC  /* ROM */
#define FW_A_00043444            0x00043444  /* ROM: TrackCache::acquire */
#define FW_A_000463FC            0x000463FC  /* ROM */
#define FW_A_00046458            0x00046458  /* ROM */
#define FW_A_00046480            0x00046480  /* ROM */
#define FW_A_00046FAC            0x00046FAC  /* ROM */
#define FW_A_00047458            0x00047458  /* ROM: GrafPort::blit_bitmap */
#define FW_A_00047984            0x00047984  /* ROM */
#define FW_A_00047A58            0x00047A58  /* ROM */
#define FW_A_00047A70            0x00047A70  /* ROM */
#define FW_A_00047F0C            0x00047F0C  /* ROM */
#define FW_A_000488B0            0x000488B0  /* ROM */
#define FW_A_00048A00            0x00048A00  /* ROM */
#define FW_A_00048E3C            0x00048E3C  /* ROM */
#define FW_A_00048F3C            0x00048F3C  /* ROM */
#define FW_A_00048F44            0x00048F44  /* ROM */
#define FW_A_00048F58            0x00048F58  /* ROM */
#define FW_A_0004A7C0            0x0004A7C0  /* ROM */
#define FW_A_0004A7CC            0x0004A7CC  /* ROM */
#define FW_A_0004A7E4            0x0004A7E4  /* ROM */
#define FW_A_0004B8D8            0x0004B8D8  /* ROM: FW_READER_READ_141 */
#define FW_A_0004BB8C            0x0004BB8C  /* ROM: FW_PM_SET_TIMEOUT */
#define FW_A_0004BC5C            0x0004BC5C  /* ROM: FW_PM_HOLD_AWAKE */
#define FW_A_0004C4B8            0x0004C4B8  /* ROM */
#define FW_A_0004C4E0            0x0004C4E0  /* ROM */
#define FW_A_0004C5EC            0x0004C5EC  /* ROM */
#define FW_A_0004F610            0x0004F610  /* ROM */
#define FW_A_000514C8            0x000514C8  /* ROM */
#define FW_A_000514F8            0x000514F8  /* ROM */
#define FW_A_00051AB8            0x00051AB8  /* ROM */
#define FW_A_00055438            0x00055438  /* ROM: MFIL::open timeout exit */
#define FW_A_000576B4            0x000576B4  /* ROM: FW_LIST_DRAW_ROW_141 */
#define FW_A_000585B4            0x000585B4  /* ROM: BitmapView::paint */
#define FW_A_00058C18            0x00058C18  /* ROM: FW_CTX_DRAW_TEXT_141 */
#define FW_A_00059490            0x00059490  /* ROM */
#define FW_A_00059798            0x00059798  /* ROM */
#define FW_A_0005AB04            0x0005AB04  /* ROM: FW_LIST_DRAW_141 */
#define FW_A_0005B224            0x0005B224  /* ROM */
#define FW_A_0005D010            0x0005D010  /* ROM */
#define FW_A_0005E314            0x0005E314  /* ROM */
#define FW_A_0005E380            0x0005E380  /* ROM: Screen::end_batch */
#define FW_A_0006019C            0x0006019C  /* ROM: FW_CLICKER_CLICK_141 */
#define FW_A_000601E4            0x000601E4  /* ROM */
#define FW_A_00060514            0x00060514  /* ROM */
#define FW_A_00061848            0x00061848  /* ROM */
#define FW_A_00061E20            0x00061E20  /* ROM */
#define FW_A_000623FC            0x000623FC  /* ROM */
#define FW_A_000630AC            0x000630AC  /* ROM */
#define FW_A_00063BC8            0x00063BC8  /* ROM: TrackCache::purge_all */
#define FW_A_00064284            0x00064284  /* ROM: FW_RENDERER_FLASH_SONG_141 */
#define FW_A_00064644            0x00064644  /* ROM: View::setup_ctx */
#define FW_A_00064848            0x00064848  /* ROM: FW_LIST_SETUP_CTX_141 */
#define FW_A_00066FC4            0x00066FC4  /* ROM */
#define FW_A_00067160            0x00067160  /* ROM */
#define FW_A_000671F0            0x000671F0  /* ROM */
#define FW_A_00068830            0x00068830  /* ROM: Settings::home_mask */
#define FW_A_00068840            0x00068840  /* ROM: Settings::home_mask_default */
#define FW_A_00068954            0x00068954  /* ROM: Settings::home_mask_ret0 */
#define FW_A_00069038            0x00069038  /* ROM */
#define FW_A_000690D8            0x000690D8  /* ROM */
#define FW_A_000691CC            0x000691CC  /* ROM */
#define FW_A_00069254            0x00069254  /* ROM */
#define FW_A_00069280            0x00069280  /* ROM */
#define FW_A_000693D0            0x000693D0  /* ROM */
#define FW_A_00069604            0x00069604  /* ROM: FW_NOW_MS_141 */
#define FW_A_0006966C            0x0006966C  /* ROM */
#define FW_A_00069B2C            0x00069B2C  /* ROM */
#define FW_A_0006B470            0x0006B470  /* ROM: FW_HDD_IS_SPINNING */
#define FW_A_0006B614            0x0006B614  /* ROM: FW_ITEM_AT */
#define FW_A_0006B6C0            0x0006B6C0  /* ROM */
#define FW_A_0006B7E4            0x0006B7E4  /* ROM */
#define FW_A_0006BE34            0x0006BE34  /* ROM */
#define FW_A_0006C354            0x0006C354  /* ROM */
#define FW_A_0006C708            0x0006C708  /* ROM: FW_UI_INDEXED_PROP_141 */
#define FW_A_0006D27C            0x0006D27C  /* ROM */
#define FW_A_0006D2F0            0x0006D2F0  /* ROM: PrefsBridge::get_home_mask */
#define FW_A_0006D2FC            0x0006D2FC  /* ROM: Settings::is_home_visible */
#define FW_A_0006E3D0            0x0006E3D0  /* ROM */
#define FW_A_0006E454            0x0006E454  /* ROM */
#define FW_A_0006E558            0x0006E558  /* ROM */
#define FW_A_0006E5E4            0x0006E5E4  /* ROM */
#define FW_A_0006E674            0x0006E674  /* ROM */
#define FW_A_0006E728            0x0006E728  /* ROM */
#define FW_A_0006E7CC            0x0006E7CC  /* ROM */
#define FW_A_0006EB24            0x0006EB24  /* ROM */
#define FW_A_0006EC8C            0x0006EC8C  /* ROM: FW_ITEM_RANK */
#define FW_A_0006F044            0x0006F044  /* ROM */
#define FW_A_0006F214            0x0006F214  /* ROM */
#define FW_A_0006F26C            0x0006F26C  /* ROM */
#define FW_A_0006F6A0            0x0006F6A0  /* ROM */
#define FW_A_0006FD6C            0x0006FD6C  /* ROM: FW_MODEL_GET_PROP_141 */
#define FW_A_00070440            0x00070440  /* ROM */
#define FW_A_000705C0            0x000705C0  /* ROM */
#define FW_A_0007099C            0x0007099C  /* ROM */
#define FW_A_000709DC            0x000709DC  /* ROM */
#define FW_A_00070A00            0x00070A00  /* ROM */
#define FW_A_00070A20            0x00070A20  /* ROM */
#define FW_A_00070A28            0x00070A28  /* ROM */
#define FW_A_00070A30            0x00070A30  /* ROM */
#define FW_A_00070A34            0x00070A34  /* ROM */
#define FW_A_00070E30            0x00070E30  /* ROM */
#define FW_A_00070FAC            0x00070FAC  /* ROM */
#define FW_A_000714CC            0x000714CC  /* ROM */
#define FW_A_000714DC            0x000714DC  /* ROM */
#define FW_A_00071550            0x00071550  /* ROM */
#define FW_A_000716DC            0x000716DC  /* ROM */
#define FW_A_00071714            0x00071714  /* ROM */
#define FW_A_00072D58            0x00072D58  /* ROM: FW_UI_SONGS_COUNT_141 */
#define FW_A_00073028            0x00073028  /* ROM: StringTable::get_ptr */
#define FW_A_000731C0            0x000731C0  /* ROM */
#define FW_A_00073898            0x00073898  /* ROM */
#define FW_A_00074ADC            0x00074ADC  /* ROM */
#define FW_A_00074B28            0x00074B28  /* ROM */
#define FW_A_00074F58            0x00074F58  /* ROM: Track::get_title_ptr */
#define FW_A_0007593C            0x0007593C  /* ROM */
#define FW_A_00075DD4            0x00075DD4  /* ROM */
#define FW_A_00075EFC            0x00075EFC  /* ROM */
#define FW_A_00076278            0x00076278  /* ROM: FW_MP3_XING_PROBE */
#define FW_A_00077A78            0x00077A78  /* ROM */
#define FW_A_00078A44            0x00078A44  /* ROM */
#define FW_A_00078DA0            0x00078DA0  /* ROM: MediaUI::on_usb_connect+0x2C */
#define FW_A_0007B278            0x0007B278  /* ROM: FW_LIST_KEY_141 */
#define FW_A_0007C954            0x0007C954  /* ROM */
#define FW_A_0007C958            0x0007C958  /* ROM: renderer ui_event+4 */
#define FW_A_0007D118            0x0007D118  /* ROM: MediaUI::timer_tick_poll epilogue */
#define FW_A_0007D1A4            0x0007D1A4  /* ROM: MediaUI::timer_tick_poll stock timer */
#define FW_A_0007D4C8            0x0007D4C8  /* ROM: FW_LIST_EVENT_141 */
#define FW_A_0007EE68            0x0007EE68  /* ROM */
#define FW_A_00082498            0x00082498  /* ROM */
#define FW_A_000824F4            0x000824F4  /* ROM */
#define FW_A_0008255C            0x0008255C  /* ROM */
#define FW_A_000831D4            0x000831D4  /* ROM */
#define FW_A_000834C0            0x000834C0  /* ROM: hal_is_hold_locked */
#define FW_A_0008385C            0x0008385C  /* ROM: FW_NOW_US_141 */
#define FW_A_00083874            0x00083874  /* ROM */
#define FW_A_00085344            0x00085344  /* ROM: FW_MONITOR_PLAYING */
#define FW_A_00085498            0x00085498  /* ROM: FW_EARLY_WAKE */
#define FW_A_00087184            0x00087184  /* ROM: FW_TIMER_INIT_141 */
#define FW_A_0008A5BC            0x0008A5BC  /* ROM: WheelEvent::get_delta */
#define FW_A_0008A83C            0x0008A83C  /* ROM */
#define FW_A_0008C2DC            0x0008C2DC  /* ROM: FW_LIST_INVALIDATE_141 */
#define FW_A_0008C380            0x0008C380  /* ROM */
#define FW_A_0008C4FC            0x0008C4FC  /* ROM */
#define FW_A_0008C524            0x0008C524  /* ROM */
#define FW_A_0008C664            0x0008C664  /* ROM: Script::dispatch_command */
#define FW_A_0008CE88            0x0008CE88  /* ROM */
#define FW_A_0008CF08            0x0008CF08  /* ROM */
#define FW_A_0008D350            0x0008D350  /* ROM */
#define FW_A_0008D590            0x0008D590  /* ROM */
#define FW_A_0008DA7C            0x0008DA7C  /* ROM: TrackCache::has_busy */
#define FW_A_0008DBF8            0x0008DBF8  /* ROM: Event::get_wheel_delta */
#define FW_A_0008DC64            0x0008DC64  /* ROM */
#define FW_A_0008DC80            0x0008DC80  /* ROM */
#define FW_A_0008DDDC            0x0008DDDC  /* ROM */
#define FW_A_0008DE20            0x0008DE20  /* ROM */
#define FW_A_0008DF4C            0x0008DF4C  /* ROM: FW_TITLE_CLASSIFIER_141 */
#define FW_A_0008E9C8            0x0008E9C8  /* ROM */
#define FW_A_0008E9EC            0x0008E9EC  /* ROM */
#define FW_A_0008EA34            0x0008EA34  /* ROM: VFS::get_size_seek */
#define FW_A_0008EA68            0x0008EA68  /* ROM */
#define FW_A_0008EAD4            0x0008EAD4  /* ROM */
#define FW_A_0008EB0C            0x0008EB0C  /* ROM: VFS::seek64 (ADS 1.2: r0=fd, r1=off_lo, r2=off_hi) */
#define FW_A_0008EB4C            0x0008EB4C  /* ROM: VFS::unlink_path */
#define FW_A_0008ECDC            0x0008ECDC  /* ROM */
#define FW_A_0008FB2C            0x0008FB2C  /* ROM */
#define FW_A_0008FB80            0x0008FB80  /* ROM */
#define FW_A_0009155C            0x0009155C  /* ROM: RTOS_sleep_ms */
#define FW_A_0009158C            0x0009158C  /* ROM */
#define FW_A_0009179C            0x0009179C  /* ROM */
#define FW_A_00091A18            0x00091A18  /* ROM */
#define FW_A_00091AFC            0x00091AFC  /* ROM */
#define FW_A_00091C00            0x00091C00  /* ROM */
#define FW_A_00092018            0x00092018  /* ROM: FW_LIST_GET_SELECTED_141 */
#define FW_A_00092664            0x00092664  /* ROM */
#define FW_A_00092730            0x00092730  /* ROM */
#define FW_A_00093A78            0x00093A78  /* ROM */
#define FW_A_00094A28            0x00094A28  /* ROM */
#define FW_A_000962A0            0x000962A0  /* ROM: FW_CTX_MEASURE_TEXT_141 */
#define FW_A_0009642C            0x0009642C  /* ROM: FW_TPLY_RELEASE_FN */
#define FW_A_000964E8            0x000964E8  /* ROM */
#define FW_A_000966CC            0x000966CC  /* ROM: FW_DB_MALLOC_141 */
#define FW_A_000966D4            0x000966D4  /* ROM: FW_MALLOC */
#define FW_A_000976F8            0x000976F8  /* ROM */
#define FW_A_000978A0            0x000978A0  /* ROM: FW_CTX_MOVE_TO_141 */
#define FW_A_000979CC            0x000979CC  /* ROM: Event::classify_key */
#define FW_A_00097B98            0x00097B98  /* ROM */
#define FW_A_00097F10            0x00097F10  /* ROM: Window::next_dirty_rect */
#define FW_A_000985C0            0x000985C0  /* ROM */
#define FW_A_00098E8C            0x00098E8C  /* ROM: STOCK_NEXT */
#define FW_A_000992B0            0x000992B0  /* ROM */
#define FW_A_00099C64            0x00099C64  /* ROM */
#define FW_A_00099D4C            0x00099D4C  /* ROM */
#define FW_A_00099D50            0x00099D50  /* ROM */
#define FW_A_0009A21C            0x0009A21C  /* ROM: FW_TMR_MUTEX_LOCK */
#define FW_A_0009A26C            0x0009A26C  /* ROM */
#define FW_A_0009A85C            0x0009A85C  /* ROM: FW_TMR_MUTEX_UNLOCK */
#define FW_A_0009AB8C            0x0009AB8C  /* ROM: RTOS::sleep_10ms_wrapper */
#define FW_A_0009A908            0x0009A908  /* ROM */
#define FW_A_0009D250            0x0009D250  /* ROM */
#define FW_A_0009D37C            0x0009D37C  /* ROM */
#define FW_A_0009DA78            0x0009DA78  /* ROM */
#define FW_A_0009DE2C            0x0009DE2C  /* ROM: VFS::unmount_try */
#define FW_A_0009F054            0x0009F054  /* ROM: FW_CTX_FILL_RECT_141 */
#define FW_A_0009F39C            0x0009F39C  /* ROM: FW_LIST_VISIBILITY_141 */
#define FW_A_000A1284            0x000A1284  /* ROM */
#define FW_A_000A16F0            0x000A16F0  /* ROM: play_from_list_pick */
#define FW_A_000A16F4            0x000A16F4  /* ROM */
#define FW_A_000A1D04            0x000A1D04  /* ROM: AudioPlayer::prev */
#define FW_A_000A1D08            0x000A1D08  /* ROM: AudioPlayer::prev+4 */
#define FW_A_000A1DA4            0x000A1DA4  /* ROM */
#define FW_A_000A20FC            0x000A20FC  /* ROM: FW_STAGE_AFTER_BL */
#define FW_A_000A21C4            0x000A21C4  /* ROM: FW_REQUEST_ALLOC_ERR */
#define FW_A_000A21DC            0x000A21DC  /* ROM: AudioPlayer::dispose_req */
#define FW_A_000A2220            0x000A2220  /* ROM */
#define FW_A_000A2224            0x000A2224  /* ROM */
#define FW_A_000A22DC            0x000A22DC  /* ROM: FW_STAGE_RET_3 */
#define FW_A_000A22F0            0x000A22F0  /* ROM */
#define FW_A_000A2300            0x000A2300  /* ROM */
#define FW_A_000A235C            0x000A235C  /* ROM */
#define FW_A_000A2540            0x000A2540  /* ROM */
#define FW_A_000A2598            0x000A2598  /* ROM: FW_FIND_NEXT_ITEM */
#define FW_A_000A2BDC            0x000A2BDC  /* ROM: AudioPlayer::skip */
#define FW_A_000A2BE0            0x000A2BE0  /* ROM: AudioPlayer::skip+4 */
#define FW_A_000A2CC4            0x000A2CC4  /* ROM: FW_STAGE_RET_2 */
#define FW_A_000A2E00            0x000A2E00  /* ROM: AudioPlayer::toggle_pause */
#define FW_A_000A2E04            0x000A2E04  /* ROM */
#define FW_A_000A2EC0            0x000A2EC0  /* ROM */
#define FW_A_000A2EC4            0x000A2EC4  /* ROM */
#define FW_A_000A2FD0            0x000A2FD0  /* ROM: FW_STAGE_RET_1 */
#define FW_A_000A2FF4            0x000A2FF4  /* ROM */
#define FW_A_000A330C            0x000A330C  /* ROM: AudioPlayer::skip_prev */
#define FW_A_000A3310            0x000A3310  /* ROM: AudioPlayer::skip_prev+4 */
#define FW_A_000A35B0            0x000A35B0  /* ROM: AudioPlayer::set_item */
#define FW_A_000A385C            0x000A385C  /* ROM: AudioPlayer::set_item after trch acquire */
#define FW_A_000A3F0C            0x000A3F0C  /* ROM */
#define FW_A_000A3FCC            0x000A3FCC  /* ROM */
#define FW_A_000A4008            0x000A4008  /* ROM */
#define FW_A_000A410C            0x000A410C  /* ROM */
#define FW_A_000A4110            0x000A4110  /* ROM */
#define FW_A_000A4768            0x000A4768  /* ROM */
#define FW_A_000A4D28            0x000A4D28  /* ROM: FW_ITEM_ELIG */
#define FW_A_000A4D2C            0x000A4D2C  /* ROM */
#define FW_A_000A4E44            0x000A4E44  /* ROM */
#define FW_A_000A5804            0x000A5804  /* ROM: FW_LIST_REVEAL_TOP_141 */
#define FW_A_000A5EA4            0x000A5EA4  /* ROM */
#define FW_A_000A6D2C            0x000A6D2C  /* ROM */
#define FW_A_000A6FA0            0x000A6FA0  /* ROM: STOCK_PREV */
#define FW_A_000A965C            0x000A965C  /* ROM: BacklightFilter::on_event+4 */
#define FW_A_000A9700            0x000A9700  /* ROM */
#define FW_A_000AB500            0x000AB500  /* ROM */
#define FW_A_000AB96C            0x000AB96C  /* ROM */
#define FW_A_000ABD98            0x000ABD98  /* ROM */
#define FW_A_000AF0DC            0x000AF0DC  /* ROM */
#define FW_A_000B05EC            0x000B05EC  /* ROM */
#define FW_A_000B0A34            0x000B0A34  /* ROM */
#define FW_A_000B0A44            0x000B0A44  /* ROM: FW_MHIT_LOOP_TEST */
#define FW_A_000B5000            0x000B5000  /* ROM: VFS::unmount_data_drive_blocking epilogue */
#define FW_A_000B5294            0x000B5294  /* ROM: TrackCache::set_lookahead */
#define FW_A_000B185C            0x000B185C  /* ROM */
#define FW_A_000B6D40            0x000B6D40  /* ROM */
#define FW_A_000B92E4            0x000B92E4  /* ROM: FW_LIST_REVEAL_SELECTED_141 */
#define FW_A_000B9378            0x000B9378  /* ROM */
#define FW_A_000BD470            0x000BD470  /* ROM */
#define FW_A_000BE920            0x000BE920  /* ROM */
#define FW_A_000BEAFC            0x000BEAFC  /* ROM */
#define FW_A_000BEB34            0x000BEB34  /* ROM */
#define FW_A_000BEB6C            0x000BEB6C  /* ROM */
#define FW_A_000BFC14            0x000BFC14  /* ROM */
#define FW_A_000BFCF4            0x000BFCF4  /* ROM */
#define FW_A_000BFD90            0x000BFD90  /* ROM */
#define FW_A_000C1300            0x000C1300  /* ROM */
#define FW_A_000C1560            0x000C1560  /* ROM */
#define FW_A_000C2AA8            0x000C2AA8  /* ROM */
#define FW_A_000C3660            0x000C3660  /* ROM */
#define FW_A_000C3B40            0x000C3B40  /* ROM: FW_CTX_SET_SURFACE_CLIP_141 */
#define FW_A_000C3DA4            0x000C3DA4  /* ROM: FW_CTX_SET_COLOR_141 */
#define FW_A_000C3DAC            0x000C3DAC  /* ROM: FW_CTX_SET_STYLE_141 */
#define FW_A_000C4084            0x000C4084  /* ROM */
#define FW_A_000C40BC            0x000C40BC  /* ROM */
#define FW_A_000C4358            0x000C4358  /* ROM */
#define FW_A_000C4374            0x000C4374  /* ROM: Settings::set_home_visible */
#define FW_A_000C43E8            0x000C43E8  /* ROM */
#define FW_A_000C4574            0x000C4574  /* ROM */
#define FW_A_000C4650            0x000C4650  /* ROM */
#define FW_A_000C4AA8            0x000C4AA8  /* ROM: GrafPort::set_blit_mode */
#define FW_A_000C4BC0            0x000C4BC0  /* ROM */
#define FW_A_000C4C20            0x000C4C20  /* ROM */
#define FW_A_000C4CBC            0x000C4CBC  /* ROM */
#define FW_A_000C4E74            0x000C4E74  /* ROM */
#define FW_A_000C5E40            0x000C5E40  /* ROM: Settings::set_property_home_bool */
#define FW_A_000C5EAC            0x000C5EAC  /* ROM */
#define FW_A_000C61E8            0x000C61E8  /* ROM */
#define FW_A_000C62E8            0x000C62E8  /* ROM */
#define FW_A_000C63FC            0x000C63FC  /* ROM */
#define FW_A_000C6BCC            0x000C6BCC  /* ROM */
#define FW_A_000C6DB4            0x000C6DB4  /* ROM: FW_TIMER_SET_INTERVAL_141, FW_TMR_SET_PERIOD */
#define FW_A_000C7224            0x000C7224  /* ROM */
#define FW_A_000C83B0            0x000C83B0  /* ROM */
#define FW_A_000C94C8            0x000C94C8  /* ROM */
#define FW_A_000C996C            0x000C996C  /* ROM */
#define FW_A_000C9F98            0x000C9F98  /* ROM: FW_LIST_SELECT_141 */
#define FW_A_000C9FB0            0x000C9FB0  /* ROM: FW_LIST_SELECT_NOTIFY_141 */
#define FW_A_000CA2B8            0x000CA2B8  /* ROM */
#define FW_A_000CA448            0x000CA448  /* ROM */
#define FW_A_000CAAE0            0x000CAAE0  /* ROM */
#define FW_A_000CAAE4            0x000CAAE4  /* ROM */
#define FW_A_000CB918            0x000CB918  /* ROM */
#define FW_A_000CB96C            0x000CB96C  /* ROM */
#define FW_A_000CBA30            0x000CBA30  /* ROM: FW_TIMER_START_141, FW_TMR_START */
#define FW_A_000CC2CC            0x000CC2CC  /* ROM: MusicQuery::load_itunesdb epilogue */
#define FW_A_000CC2D0            0x000CC2D0  /* ROM */
#define FW_A_000CC7F4            0x000CC7F4  /* ROM: FW_TIMER_STOP_141 */
#define FW_A_000CC98C            0x000CC98C  /* ROM */
#define FW_A_000CFBD8            0x000CFBD8  /* ROM: on_playback_progress_tick */
#define FW_A_000CFBDC            0x000CFBDC  /* ROM */
#define FW_A_000D2060            0x000D2060  /* ROM */
#define FW_A_000D2488            0x000D2488  /* ROM */
#define FW_A_000D24F4            0x000D24F4  /* ROM */
#define FW_A_000D254C            0x000D254C  /* ROM: FW_UI_MALLOC_141 */
#define FW_A_000D3E1C            0x000D3E1C  /* ROM: FW_MP3_PROBE_RET */
#define FW_A_000D4C68            0x000D4C68  /* ROM: FW_DISPATCH_FILE_FALLBACK */
#define FW_A_000D4CB8            0x000D4CB8  /* ROM: FW_STAGE_TAIL */
#define FW_A_000D51C0            0x000D51C0  /* ROM: FW_TPLY_ELAPSED_MS */
#define FW_A_000D54BC            0x000D54BC  /* ROM: tply_stop_engine_global */
#define FW_A_000D5504            0x000D5504  /* ROM: FW_TPLY_DISPOSE */
#define FW_A_000D57E8            0x000D57E8  /* ROM */
#define FW_A_000D59B4            0x000D59B4  /* ROM */
#define FW_A_000D59E8            0x000D59E8  /* ROM */
#define FW_A_000D7E90            0x000D7E90  /* ROM */
#define FW_A_000D7F60            0x000D7F60  /* ROM */
#define FW_A_000D8170            0x000D8170  /* ROM */
#define FW_A_000D89D0            0x000D89D0  /* ROM */
#define FW_A_000D8B2C            0x000D8B2C  /* ROM */
#define FW_A_000D8B7C            0x000D8B7C  /* ROM */
#define FW_A_000D8C88            0x000D8C88  /* ROM */
#define FW_A_000D92BC            0x000D92BC  /* ROM */
#define FW_A_000D9478            0x000D9478  /* ROM */
#define FW_A_000D96D0            0x000D96D0  /* ROM */
#define FW_A_000D9AC0            0x000D9AC0  /* ROM */
#define FW_A_000D9E9C            0x000D9E9C  /* ROM */
#define FW_A_000DA658            0x000DA658  /* ROM */
#define FW_A_000DA7B4            0x000DA7B4  /* ROM */
#define FW_A_000DA850            0x000DA850  /* ROM */
#define FW_A_000DAAE8            0x000DAAE8  /* ROM */
#define FW_A_000DAB64            0x000DAB64  /* ROM */
#define FW_A_000DB3D4            0x000DB3D4  /* ROM */
#define FW_A_000DB440            0x000DB440  /* ROM */
#define FW_A_000DB9E4            0x000DB9E4  /* ROM: Window::draw_dirty_rects+4 */
#define FW_A_000DC3D8            0x000DC3D8  /* ROM */
#define FW_A_000DC410            0x000DC410  /* ROM: Event::get_keycode */
#define FW_A_000DC470            0x000DC470  /* ROM: FW_LIST_IS_VISIBLE_141 */
#define FW_A_000DC488            0x000DC488  /* ROM: VFS::find_vol */
#define FW_A_000DD88C            0x000DD88C  /* ROM: Preferences::save */
#define FW_A_000E9110            0x000E9110  /* ROM: FW_NODE_INIT */
#define FW_A_000E9FF4            0x000E9FF4  /* ROM: FW_ACCEL_INIT_141 */
#define FW_A_000EEEF0            0x000EEEF0  /* ROM: Pixmap::init_from_bmap */
#define FW_A_000EEF50            0x000EEF50  /* ROM: FW_CTX_INIT_141 */
#define FW_A_000F4ABC            0x000F4ABC  /* ROM: FW_STR_RELEASE */
#define FW_A_000F6F84            0x000F6F84  /* ROM: FW_ACCEL_DESTROY_141 */
#define FW_A_000F98A4            0x000F98A4  /* ROM: FW_CTX_DESTROY_141 */
#define FW_A_000FB7B0            0x000FB7B0  /* ROM: FW_NODE_ALLOC */
#define FW_A_000FDBAC            0x000FDBAC  /* ROM: FW_FILE_APPEND_CALLEE */
#define FW_A_001054D8            0x001054D8  /* ROM */
#define FW_A_001054DC            0x001054DC  /* ROM */
#define FW_A_001056F4            0x001056F4  /* ROM */
#define FW_A_00105B9C            0x00105B9C  /* ROM */
#define FW_A_0010600C            0x0010600C  /* ROM */
#define FW_A_00106860            0x00106860  /* ROM */
#define FW_A_00109F8C            0x00109F8C  /* ROM: FW_OUTPUT_MODE_INIT */
#define FW_A_0010A05C            0x0010A05C  /* ROM: FW_OUTPTR_SKIP_RET */
#define FW_A_0010CE6C            0x0010CE6C  /* ROM: FW_MIXED_CLOSE */
#define FW_A_0010CF04            0x0010CF04  /* ROM: FW_OUTPTR_CALLER */
#define FW_A_0010D308            0x0010D308  /* ROM: FW_RING_CALLER */
#define FW_A_0010D654            0x0010D654  /* ROM: FW_DECODER_CMD */
#define FW_A_0010D674            0x0010D674  /* ROM: FW_DECODER_CMD_READ_RET */
#define FW_A_0010DCA0            0x0010DCA0  /* ROM: FW_SELECT_FILE_HOOK_CONT */
#define FW_A_0010DCE0            0x0010DCE0  /* ROM: FW_IDLE_CLEANUP */
#define FW_A_0010DCE4            0x0010DCE4  /* ROM: FW_IDLE_CLEANUP_CONT */
#define FW_A_0010DD90            0x0010DD90  /* ROM: FW_EOF_DRAIN */
#define FW_A_0010DD94            0x0010DD94  /* ROM: FW_EOF_DRAIN_CONT */
#define FW_A_00112544            0x00112544  /* ROM */
#define FW_A_00114D3C            0x00114D3C  /* ROM */
#define FW_A_0011A278            0x0011A278  /* ROM: FW_TPLY_TIMER_FN */
#define FW_A_001204F8            0x001204F8  /* ROM: FW_ACCOUNT_CALLEE */
#define FW_A_001207D4            0x001207D4  /* ROM: FW_RESET_DEC_OUT */
#define FW_A_001207E0            0x001207E0  /* ROM: FW_RESET_DEC_OUT_CONT */
#define FW_A_001238D0            0x001238D0  /* ROM: FW_QUEUE_EMPTY_CHECK */
#define FW_A_00129FEC            0x00129FEC  /* ROM: FW_TXMODE_CONT */
#define FW_A_0012A4C4            0x0012A4C4  /* ROM: FW_SUBMIT_RESUME */
#define FW_A_0013B504            0x0013B504  /* ROM: FW_RESET_OUTPTRS_CALLEE */
#define FW_A_0013B508            0x0013B508  /* ROM */
#define FW_A_0013B5C4            0x0013B5C4  /* ROM: FW_ENGINE_WAKEUP */
#define FW_A_0013C65C            0x0013C65C  /* ROM: FW_OUTPUT_RESUME */
#define FW_A_00141744            0x00141744  /* ROM: FW_LIMIT_SLOTS_RESUME */
#define FW_A_00143D0C            0x00143D0C  /* ROM: FW_RING_OUTER_AFTER_BL */
#define FW_A_00144AEC            0x00144AEC  /* ROM: FW_RING_INNER */
#define FW_A_00144B54            0x00144B54  /* ROM: FW_RING_INNER_RET */
#define FW_A_0014575C            0x0014575C  /* ROM: FW_SET_ENGINE_STATE */
#define FW_A_00146048            0x00146048  /* ROM: FW_SELECT_FILE_HELPER */
#define FW_A_00146444            0x00146444  /* ROM */
#define FW_A_0014AC08            0x0014AC08  /* ROM */
#define FW_A_0014B47C            0x0014B47C  /* ROM */
#define FW_A_0014B69C            0x0014B69C  /* ROM */
#define FW_A_0014B75C            0x0014B75C  /* ROM */
#define FW_A_0014B78C            0x0014B78C  /* ROM */
#define FW_A_0014B8E8            0x0014B8E8  /* ROM */
#define FW_A_0014D07C            0x0014D07C  /* ROM: FW_OUTPUT_START */
#define FW_A_0014DDC4            0x0014DDC4  /* ROM: FW_STATECAST_CONT */
#define FW_A_0014E8B8            0x0014E8B8  /* ROM: FW_OUTPUT_STOP */
#define FW_A_0014E8BC            0x0014E8BC  /* ROM: FW_OUTPUT_STOP_CONT */
#define FW_A_0014FDB4            0x0014FDB4  /* ROM */
#define FW_A_00150458            0x00150458  /* ROM */
#define FW_A_001519C0            0x001519C0  /* ROM: VFS::get_root */
#define FW_A_00156E58            0x00156E58  /* ROM */
#define FW_A_10390040            0x10390040  /* SDRAM_CACHED: FW_POST_SLEEP_WAKE_OK */
#define FW_A_103902A4            0x103902A4  /* SDRAM_CACHED */
#define FW_A_103902C2            0x103902C2  /* SDRAM_CACHED */
#define FW_A_1039030C            0x1039030C  /* SDRAM_CACHED */
#define FW_A_10390514            0x10390514  /* SDRAM_CACHED: ADDR_RAW_VOL */
#define FW_A_1039D9CC            0x1039D9CC  /* SDRAM_CACHED: +0 hold_wake_latch, +1 input_init_ready (READ-ONLY) */
#define FW_A_1039E3DC            0x1039E3DC  /* SDRAM_CACHED: VFS::handle_table */
#define FW_A_103C9948            0x103C9948  /* SDRAM_CACHED: FW_TPLY_TIMER_BASE */
#define FW_A_103C9EB8            0x103C9EB8  /* SDRAM_CACHED */
#define FW_A_103C9EE4            0x103C9EE4  /* SDRAM_CACHED: UI_LOCK */
#define FW_A_103CDC68            0x103CDC68  /* SDRAM_CACHED: SCREEN_SURFACE_PTR_141 */
#define FW_A_103CEC30            0x103CEC30  /* SDRAM_CACHED: FW_TMR_WHEEL_MUTEX, TIMER_LOCK */
#define FW_A_10412A20            0x10412A20  /* SDRAM_CACHED: ADDR_SC_TRIM */
#define FW_A_104194A8            0x104194A8  /* SDRAM_CACHED */
#define FW_A_10419544            0x10419544  /* SDRAM_CACHED: PIEZO */
#define FW_A_10419554            0x10419554  /* SDRAM_CACHED */
#define FW_A_104195E4            0x104195E4  /* SDRAM_CACHED: ADDR_ACC_MGR_PTR */
#define FW_A_10419754            0x10419754  /* SDRAM_CACHED: FW_HOLD_OBJ_SLOT (READ-ONLY) */
#define FW_A_10419760            0x10419760  /* SDRAM_CACHED: FW_HP_OBJ_SLOT */
#define FW_A_10419764            0x10419764  /* SDRAM_CACHED: ADDR_HP_DETECT, FW_HP_CACHED_VAL */
#define FW_A_10419796            0x10419796  /* SDRAM_CACHED */
#define FW_A_10419D18            0x10419D18  /* SDRAM_CACHED: APP_SINGLETON_PTR */
#define FW_A_10419D30            0x10419D30  /* SDRAM_CACHED: ADDR_APP_MGR_VT */
#define FW_A_1041AC70            0x1041AC70  /* SDRAM_CACHED: TrackCache::mutex */
#define FW_A_1041E7B4            0x1041E7B4  /* SDRAM_CACHED: FW_MEDIA_UI_PTR */
#define FW_A_1041F134            0x1041F134  /* SDRAM_CACHED */
#define FW_A_1041F17C            0x1041F17C  /* SDRAM_CACHED */
#define FW_A_1041F1BC            0x1041F1BC  /* SDRAM_CACHED: FW_SENSOR_STATE */
#define FW_A_144A8858            0x144A8858  /* SDRAM_UNCACHED: FW_ENGINE_GLOBAL */
#define FW_A_144AB694            0x144AB694  /* SDRAM_UNCACHED: FW_ENGINE_FILE_INFO */
#define FW_A_144B1948            0x144B1948  /* SDRAM_UNCACHED: FW_WIRE_BYTES */
#define FW_A_14503D54            0x14503D54  /* SDRAM_UNCACHED: WM8711_DRV */
#define FW_A_1452E670            0x1452E670  /* SDRAM_UNCACHED: FW_BSS_BASE */
#define FW_A_4000C68C            0x4000C68C  /* IRAM: FW_AAC_DECODER_OBJ */
#define FW_A_4001B4BC            0x4001B4BC  /* IRAM: FW_SRAM_MAILBOX */
#define FW_A_4001B4F0            0x4001B4F0  /* IRAM: FW_SRAM_PUBLISH */
#define FW_A_4001B914            0x4001B914  /* IRAM: FW_SRAM_PUMP_START */
#define FW_A_4001BA80            0x4001BA80  /* IRAM: FW_SRAM_PUBLISH_RESUME */
#define FW_A_4001DA50            0x4001DA50  /* IRAM: FW_SRAM_RESERVE_SLOT */
#define FW_A_4001DEAC            0x4001DEAC  /* IRAM */

#endif /* TARGET_MINI1G */

/* Native Pixo UI clicker tick (0x06019C 2G / 0x05FE50 1G -> 0x0DD724): the same helper stock
 * ListView wheel scroll calls (0x082248/0x082334/0x082388/0x082454/0x082558) only after an
 * effective move. It reads the Settings -> Clicker mask (bit0 piezo/speaker, bit1 headphones),
 * so Off/Speaker/Headphones/Both is honored natively. Argument is ignored by the ROM body. */
#define FW_UI_CLICKER_TICK       FW_A_0006019C
#endif /* ENHANCED_141_COMMON_FW_ADDRS_H */
