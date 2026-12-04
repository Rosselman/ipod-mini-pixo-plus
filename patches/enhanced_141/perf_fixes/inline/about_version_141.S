.syntax unified
.arch armv4t
.arm
.text
    mov r4, r0
    adr r0, .Lversion_str
    b FW_ABOUT_CONT
.Lversion_str:
    /* Exact 20-byte NUL-padded literal: "1.4.1 Plus" (11 bytes incl. NUL, padded to 20 bytes) */
    .asciz "1.4.1 Plus"
    .zero 9
