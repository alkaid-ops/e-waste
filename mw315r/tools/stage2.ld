OUTPUT_ARCH(mips)
ENTRY(stage2)
SECTIONS {
  . = 0xA04D0100;
  .text : {
    *(.text.entry)
    *(.text*)
    *(.rodata*)
    *(.data*)
    *(.lit*)
    *(.lit4*)
  }
  /DISCARD/ : {
    *(.reginfo)
    *(.MIPS.abiflags)
    *(.mdebug*)
    *(.pdr)
    *(.comment)
    *(.bss*)
    *(.sbss*)
    *(.scommon*)
  }
}
