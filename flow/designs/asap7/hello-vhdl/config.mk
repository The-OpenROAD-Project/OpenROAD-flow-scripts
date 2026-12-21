export PLATFORM               = asap7

export DESIGN_NICKNAME        = hello-vhdl
export DESIGN_NAME            = hello_vhdl

# VHDL needs a Yosys with the Verific frontend, see etc/yosys/README.md.
# Public CI synthesises it with a Yosys built against the mock Verific
# in etc/yosys/test/mock_verific.
export SYNTH_HDL_FRONTEND     = verific
export VERILOG_FILES          = $(DESIGN_HOME)/src/$(DESIGN_NICKNAME)/hello_vhdl.vhd
export SDC_FILE               = $(DESIGN_HOME)/$(PLATFORM)/$(DESIGN_NICKNAME)/constraint.sdc

export DIE_AREA               = 0 0 10 10
export CORE_AREA              = 1.08 1.08 8.92 8.92
