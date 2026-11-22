module tb_pcpi_signed_mul16_serial;
    reg clk = 0;
    always #5 clk = !clk;
    reg resetn = 0, valid = 0;
    reg [31:0] insn = 0, rs1 = 0, rs2 = 0;
    wire [31:0] rd;
    wire wr, wait_req, ready;
    pcpi_signed_mul16_serial dut(.*);

    integer cases = 0;
    reg [31:0] rng = 32'h789abcde;
    function automatic [31:0] advance(input [31:0] v);
        reg [31:0] w;
        begin
            w = v ^ (v << 13);
            w = w ^ (w >> 17);
            advance = w ^ (w << 5);
        end
    endfunction

    task automatic run_case(input [31:0] x, input [31:0] y);
        reg signed [15:0] sx, sy;
        reg signed [31:0] expected;
        integer i;
        begin
            sx = x[15:0];
            sy = y[15:0];
            expected = sx * sy;
            @(negedge clk);
            insn = 32'h0400000b | (rng & 32'h01ff8f80);
            rs1 = x;
            rs2 = y;
            valid = 1;
            #1;
            if ({wr, wait_req, ready} !== 3'b010) $fatal(1, "missing initial wait");
            @(posedge clk); #1; // acceptance
            for (i = 0; i < 16; i = i + 1) begin
                if ({wr, wait_req, ready} !== 3'b010) $fatal(1, "incorrect wait at %d", i);
                rs1 = ~x;
                rs2 = ~y;  // captured operands must remain stable internally
                @(posedge clk); #1;
            end
            repeat (2) begin
                if ({wr, wait_req, ready} !== 3'b101 || rd !== expected)
                    $fatal(1, "bad ack/product: %h x %h expected %h got %h", x, y, expected, rd);
                @(posedge clk); #1;
            end
            @(negedge clk); valid = 0; #1;
            if ({wr, wait_req, ready} !== 0) $fatal(1, "did not release bus");
            @(posedge clk); #1;
            cases = cases + 1;
        end
    endtask

    reg [15:0] edge_values [0:6];
    integer i, j;
    reg [31:0] x, y;
    initial begin
        edge_values[0]=0; edge_values[1]=1; edge_values[2]=16'hffff;
        edge_values[3]=16'h7fff; edge_values[4]=16'h8000;
        edge_values[5]=16'h8001; edge_values[6]=16'h7ffe;
        repeat (2) @(posedge clk);
        @(negedge clk); resetn = 1; valid = 1;
        for (i = 0; i < 3; i = i + 1) begin
            case (i)
                0: insn = 32'h0400100b; // different slot
                1: insn = 32'h0200000b; // different funct7
                2: insn = 32'h04000033; // stock opcode
            endcase
            @(posedge clk); #1;
            if ({wr, wait_req, ready} !== 0) $fatal(1, "claimed unsupported instruction");
        end
        for (i = 0; i < 2; i = i + 1) begin
            @(negedge clk); valid = 1; insn = 32'h0400000b;
            repeat (6) @(posedge clk);
            @(negedge clk);
            if (i == 0) resetn = 0;
            else valid = 0;
            @(posedge clk); #1;
            if ({wr, wait_req, ready} !== 0) $fatal(1, "failed cancellation");
            @(negedge clk); resetn = 1; valid = 0;
        end
        for (i = 0; i < 7; i = i + 1)
            for (j = 0; j < 7; j = j + 1)
                run_case({16'h3117,edge_values[i]}, {16'h9441,edge_values[j]});
        for (i = 0; i < 4096; i = i + 1) begin
            rng = advance(rng); x = rng;
            rng = advance(rng); y = rng;
            run_case(x, y);
        end
        $display("PASS cases=%0d iterations=16", cases);
        $finish;
    end
endmodule
