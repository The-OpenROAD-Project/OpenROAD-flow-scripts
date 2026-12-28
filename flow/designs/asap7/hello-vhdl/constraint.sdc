current_design hello_vhdl

# Combinational: a virtual clock times the path from the inputs to y.
create_clock -name clk -period 100
set_input_delay 0 -clock clk [all_inputs]
set_output_delay 0 -clock clk [all_outputs]
