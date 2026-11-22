// Isolated singleton prototype. Encode funct7=2, funct3=0 on custom-0.
// The signed low halfwords multiply to a full 32-bit result.
module pcpi_signed_mul16_serial (
    input clk, resetn, valid,
    input [31:0] insn, rs1, rs2,
    output wr, wait_req, ready,
    output [31:0] rd
);
    wire selected = resetn && valid && ((insn & 32'hfe00707f) == 32'h0400000b);
    reg busy, done;
    reg [3:0] bit_index;
    reg [15:0] multiplicand;
    reg [31:0] product;

    // product starts with H=0 and L=multiplier. The arithmetic right
    // shift of the signed 17-bit upper sum transfers its low bit to L.
    // Bit 15 of the multiplier has negative weight.
    wire [16:0] high = {product[31], product[31:16]};
    wire [16:0] addend = product[0] ? {multiplicand[15], multiplicand} : 17'd0;
    wire subtract = (bit_index == 4'd15) && product[0];
    wire [16:0] sum = high + (addend ^ {17{subtract}}) + {16'b0, subtract};

    always @(posedge clk) begin
        if (!selected) begin
            busy <= 0;
            done <= 0;
        end else if (!busy && !done) begin
            multiplicand <= rs1[15:0];
            product <= {16'b0, rs2[15:0]};
            bit_index <= 0;
            busy <= 1;
        end else if (busy) begin
            product <= {sum, product[15:1]};
            bit_index <= bit_index + 1'b1;
            if (bit_index == 4'd15) begin
                busy <= 0;
                done <= 1;
            end
        end
    end

    assign ready = selected && done;
    assign wr = ready;
    assign wait_req = selected && !done;
    assign rd = product;
endmodule
