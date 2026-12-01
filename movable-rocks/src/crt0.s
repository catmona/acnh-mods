// Module header for a Horizon module (subsdk8). Word 0 is never run (rtld and Peanuts call DT_INIT only),
// word 1 is the MOD0 offset, which rtld and the Peanuts loader read at base+4.
    .section .text.crt0, "ax"
    .global __module_start
    .hidden __module_start
__module_start:
    b       1f
    .word   __nx_mod0 - __module_start
1:  ret

    .section .rodata.mod0, "a"
    .balign 4
    .hidden __nx_mod0
__nx_mod0:
    .ascii  "MOD0"
    .word   _DYNAMIC - __nx_mod0
    .word   __bss_start - __nx_mod0
    .word   __bss_end - __nx_mod0
    .word   __eh_frame_hdr_start - __nx_mod0
    .word   __eh_frame_hdr_end - __nx_mod0
    .word   __module_object - __nx_mod0

    .hidden _DYNAMIC
    .hidden __bss_start
    .hidden __bss_end
    .hidden __eh_frame_hdr_start
    .hidden __eh_frame_hdr_end
    .hidden __module_object
