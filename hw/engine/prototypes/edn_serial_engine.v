// Adapter for an explicitly prepared EDN serial singleton with FUSED=2.
// Include this in place of the usual generated pcpi_engine module.
module pcpi_engine (
    input clk, resetn, valid,
    input [31:0] insn, rs1, rs2,
    output wr, wait_req, ready,
    output [31:0] rd
);
    pcpi_signed_mul16_serial unit (
        .clk(clk), .resetn(resetn), .valid(valid),
        .insn(insn), .rs1(rs1), .rs2(rs2),
        .wr(wr), .wait_req(wait_req), .ready(ready), .rd(rd)
    );
endmodule
