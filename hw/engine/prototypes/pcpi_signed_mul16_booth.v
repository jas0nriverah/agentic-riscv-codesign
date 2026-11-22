// Radix-4 Booth recoding of two signed low halfwords on the iCE40.
module pcpi_signed_mul16_booth (
    input clk, resetn, valid,
    input [31:0] insn, rs1, rs2,
    output wr, wait_req, ready,
    output [31:0] rd
);
    wire selected = resetn && valid && ((insn & 32'hfe00707f) == 32'h0400000b);
    reg busy, done, previous_bit;
    reg [2:0] iteration;
    reg [15:0] multiplicand;
    reg [31:0] product;

    // The three-bit Booth digit selects 0, +M, +2M, -M or -2M.
    // {product[31:16], product[15:0]} holds the accumulator and multiplier.
    wire one = product[0] ^ previous_bit;
    wire two = !one && (product[1] ^ product[0]);
    wire negative = product[1];
    wire [17:0] times_one = {{2{multiplicand[15]}}, multiplicand};
    wire [17:0] times_two = {multiplicand[15], multiplicand, 1'b0};
    wire [17:0] magnitude = (times_one & {18{one}}) | (times_two & {18{two}});
    wire [17:0] term = magnitude ^ {18{negative}};
    wire [17:0] high = {{2{product[31]}}, product[31:16]};
    wire [18:0] carry;
    wire [17:0] sum;
    assign carry[0] = negative;
    genvar bit_index;
    generate for (bit_index = 0; bit_index < 18; bit_index = bit_index + 1) begin : adder
        SB_CARRY carry_bit(.I0(high[bit_index]), .I1(term[bit_index]),
                           .CI(carry[bit_index]), .CO(carry[bit_index + 1]));
        assign sum[bit_index] = high[bit_index] ^ term[bit_index] ^ carry[bit_index];
    end endgenerate

    always @(posedge clk) begin
        if (!selected) begin
            busy <= 0;
            done <= 0;
        end else if (!busy && !done) begin
            multiplicand <= rs1[15:0];
            product <= {16'b0, rs2[15:0]};
            previous_bit <= 0;
            iteration <= 0;
            busy <= 1;
        end else if (busy) begin
            // Take the low 32 bits after shifting the signed 34-bit sum:Q by two.
            product <= {sum, product[15:2]};
            previous_bit <= product[1];
            iteration <= iteration + 1'b1;
            if (iteration == 7) begin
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
