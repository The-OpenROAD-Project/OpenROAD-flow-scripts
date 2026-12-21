export PLATFORM               = asap7
export CORNER                 = TC

export DESIGN_NAME            = uart

export VERILOG_FILES          = $(sort $(wildcard $(DESIGN_HOME)/src/$(DESIGN_NICKNAME)/*.v))
export SDC_FILE               = $(DESIGN_HOME)/$(PLATFORM)/$(DESIGN_NICKNAME)/constraint.sdc
# Smoke test for the option; doesn't do anything as the named
# module does not exist
export SYNTH_BLACKBOXES = dummy

export PLACE_DENSITY          = 0.70
export GPL_PLACE_IOS          = 1
export DIE_AREA               = 0 0 17 17
export CORE_AREA              = 1.08 1.08 16 16
export TNS_END_PERCENT        = 100
export SETUP_REPAIR_PHASES = PARALLEL_EVAL
export REBUFFER_SIZE_DRIVER = 1
export SKIP_GATE_CLONING      = 1
export VERILOG_TOP_PARAMS     = DATA_WIDTH 8
export SYNTH_HDL_FRONTEND     = slang
