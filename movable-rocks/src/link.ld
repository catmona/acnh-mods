/* Horizon module layout: text, then read-only data, then data and bss. Each segment starts on a 16 KB boundary: Peanuts
   maps modules in 16 KB pages and seals [0, round16K(text end)) read+execute, so ro and data must start past it
   (the Switch needs only 4 KB). tools/build.py turns the ELF into an NSO from these three ranges. */
PHDRS {
    text PT_LOAD FLAGS(5);
    ro   PT_LOAD FLAGS(4);
    data PT_LOAD FLAGS(6);
    dyn  PT_DYNAMIC;
}
SECTIONS {
    . = 0;
    .text : { KEEP(*(.text.crt0)) *(.text .text.*) *(.plt) *(.iplt) } :text
    . = ALIGN(0x4000);
    HIDDEN(__ro_start = .);
    .rodata : { KEEP(*(.rodata.mod0)) *(.rodata .rodata.*) } :ro
    .dynsym : { *(.dynsym) } :ro
    .dynstr : { *(.dynstr) } :ro
    .hash : { *(.hash) } :ro
    .gnu.hash : { *(.gnu.hash) } :ro
    .rela.dyn : { *(.rela.dyn) } :ro
    .rela.plt : { *(.rela.plt) } :ro
    .eh_frame_hdr : { __eh_frame_hdr_start = .; *(.eh_frame_hdr) __eh_frame_hdr_end = .; } :ro
    .eh_frame : { KEEP(*(.eh_frame)) } :ro
    . = ALIGN(0x4000);
    HIDDEN(__data_start = .);
    .dynamic : { *(.dynamic) } :data :dyn
    .got : { *(.got) } :data
    .got.plt : { *(.got.plt) } :data
    .data : { *(.data .data.*) } :data
    . = ALIGN(8);
    __bss_start = .;
    .bss (NOLOAD) : { *(.bss .bss.*) *(COMMON) . = ALIGN(8); __module_object = .; . += 0x100; } :data
    __bss_end = .;
    /DISCARD/ : { *(.interp) *(.note .note.*) *(.comment) }
}
