export PLATFORM               = gf180

export DESIGN_NAME            = uart
export DESIGN_NICKNAME        = uart-blocks

export VERILOG_FILES = $(DESIGN_HOME)/src/uart-no-param/*.v
export SDC_FILE      = $(DESIGN_HOME)/$(PLATFORM)/$(DESIGN_NICKNAME)/constraint.sdc

export SYNTH_HIERARCHICAL = 1
export BLOCKS = uart_rx

export DIE_AREA = 0 0 430 430
export CORE_AREA = 10 10 420 420

export IO_CONSTRAINTS = $(DESIGN_HOME)/$(PLATFORM)/$(DESIGN_NICKNAME)/io.tcl

export RTLMP_MIN_CHANNEL_SIZE = 40 40

export PDN_TCL = $(DESIGN_HOME)/$(PLATFORM)/$(DESIGN_NICKNAME)/BLOCKS_grid_strategy.tcl
export PLACE_DENSITY          = 0.60

export TAPCELL_TCL ?= $(DESIGN_HOME)/$(PLATFORM)/$(DESIGN_NICKNAME)/tapcell.tcl
export MACRO_ROWS_HALO_X = 14
export MACRO_ROWS_HALO_Y = 14

export REBUFFER_SIZE_DRIVER = 1

