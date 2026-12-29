-- The smallest VHDL design: y is a xor b. It tests that a Yosys built
-- with the Verific frontend reads VHDL in the flow, see
-- etc/yosys/README.md.
library ieee;
use ieee.std_logic_1164.all;

entity hello_vhdl is
  port (
    a : in  std_logic;
    b : in  std_logic;
    y : out std_logic
  );
end entity hello_vhdl;

architecture rtl of hello_vhdl is
begin
  y <= a xor b;
end architecture rtl;
