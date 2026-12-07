/* Mini 2G 1.4.1 resolver 0x08fb28: r0 is the signed-decoded atom,
 * ip points to the implicit-function endpoint, r4/r5 are output pointers.
 * 1.4.1 TCmd 0x2380 reserves 2217..2286 (70 atoms) for implicit globals.
 */
#include "../common/fw_addrs.h"
.syntax unified
.arch armv4t
.arm
.text
.balign 4
.global ipod141_script_globals
.type ipod141_script_globals, %function
ipod141_script_globals:
    ldr r1, 1f
    sub r1, r0, r1
    cmp r1, #70
    ldrlo pc, 2f
    ldr r2, 3f
    ldr pc, 4f
1:  .word 2217
2:  .word FW_A_0008FB80
3:  .word FW_A_1041F17C
4:  .word FW_A_0008FB2C
.size ipod141_script_globals, .-ipod141_script_globals
