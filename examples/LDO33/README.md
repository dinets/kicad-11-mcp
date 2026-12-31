# LDO33 revision 1.1

Small demonstration circuit for exercising KiCad and MCP workflows. Open LDO33.kicad_pro. The local Bench libraries must stay next to the project and library tables.

The nominal input is 5 V, the output 3.3 V. J1 and J2 are the ports, U1 is the MCP1700-3302E/TO, C1 and C2 are 2.2 µF and D1 is the BZX55B5V6 Zener. Its cathode connects to VIN. The schematic and PCB have six components.

This example is for software testing. Its input has no dedicated current limiter. Do not rely on D1 to protect against sustained overvoltage. Check electrical ratings, polarity, footprints and fabrication rules independently before building.
