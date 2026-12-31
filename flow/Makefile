# Optional local overrides (also supported by out-of-tree flows).
-include settings.mk

# Uncomment or add the design to run

# DESIGN_CONFIG=./designs/nangate45/aes/config.mk
# DESIGN_CONFIG=./designs/nangate45/ariane133/config.mk
# DESIGN_CONFIG=./designs/nangate45/ariane136/config.mk
# DESIGN_CONFIG=./designs/nangate45/black_parrot/config.mk
# DESIGN_CONFIG=./designs/nangate45/bp_be_top/config.mk
# DESIGN_CONFIG=./designs/nangate45/bp_fe_top/config.mk
# DESIGN_CONFIG=./designs/nangate45/bp_multi_top/config.mk
# DESIGN_CONFIG=./designs/nangate45/bp_quad/config.mk
# DESIGN_CONFIG=./designs/nangate45/dynamic_node/config.mk
# DESIGN_CONFIG=./designs/nangate45/gcd/config.mk
# DESIGN_CONFIG=./designs/nangate45/ibex/config.mk
# DESIGN_CONFIG=./designs/nangate45/jpeg/config.mk
# DESIGN_CONFIG=./designs/nangate45/mempool_group/config.mk
# DESIGN_CONFIG=./designs/nangate45/picorv32/config.mk
# DESIGN_CONFIG=./designs/nangate45/swerv/config.mk
# DESIGN_CONFIG=./designs/nangate45/swerv_wrapper/config.mk
# DESIGN_CONFIG=./designs/nangate45/tinyRocket/config.mk
# DESIGN_CONFIG=./designs/nangate45/tpu/config.mk

# DESIGN_CONFIG=./designs/gf12/aes/config.mk
# DESIGN_CONFIG=./designs/gf12/ariane/config.mk
# DESIGN_CONFIG=./designs/gf12/ca53/config.mk
# DESIGN_CONFIG=./designs/gf12/coyote/config.mk
# DESIGN_CONFIG=./designs/gf12/gcd/config.mk
# DESIGN_CONFIG=./designs/gf12/ibex/config.mk
# DESIGN_CONFIG=./designs/gf12/jpeg/config.mk
# DESIGN_CONFIG=./designs/gf12/swerv_wrapper/config.mk
# DESIGN_CONFIG=./designs/gf12/tinyRocket/config.mk

# DESIGN_CONFIG=./designs/gf12/ariane133/config.mk
# DESIGN_CONFIG=./designs/gf12/bp_dual/config.mk
# DESIGN_CONFIG=./designs/gf12/bp_quad/config.mk
# DESIGN_CONFIG=./designs/gf12/bp_single/config.mk

# DESIGN_CONFIG=./designs/sky130hd/aes/config.mk
# DESIGN_CONFIG=./designs/sky130hd/chameleon/config.mk
# DESIGN_CONFIG=./designs/sky130hd/gcd/config.mk
# DESIGN_CONFIG=./designs/sky130hd/ibex/config.mk
# DESIGN_CONFIG=./designs/sky130hd/jpeg/config.mk
# DESIGN_CONFIG=./designs/sky130hd/microwatt/config.mk
# DESIGN_CONFIG=./designs/sky130hd/riscv32i/config.mk

# DESIGN_CONFIG=./designs/sky130hs/aes/config.mk
# DESIGN_CONFIG=./designs/sky130hs/gcd/config.mk
# DESIGN_CONFIG=./designs/sky130hs/ibex/config.mk
# DESIGN_CONFIG=./designs/sky130hs/jpeg/config.mk
# DESIGN_CONFIG=./designs/sky130hs/riscv32i/config.mk

# DESIGN_CONFIG=./designs/asap7/aes/config.mk
# DESIGN_CONFIG=./designs/asap7/ethmac/config.mk
# DESIGN_CONFIG=./designs/asap7/gcd/config.mk
# DESIGN_CONFIG=./designs/asap7/ibex/config.mk
# DESIGN_CONFIG=./designs/asap7/jpeg/config.mk
# DESIGN_CONFIG=./designs/asap7/megaboom/config.mk
# DESIGN_CONFIG=./designs/asap7/picorv32/config.mk
# DESIGN_CONFIG=./designs/asap7/riscv32i/config.mk
# DESIGN_CONFIG=./designs/asap7/swerv_wrapper/config.mk
# DESIGN_CONFIG=./designs/asap7/tpu/config.mk
# DESIGN_CONFIG=./designs/asap7/uart/config.mk

# DESIGN_CONFIG=./designs/intel16/aes/config.mk
# DESIGN_CONFIG=./designs/intel16/gcd/config.mk

# DESIGN_CONFIG=./designs/intel22/ibex/config.mk
# DESIGN_CONFIG=./designs/intel22/jpeg/config.mk

# DESIGN_CONFIG=./designs/gf180/aes/config.mk
# DESIGN_CONFIG=./designs/gf180/ibex/config.mk
# DESIGN_CONFIG=./designs/gf180/jpeg/config.mk
# DESIGN_CONFIG=./designs/gf180/riscv32i/config.mk
# DESIGN_CONFIG=./designs/gf180/uart-blocks/config.mk

#DESIGN_CONFIG=./designs/ihp-sg13g2/aes/config.mk
#DESIGN_CONFIG=./designs/ihp-sg13g2/ibex/config.mk
#DESIGN_CONFIG=./designs/ihp-sg13g2/gcd/config.mk
#DESIGN_CONFIG=./designs/ihp-sg13g2/spi/config.mk
#DESIGN_CONFIG=./designs/ihp-sg13g2/riscv32i/config.mk
#DESIGN_CONFIG=./designs/ihp-sg13g2/i2c-gpio-expander/config.mk

DESIGN_CONFIG ?= ./designs/nangate45/gcd/config.mk
export DESIGN_CONFIG
# Without this check, make skips the missing include and stops later
# with a misleading "PLATFORM variable not set" error.
ifeq ($(wildcard $(DESIGN_CONFIG)),)
  $(error DESIGN_CONFIG file not found: $(DESIGN_CONFIG) (relative to $(CURDIR)))
endif
include $(DESIGN_CONFIG)

export DESIGN_DIR ?= $(patsubst %/,%,$(dir $(DESIGN_CONFIG)))

# Set defaults early (before variables.mk) so BLOCKS can expand paths here.
# Keep FLOW_VARIANT in sync with variables.yaml.
export FLOW_VARIANT?=base
export WORK_HOME?=.
ifneq ($(BLOCKS),)
  $(foreach block,$(BLOCKS),$(eval BLOCK_LEFS += $(WORK_HOME)/results/$(PLATFORM)/$(DESIGN_NICKNAME)_$(block)/$(FLOW_VARIANT)/${block}.lef))
  $(foreach block,$(BLOCKS),$(eval BLOCK_TYP_LIBS += $(WORK_HOME)/results/$(PLATFORM)/$(DESIGN_NICKNAME)_$(block)/$(FLOW_VARIANT)/${block}_typ.lib))
  $(foreach block,$(BLOCKS),$(eval BLOCK_FAST_LIBS += $(WORK_HOME)/results/$(PLATFORM)/$(DESIGN_NICKNAME)_$(block)/$(FLOW_VARIANT)/${block}_fast.lib))
  $(foreach block,$(BLOCKS),$(eval BLOCK_SLOW_LIBS += $(WORK_HOME)/results/$(PLATFORM)/$(DESIGN_NICKNAME)_$(block)/$(FLOW_VARIANT)/${block}_slow.lib))
  $(foreach block,$(BLOCKS),$(eval BLOCK_GDS += $(WORK_HOME)/results/$(PLATFORM)/$(DESIGN_NICKNAME)_$(block)/$(FLOW_VARIANT)/6_final.gds))
  $(foreach block,$(BLOCKS),$(eval BLOCK_CDL += $(WORK_HOME)/results/$(PLATFORM)/$(DESIGN_NICKNAME)_$(block)/$(FLOW_VARIANT)/6_final.cdl))
  $(foreach block,$(BLOCKS),$(eval BLOCK_LOG_FOLDERS += $(WORK_HOME)/logs/$(PLATFORM)/$(DESIGN_NICKNAME)_$(block)/$(FLOW_VARIANT)/))
  export ADDITIONAL_LEFS += $(BLOCK_LEFS)
  export ADDITIONAL_LIBS += $(BLOCK_TYP_LIBS)
  export SYNTH_MACRO_LIBS += $(BLOCK_TYP_LIBS)
  export ADDITIONAL_TYP_LIBS += $(BLOCK_TYP_LIBS)
  export ADDITIONAL_FAST_LIBS += $(BLOCK_FAST_LIBS)
  export ADDITIONAL_SLOW_LIBS += $(BLOCK_SLOW_LIBS)
  export ADDITIONAL_GDS += $(BLOCK_GDS)
  export ADDITIONAL_CDLS += $(BLOCK_CDL)
endif

MAKEFLAGS += --no-builtin-rules
.SUFFIXES:

.DEFAULT_GOAL := all

SHELL          := /usr/bin/env bash
.SHELLFLAGS    := -o pipefail -c

ifeq ($(origin FLOW_HOME), undefined)
  FLOW_HOME := $(abspath $(dir $(firstword $(MAKEFILE_LIST))))
endif
export FLOW_HOME

# FLOW_TYPE=3d bypasses variables.mk (no PLATFORM) and delegates to scripts/3d.mk
# (see docs/user/ThreeDFlow.md); all other designs use the RTL-to-GDS flow below.
ifeq ($(FLOW_TYPE),3d)

include $(FLOW_HOME)/scripts/3d.mk

else

include $(FLOW_HOME)/scripts/variables.mk

define GENERATE_ABSTRACT_RULE
ifeq ($(wildcard $(3)),)
# There is no unique config.mk for this module, use the shared
# block.mk that, by convention, is in the same folder as config.mk
# of the parent macro.
#
# At an early stage, before refining each of the macros, a shared
# block.mk file can be useful to run through the flow to explore
# more global concerns instead of getting mired in the details of
# each macro.
block := $(patsubst ./designs/$(PLATFORM)/$(DESIGN_NICKNAME)/%,%,$(dir $(3)))
$(1) $(2) &:
	$$(UNSET_AND_MAKE) DESIGN_NAME=${block} DESIGN_NICKNAME=$$(DESIGN_NICKNAME)_${block} DESIGN_CONFIG=$$(shell dirname $$(DESIGN_CONFIG))/block.mk generate_abstract
else
# There is a unique config.mk for this Verilog module
$(1) $(2) &:
	$$(UNSET_AND_MAKE) DESIGN_CONFIG=$(3) generate_abstract
endif
endef

# FORCE enters the block's make (which knows its CDL inputs); depend on the
# block abstract so both sub-makes never race on the same build tree.
define BLOCK_CDL_RULE
ifeq ($(wildcard $(3)),)
block := $(patsubst ./designs/$(PLATFORM)/$(DESIGN_NICKNAME)/%,%,$(dir $(3)))
$(1): $(2) FORCE
	$$(UNSET_AND_MAKE) DESIGN_NAME=${block} DESIGN_NICKNAME=$$(DESIGN_NICKNAME)_${block} DESIGN_CONFIG=$$(shell dirname $$(DESIGN_CONFIG))/block.mk $(1)
else
$(1): $(2) FORCE
	$$(UNSET_AND_MAKE) DESIGN_CONFIG=$(3) $(1)
endif
endef

.PHONY: FORCE
FORCE:

.PHONY: build_macros
build_macros: $(BLOCK_LEFS) $(BLOCK_TYP_LIBS)

$(foreach block,$(BLOCKS),$(eval $(call GENERATE_ABSTRACT_RULE,$(WORK_HOME)/results/$(PLATFORM)/$(DESIGN_NICKNAME)_$(block)/$(FLOW_VARIANT)/${block}.lef,$(WORK_HOME)/results/$(PLATFORM)/$(DESIGN_NICKNAME)_$(block)/$(FLOW_VARIANT)/${block}_typ.lib,$(shell dirname $(DESIGN_CONFIG))/${block}/config.mk)))
$(foreach block,$(BLOCKS),$(eval $(WORK_HOME)/results/$(PLATFORM)/$(DESIGN_NICKNAME)_$(block)/$(FLOW_VARIANT)/6_final.gds: $(WORK_HOME)/results/$(PLATFORM)/$(DESIGN_NICKNAME)_$(block)/$(FLOW_VARIANT)/${block}.lef))
$(foreach block,$(BLOCKS),$(eval $(call BLOCK_CDL_RULE,$(WORK_HOME)/results/$(PLATFORM)/$(DESIGN_NICKNAME)_$(block)/$(FLOW_VARIANT)/6_final.cdl,$(WORK_HOME)/results/$(PLATFORM)/$(DESIGN_NICKNAME)_$(block)/$(FLOW_VARIANT)/${block}.lef,$(shell dirname $(DESIGN_CONFIG))/${block}/config.mk)))

$(OBJECTS_DIR)/klayout_tech.lef: $(TECH_LEF)
	$(UNSET_AND_MAKE) do-klayout_tech

.PHONY: do-klayout_tech
do-klayout_tech:
	@mkdir -p $(OBJECTS_DIR)
	cp $(TECH_LEF) $(OBJECTS_DIR)/klayout_tech.lef

$(OBJECTS_DIR)/klayout.lyt: $(KLAYOUT_TECH_FILE) $(OBJECTS_DIR)/klayout_tech.lef
	$(UNSET_AND_MAKE) do-klayout

.PHONY: do-klayout
do-klayout:
	@mkdir -p $(dir $(OBJECTS_DIR)/klayout.lyt)
	$(PYTHON_EXE) $(UTILS_DIR)/generate_klayout_tech.py \
		--template $(KLAYOUT_TECH_FILE) \
		--output $(OBJECTS_DIR)/klayout.lyt \
		--lef-files $(OBJECTS_DIR)/klayout_tech.lef $(SC_LEF) $(ADDITIONAL_LEFS) \
		--map-files $(wildcard $(FLOW_HOME)/platforms/$(PLATFORM)/*map) \
		$(if $(filter 1,$(AUTO_MEMORIES)),--blackboxes $(AUTO_MEMORIES_DIR)/blackboxes.txt)

$(OBJECTS_DIR)/klayout_wrap.lyt: $(KLAYOUT_TECH_FILE) $(OBJECTS_DIR)/klayout_tech.lef
	$(UNSET_AND_MAKE) do-klayout_wrap

.PHONY: do-klayout_wrap
do-klayout_wrap:
	@mkdir -p $(dir $(OBJECTS_DIR)/klayout_wrap.lyt)
	$(PYTHON_EXE) $(UTILS_DIR)/generate_klayout_tech.py \
		--template $(KLAYOUT_TECH_FILE) \
		--output $(OBJECTS_DIR)/klayout_wrap.lyt \
		--lef-files $(OBJECTS_DIR)/klayout_tech.lef $(WRAP_LEFS)

$(WRAPPED_LEFS):
	mkdir -p $(OBJECTS_DIR)/lef $(OBJECTS_DIR)/def
	util/cell-veneer/wrap.tcl -cfg $(WRAP_CFG) -macro $(filter %$(notdir $(@:_mod.lef=.lef)),$(WRAP_LEFS))
	mv $(notdir $@) $@
	mv $(notdir $(@:lef=def)) $(dir $@)../def/$(notdir $(@:lef=def))

$(WRAPPED_LIBS):
	mkdir -p $(OBJECTS_DIR)/lib
	sed 's/library(\(.*\))/library(\1_mod)/g' $(filter %$(notdir $(@:_mod.lib=.lib)),$(WRAP_LIBS)) | sed 's/cell(\(.*\))/cell(\1_mod)/g' > $@

.PHONY: synth
synth: $(RESULTS_DIR)/1_synth.odb

.PHONY: yosys-dependencies
yosys-dependencies: $(YOSYS_DEPENDENCIES)

# AUTO_MEMORIES: infer RTL memories pre-synthesis (see docs/user/AutoMemories.md).
ifeq ($(AUTO_MEMORIES),1)
$(RESULTS_DIR)/memories_inferred.json: $(VERILOG_FILES) $(YOSYS_INCLUDE_FILES) $(SCRIPTS_DIR)/memories/extract_memories.tcl
	mkdir -p $(RESULTS_DIR) $(LOG_DIR)
	$(SCRIPTS_DIR)/synth.sh $(SCRIPTS_DIR)/memories/extract_memories.tcl $(LOG_DIR)/memories_extract.log

.PHONY: do-auto-memories
do-auto-memories: $(RESULTS_DIR)/memories_inferred.json
	mkdir -p $(RESULTS_DIR)
	$(PYTHON_EXE) $(SCRIPTS_DIR)/memories/gen_memories.py \
	  --platform $(PLATFORM) \
	  --top $(DESIGN_NAME) \
	  --yosys-json $(RESULTS_DIR)/memories_inferred.json \
	  --out-dir $(RESULTS_DIR)/memories \
	  --json $(RESULTS_DIR)/memories.json \
	  $(foreach file,$(ADDITIONAL_MEMORIES),--memories $(file)) \
	  $(foreach file,$(AUTO_MEMORIES_REGFILES),--regfile-spec $(file)) \
	  $(foreach m,$(AUTO_MEMORIES_MACRO_PLACE),--macro-place $(m)) \
	  $(if $(AUTO_MEMORIES_REGFILES),--openroad '$(subst ','\'',$(OPENROAD_EXE))') \
	  $(foreach file,$(TECH_LEF) $(SC_LEF),--lef $(file))

$(RESULTS_DIR)/memories.json: $(RESULTS_DIR)/memories_inferred.json $(ADDITIONAL_MEMORIES) \
    $(AUTO_MEMORIES_REGFILES) $(wildcard $(SCRIPTS_DIR)/memories/*.py)
	$(UNSET_AND_MAKE) do-auto-memories

yosys-dependencies: $(RESULTS_DIR)/memories.json
$(RESULTS_DIR)/1_1_yosys_canonicalize.rtlil: $(RESULTS_DIR)/memories.json
$(RESULTS_DIR)/memories/blackboxes.txt: $(RESULTS_DIR)/memories.json ;
# klayout.lyt needs generated memory LEFs; AUTO_MEMORIES_DIR may point to another
# variant whose blackboxes.txt has no rule here.
$(OBJECTS_DIR)/klayout.lyt: $(AUTO_MEMORIES_DIR)/blackboxes.txt
endif

# Cache binary liberty (.blib) files for OpenROAD under $(WORK_HOME)/objects/binary_libs.
.PHONY: binary-libs
binary-libs:
	$(UNSET_AND_MAKE) do-binary-libs

.PHONY: do-binary-libs
do-binary-libs:
	@mkdir -p $(LOG_DIR)
	$(RUN_CMD) --log $(abspath $(LOG_DIR)/write_binary_libs.tmp.log) --tee -- $(OPENROAD_CMD) $(SCRIPTS_DIR)/write_binary_libs.tcl
	mv $(LOG_DIR)/write_binary_libs.tmp.log $(LOG_DIR)/write_binary_libs.log

# The log is renamed into place only on success, so a failed conversion reruns.
# clean_all and clean_binary_libs delete it, so the next make refills the cache.
$(LOG_DIR)/write_binary_libs.log: $(LIB_FILES) \
  $(foreach corner,$(shell echo $(CORNERS) | tr '[:lower:]' '[:upper:]'),$($(corner)_LIB_FILES))
	$(UNSET_AND_MAKE) do-binary-libs

# Order-only, so converting never reruns the flow.
$(RESULTS_DIR)/1_synth.odb: | $(LOG_DIR)/write_binary_libs.log

.PHONY: clean_binary_libs
clean_binary_libs:
	rm -rf $(WORK_HOME)/objects/binary_libs
	rm -f $(LOG_DIR)/write_binary_libs.log

.PHONY: do-yosys
do-yosys: yosys-dependencies
	$(SCRIPTS_DIR)/synth.sh $(SYNTH_SCRIPT) $(LOG_DIR)/1_2_yosys.log

$(RESULTS_DIR)/1_2_yosys.sdc: $(SDC_FILE)
	cp $(SDC_FILE) $@
	touch -r $(SDC_FILE) $@

.PHONY: do-yosys-canonicalize
do-yosys-canonicalize: yosys-dependencies
	$(SCRIPTS_DIR)/synth.sh $(SCRIPTS_DIR)/synth_canonicalize.tcl $(LOG_DIR)/1_1_yosys_canonicalize.log

$(RESULTS_DIR)/1_1_yosys_canonicalize.rtlil: $(YOSYS_DEPENDENCIES)
	$(UNSET_AND_MAKE) do-yosys-canonicalize

$(RESULTS_DIR)/1_2_yosys.v: $(RESULTS_DIR)/1_1_yosys_canonicalize.rtlil
	$(UNSET_AND_MAKE) do-yosys
.PHONY: clean_synth
clean_synth:
	rm -f $(RESULTS_DIR)/1_* $(RESULTS_DIR)/mem*.json
	rm -rf $(RESULTS_DIR)/memories
	rm -f $(REPORTS_DIR)/synth_*
	rm -f $(LOG_DIR)/1_*
	rm -f $(SYNTH_STATS)

.PHONY: floorplan
floorplan: $(RESULTS_DIR)/2_floorplan.odb

UNSET_VARS = for var in $(UNSET_VARIABLES_NAMES); do unset $$var; done

# Needed when ORFS is invoked with `make --file=` or `make --directory`.
# Omit --file when MAKEFILE_LIST is empty on some Make versions.
FILE_MAKEFILE ?= $(if $(firstword $(MAKEFILE_LIST)),--file=$(firstword $(MAKEFILE_LIST)),)

# UNSET_VARS clears MAKEFLAGS, so forward command-line vars explicitly as single
# shell-quoted words (escaping ' for bash and $ for sub-make).
SUB_MAKE_ARG = '$(subst ','\'',$1=$(subst $$,$$$$,$($1)))'
SUB_MAKE = $(MAKE) $(foreach V,$(COMMAND_LINE_ARGS),$(call SUB_MAKE_ARG,$V)) --no-print-directory $(FILE_MAKEFILE) DESIGN_CONFIG=$(DESIGN_CONFIG)
UNSET_AND_MAKE = @bash -c '$(UNSET_VARS); "$$@"' -- $(SUB_MAKE)

$(OBJECTS_DIR)/copyright.txt:
	@$(OPENROAD_CMD) $(SCRIPTS_DIR)/noop.tcl
	mkdir -p $(OBJECTS_DIR)
	@touch $(OBJECTS_DIR)/copyright.txt

define OPEN_GUI_SHORTCUT
.PHONY: gui_$(1) open_$(1) web_$(1)
gui_$(1): gui_$(2)
open_$(1): open_$(2)
web_$(1): web_$(2)
endef

define OPEN_GUI
.PHONY: open_$(1) gui_$(1) web_$(1)
open_$(1):
	$(2)=$(RESULTS_DIR)/$(1) $(OPENROAD_NO_EXIT_CMD) $(SCRIPTS_DIR)/open.tcl
gui_$(1):
	$(2)=$(RESULTS_DIR)/$(1) $(OPENROAD_GUI_CMD) $(SCRIPTS_DIR)/open.tcl
web_$(1):
	$(2)=$(RESULTS_DIR)/$(1) $(OPENROAD_WEB_CMD) $(SCRIPTS_DIR)/open.tcl
endef

# Define a target with dependency checks and an unconditional do-<stem> target
# (for external build systems and stage reruns). Public entry points:
# do-floorplan, do-place, do-cts, do-grt, do-route, do-finish.
# Substeps are subject to change; there is no do-synth because, in Bazel,
# synthesis is always built when invoked.
# Args: (1) stem, (2) deps, (3) tcl script, (4) ext [default .odb+.sdc], (5) dir [$(RESULTS_DIR)].
define do-step
$(if $(filter-out .odb,$(4)),$(if $(5),$(5),$(RESULTS_DIR))/$(1)$(4):,$(RESULTS_DIR)/$(1).odb $(RESULTS_DIR)/$(1).sdc &:) $(2)
	$$(UNSET_AND_MAKE) do-$(1)

ifeq ($(if $(4),$(4),.odb),.odb)
.PHONY: $(1)
$(1): $(RESULTS_DIR)/$(1).odb

$(eval $(call OPEN_GUI_SHORTCUT,$(1),$(1).odb))
# "make gui_<step>-failed" opens the checkpoint run_step.tcl writes when
# the step fails
$(eval $(call OPEN_GUI_SHORTCUT,$(1)-failed,$(1)-failed.odb))
endif

.PHONY: do-$(1)
do-$(1): $(DO_STEP_DEPS_$(1)) $(OBJECTS_DIR)/copyright.txt
	$(SCRIPTS_DIR)/flow.sh $(1) $(3)
endef

# Copy $(2).{odb,sdc} to $(1).{odb,sdc} in $(RESULTS_DIR), plus unconditional do-$(1).
define do-copy
$(RESULTS_DIR)/$(1).odb $(RESULTS_DIR)/$(1).sdc &: $(RESULTS_DIR)/$(2).odb
	$$(UNSET_AND_MAKE) do-$(1)

.PHONY: do-$(1)
do-$(1):
	cp $(RESULTS_DIR)/$(2).sdc $(RESULTS_DIR)/$(1).sdc
	cp $(RESULTS_DIR)/$(2).odb $(RESULTS_DIR)/$(1).odb
endef

$(eval $(call do-step,1_3_floorplan_to_place, $(INPUT_RESULTS_DIR)/1_synth.odb,floorplan_to_place))

$(eval $(call OPEN_GUI_SHORTCUT,yosys,1_2_yosys.v))

.PHONY: floorplan_to_place
floorplan_to_place: $(RESULTS_DIR)/1_synth.odb
	$(UNSET_AND_MAKE) do-1_3_floorplan_to_place

ifeq ($(SYNTH_USE_SYN),1)
$(eval $(call do-step,1_synth,$(VERILOG_FILES) $(YOSYS_INCLUDE_FILES) $(SDC_FILE) $(TECH_LEF) $(SC_LEF) $(ADDITIONAL_LEFS) $(LIB_FILES),synth_syn))
else
$(eval $(call do-step,1_synth,$(RESULTS_DIR)/1_2_yosys.v $(RESULTS_DIR)/1_2_yosys.sdc $(TECH_LEF) $(SC_LEF) $(ADDITIONAL_LEFS) $(LIB_FILES),synth_odb))
endif

FORMAL_CHECK_DEPS =
ifneq ($(filter 1,$(LEC_CHECK) $(SEC_CHECK)),)
FORMAL_CHECK_DEPS += $(RESULTS_DIR)/1_synth_lec.v
endif

.PHONY: check-kepler-formal
check-kepler-formal:
	@if [ ! -x "$(KEPLER_FORMAL_EXE)" ]; then \
		echo "Error: Kepler Formal not found. Install Kepler Formal or set KEPLER_FORMAL_EXE."; \
		echo "Hint: Kepler Formal is needed when LEC_CHECK=1 or SEC_CHECK=1."; \
		exit 1; \
	fi

$(RESULTS_DIR)/1_synth_lec.v: $(RESULTS_DIR)/1_synth.odb
	$(UNSET_AND_MAKE) do-1_synth

ifneq ($(filter 1,$(LEC_CHECK) $(SEC_CHECK)),)
$(RESULTS_DIR)/1_synth_lec.v: | check-kepler-formal
endif

$(eval $(call do-step,2_1_floorplan,$(INPUT_RESULTS_DIR)/1_synth.odb $(TECH_LEF) $(SC_LEF) $(ADDITIONAL_LEFS) $(FOOTPRINT) $(SIG_MAP_FILE) $(FOOTPRINT_TCL) $(LIB_FILES) $(IO_CONSTRAINTS),floorplan))

$(eval $(call do-step,2_2_floorplan_macro,$(RESULTS_DIR)/2_1_floorplan.odb $(MACRO_PLACEMENT) $(MACRO_PLACEMENT_TCL),macro_place))

$(eval $(call do-step,2_3_floorplan_tapcell,$(RESULTS_DIR)/2_2_floorplan_macro.odb $(TAPCELL_TCL),tapcell))

$(eval $(call do-step,2_4_floorplan_pdn,$(RESULTS_DIR)/2_3_floorplan_tapcell.odb $(PDN_TCL),pdn))

$(eval $(call do-copy,2_floorplan,2_4_floorplan_pdn))

.PHONY: do-floorplan
do-floorplan:
	$(UNSET_AND_MAKE) do-2_1_floorplan do-2_2_floorplan_macro do-2_3_floorplan_tapcell do-2_4_floorplan_pdn do-2_floorplan

.PHONY: clean_floorplan
clean_floorplan:
	rm -f $(RESULTS_DIR)/2_*floorplan*.odb $(RESULTS_DIR)/2_*floorplan*.sdc $(RESULTS_DIR)/2_*.v $(RESULTS_DIR)/2_*.def
	rm -f $(REPORTS_DIR)/2_*
	rm -f $(LOG_DIR)/2_*

.PHONY: place
place: $(RESULTS_DIR)/3_place.odb

$(eval $(call do-step,3_1_place_gp_skip_io,$(INPUT_RESULTS_DIR)/2_floorplan.odb $(LIB_FILES),global_place_skip_io))

$(eval $(call do-step,3_2_place_iop,$(RESULTS_DIR)/3_1_place_gp_skip_io.odb,io_placement))

$(eval $(call do-step,3_3_place_gp,$(RESULTS_DIR)/3_2_place_iop.odb $(LIB_FILES),global_place))

$(eval $(call do-step,3_4_place_resized,$(RESULTS_DIR)/3_3_place_gp.odb,resize))

.PHONY: clean_resize
clean_resize:
	rm -f $(RESULTS_DIR)/3_4_place_resized.odb

$(eval $(call do-step,3_5_place_dp,$(RESULTS_DIR)/3_4_place_resized.odb,detail_place))

$(eval $(call do-copy,3_place,3_5_place_dp))

.PHONY: do-place
do-place:
	$(UNSET_AND_MAKE) do-3_1_place_gp_skip_io do-3_2_place_iop do-3_3_place_gp do-3_4_place_resized do-3_5_place_dp do-3_place

.PHONY: clean_place
clean_place:
	rm -f $(RESULTS_DIR)/3_*place*.odb
	rm -f $(RESULTS_DIR)/3_*place*.sdc
	rm -f $(RESULTS_DIR)/3_*.def $(RESULTS_DIR)/3_*.v
	rm -f $(REPORTS_DIR)/3_*
	rm -f $(LOG_DIR)/3_*

.PHONY: cts
cts: $(RESULTS_DIR)/4_cts.odb

ifeq ($(LEC_CHECK),1)
DO_STEP_DEPS_4_1_cts += check-kepler-formal
endif

$(eval $(call do-step,4_1_cts,$(INPUT_RESULTS_DIR)/3_place.odb,cts))

ifeq ($(LEC_CHECK),1)
$(RESULTS_DIR)/4_1_cts.odb: | check-kepler-formal
endif

$(eval $(call do-copy,4_cts,4_1_cts))

.PHONY: do-cts
do-cts:
	$(UNSET_AND_MAKE) do-4_1_cts do-4_cts

.PHONY: clean_cts
clean_cts:
	rm -rf $(RESULTS_DIR)/4_*cts*.odb $(RESULTS_DIR)/4_*cts*.sdc $(RESULTS_DIR)/4_*.v $(RESULTS_DIR)/4_*.def
	rm -f  $(REPORTS_DIR)/4_*
	rm -rf $(LOG_DIR)/4_*

.PHONY: route
route: $(RESULTS_DIR)/5_route.odb

.PHONY: grt globalroute
globalroute: grt
grt: $(RESULTS_DIR)/5_1_grt.odb

$(eval $(call do-step,5_1_grt,$(INPUT_RESULTS_DIR)/4_cts.odb $(FASTROUTE_TCL) $(PRE_GLOBAL_ROUTE_TCL),global_route))

$(eval $(call do-step,5_2_route,$(INPUT_RESULTS_DIR)/5_1_grt.odb,detail_route))

$(eval $(call do-step,5_3_fillcell,$(RESULTS_DIR)/5_2_route.odb,fillcell))

$(eval $(call do-copy,5_route,5_3_fillcell))

.PHONY: do-route
do-route:
	$(UNSET_AND_MAKE) do-5_2_route do-5_3_fillcell do-5_route

.PHONY: do-grt
do-grt:
	$(UNSET_AND_MAKE) do-5_1_grt

.PHONY: clean_route
clean_route:
	rm -rf $(RESULTS_DIR)/route.guide $(RESULTS_DIR)/output_guide.mod $(RESULTS_DIR)/updated_clks.sdc
	rm -rf $(RESULTS_DIR)/5_*.odb $(RESULTS_DIR)/5_*.sdc $(RESULTS_DIR)/5_*.def $(RESULTS_DIR)/5_*.v
	rm -f  $(REPORTS_DIR)/5_*
	rm -f  $(LOG_DIR)/5_*

.PHONY: finish
finish: $(LOG_DIR)/6_report.log \
        $(RESULTS_DIR)/6_final.v \
        $(GDS_FINAL_FILE)
	$(UNSET_AND_MAKE) elapsed

.PHONY: elapsed
elapsed:
	-@$(PYTHON_EXE) $(UTILS_DIR)/genElapsedTime.py -d $(BLOCK_LOG_FOLDERS) $(LOG_DIR)

# Report elapsed time across all designs/variants in $(PLATFORM).
.PHONY: elapsed-all
elapsed-all:
	@$(PYTHON_EXE) $(UTILS_DIR)/genElapsedTime.py -d $(shell find $(WORK_HOME)/logs/$(PLATFORM)/*/*/ -type d)

$(eval $(call do-step,6_1_fill,$(INPUT_RESULTS_DIR)/5_route.odb $(FILL_CONFIG),density_fill))

ifneq ($(filter 1,$(LEC_CHECK) $(SEC_CHECK)),)
DO_STEP_DEPS_6_report += check-kepler-formal
endif

$(eval $(call do-step,6_report,$(RESULTS_DIR)/6_1_fill.odb $(FORMAL_CHECK_DEPS),final_report,.log,$(LOG_DIR)))

ifneq ($(filter 1,$(LEC_CHECK) $(SEC_CHECK)),)
$(LOG_DIR)/6_report.log: | check-kepler-formal
endif

$(RESULTS_DIR)/6_final.def: $(LOG_DIR)/6_report.log
$(RESULTS_DIR)/6_final.odb $(RESULTS_DIR)/6_final.sdc: $(LOG_DIR)/6_report.log

# Written only when final extracts parasitics (RCX_RULES set, detailed
# route not skipped); generate_abstract reads it in that case.
$(RESULTS_DIR)/6_final.spef: $(LOG_DIR)/6_report.log

# Alias finish/do-finish to match 6_final.* artifact names.
.PHONY: do-final
do-final: do-finish

.PHONY: final
final: finish

.PHONY: do-finish
do-finish:
	$(UNSET_AND_MAKE) do-6_1_fill do-6_report elapsed

.PHONY: generate_abstract
generate_abstract: $(RESULTS_DIR)/6_final.gds $(RESULTS_DIR)/6_final.def  $(RESULTS_DIR)/6_final.v $(RESULTS_DIR)/6_final.sdc $(RESULTS_DIR)/6_final.spef
	$(UNSET_AND_MAKE) do-generate_abstract

# Set ABSTRACT_SOURCE to build an abstract from a stage other than 6_final.
.PHONY: do-generate_abstract
do-generate_abstract:
	mkdir -p $(LOG_DIR) $(REPORTS_DIR)
	$(RUN_CMD) --log $(abspath $(LOG_DIR)/generate_abstract.log) --tee -- $(OPENROAD_CMD) $(SCRIPTS_DIR)/generate_abstract.tcl -metrics $(LOG_DIR)/generate_abstract.json

.PHONY: clean_abstract
clean_abstract:
	rm -f $(RESULTS_DIR)/$(DESIGN_NAME).lib $(RESULTS_DIR)/$(DESIGN_NAME).lef

.PHONY: check-klayout
check-klayout:
	@if [ -z "$(KLAYOUT_CMD)" ]; then \
		echo "Error: KLayout not found. Install KLayout or set KLAYOUT_CMD."; \
		echo "Hint: KLayout is needed for DRC, LVS and the viewers."; \
		exit 1; \
	fi

.PHONY: gds
gds: $(GDS_FINAL_FILE)

$(WRAPPED_GDSOAS): $(OBJECTS_DIR)/klayout_wrap.lyt $(WRAPPED_LEFS)
	$(RUN_CMD) --log $(abspath $(LOG_DIR)/6_merge_$(basename $(notdir $@)).log) --tee -- \
	        $(PYTHON_EXE) $(UTILS_DIR)/def2stream.py \
	        --design-name=$(basename $(notdir $@)) \
	        --in-def=$(OBJECTS_DIR)/def/$(notdir $(@:$(STREAM_SYSTEM_EXT)=def)) \
	        --in-files="$(ADDITIONAL_GDSOAS)" \
	        --out-file=$@ \
	        --tech-file=$(OBJECTS_DIR)/klayout_wrap.lyt \
	        --layer-map=$(GDS_LAYER_MAP)

$(GDS_MERGED_FILE): $(RESULTS_DIR)/6_final.def $(OBJECTS_DIR)/klayout.lyt $(GDSOAS_FILES) $(WRAPPED_GDSOAS) $(SEAL_GDSOAS)
	$(UNSET_AND_MAKE) do-gds-merged

.PHONY: do-gds-merged
do-gds-merged:
	$(RUN_CMD) --log $(abspath $(LOG_DIR)/6_1_merge.log) --tee -- \
	        $(PYTHON_EXE) $(UTILS_DIR)/def2stream.py \
	        --design-name=$(DESIGN_NAME) \
	        --in-def=$(RESULTS_DIR)/6_final.def \
	        --in-files="$(GDSOAS_FILES) $(WRAPPED_GDSOAS)" \
	        --seal-file="$(SEAL_GDSOAS)" \
	        --out-file=$(GDS_MERGED_FILE) \
	        --tech-file=$(OBJECTS_DIR)/klayout.lyt \
	        --layer-map=$(GDS_LAYER_MAP)

$(RESULTS_DIR)/6_final.v: $(LOG_DIR)/6_report.log

.PHONY: do-gds
do-gds:
	$(UNSET_AND_MAKE) do-klayout_tech do-klayout do-klayout_wrap do-gds-merged
	cp $(GDS_MERGED_FILE) $(GDS_FINAL_FILE)

$(GDS_FINAL_FILE): $(GDS_MERGED_FILE)
	cp $< $@

.PHONY: drc
drc: $(REPORTS_DIR)/6_drc.lyrdb

$(REPORTS_DIR)/6_drc.lyrdb: $(GDS_FINAL_FILE) $(KLAYOUT_DRC_FILE) $(if $(filter %.py,$(KLAYOUT_DRC_FILE)),$(UTILS_DIR)/klayout_drc.py) $(if $(filter-out %.py,$(KLAYOUT_DRC_FILE)),| check-klayout)
ifneq ($(KLAYOUT_DRC_FILE),)
	$(if $(filter %.py,$(KLAYOUT_DRC_FILE)),,@echo "WARNING: $(KLAYOUT_DRC_FILE) is a Ruby KLayout deck; Ruby decks are deprecated and need a KLayout application you install yourself, see docs/user/KLayoutPythonDecks.md")
	$(RUN_CMD) --log $(abspath $(LOG_DIR)/6_drc.log) --tee -- \
	        $(if $(filter %.py,$(KLAYOUT_DRC_FILE)), \
	        $(PYTHON_EXE) $(UTILS_DIR)/klayout_drc.py \
	        --deck=$(KLAYOUT_DRC_FILE) \
	        --in-gds=$< \
	        --report-file=$(abspath $@), \
	        $(or $(KLAYOUT_CMD),$(error KLayout not found. Install KLayout or set KLAYOUT_CMD)) -zz -rd in_gds="$<" \
	        -rd report_file=$(abspath $@) \
	        -r $(KLAYOUT_DRC_FILE))
	# Hacky way of getting DRV count (don't error on no matches)
	grep -c "<value>" $@ > $(REPORTS_DIR)/6_drc_count.rpt || [[ $$? == 1 ]]
else
	echo "DRC not supported on this platform" > $@
endif

$(RESULTS_DIR)/6_final.cdl: $(RESULTS_DIR)/6_final.v $(CDL_FILE) $(ADDITIONAL_CDLS)
	$(RUN_CMD) --log $(abspath $(LOG_DIR)/6_cdl.log) --tee -- $(OPENROAD_CMD) $(SCRIPTS_DIR)/cdl.tcl

$(OBJECTS_DIR)/6_final_concat.cdl: $(RESULTS_DIR)/6_final.cdl $(CDL_FILE) $(ADDITIONAL_CDLS)
	cat $^ > $@

.PHONY: lvs
lvs: $(RESULTS_DIR)/6_lvs.lvsdb

$(RESULTS_DIR)/6_lvs.lvsdb: $(GDS_FINAL_FILE) $(KLAYOUT_LVS_FILE) $(OBJECTS_DIR)/6_final_concat.cdl $(if $(filter %.py,$(KLAYOUT_LVS_FILE)),$(UTILS_DIR)/klayout_lvs.py $(UTILS_DIR)/klayout_drc.py) $(if $(filter-out %.py,$(KLAYOUT_LVS_FILE)),| check-klayout)
ifneq ($(KLAYOUT_LVS_FILE),)
	$(if $(filter %.py,$(KLAYOUT_LVS_FILE)),,@echo "WARNING: $(KLAYOUT_LVS_FILE) is a Ruby KLayout deck; Ruby decks are deprecated and need a KLayout application you install yourself, see docs/user/KLayoutPythonDecks.md")
	$(RUN_CMD) --log $(abspath $(LOG_DIR)/6_lvs.log) --tee -- \
	        $(if $(filter %.py,$(KLAYOUT_LVS_FILE)), \
	        $(PYTHON_EXE) $(UTILS_DIR)/klayout_lvs.py \
	        --deck=$(KLAYOUT_LVS_FILE) \
	        --in-gds=$< \
	        --cdl-file=$(abspath $(OBJECTS_DIR)/6_final_concat.cdl) \
	        --top-cell=$(DESIGN_NAME) \
	        --report-file=$(abspath $@), \
	        $(or $(KLAYOUT_CMD),$(error KLayout not found. Install KLayout or set KLAYOUT_CMD)) -b -rd in_gds="$<" \
	        -rd cdl_file=$(abspath $(OBJECTS_DIR)/6_final_concat.cdl) \
	        -rd top_cell="$(DESIGN_NAME)" \
	        -rd report_file=$(abspath $@) \
	        -r $(KLAYOUT_LVS_FILE))
else
	echo "LVS not supported on this platform" > $@
endif

.PHONY: clean_finish
clean_finish:
	rm -rf $(RESULTS_DIR)/6_*.gds $(RESULTS_DIR)/6_*.oas $(RESULTS_DIR)/6_*.odb $(RESULTS_DIR)/6_*.v $(RESULTS_DIR)/6_*.def $(RESULTS_DIR)/6_*.sdc $(RESULTS_DIR)/6_*.spef
	rm -rf $(REPORTS_DIR)/6_*.rpt
	rm -f  $(LOG_DIR)/6_*

.PHONY: check-openroad
check-openroad:
	@if [ "$(strip $(OPENROAD_IS_VALID))" != "true" ]; then \
		echo "OPENROAD_EXE is set to '$(OPENROAD_EXE)', but it is either not found or not executable."; \
		exit 1; \
	fi

.PHONY: check-yosys
check-yosys:
	@if [ "$(strip $(YOSYS_IS_VALID))" != "true" ]; then \
		echo "YOSYS_EXE is set to '$(YOSYS_EXE)', but it is either not found or not executable."; \
		exit 1; \
	fi

.PHONY: all
all: check-yosys check-openroad synth floorplan place cts route finish

.PHONY: clean
clean:
	@echo
	@echo "Make clean disabled."
	@echo "Use make clean_all or clean individual steps:"
	@echo "  clean_synth clean_floorplan clean_place clean_cts clean_route clean_finish"
	@echo

.PHONY: clean_all
clean_all: clean_synth clean_floorplan clean_place clean_cts clean_route clean_finish clean_metadata clean_abstract
	rm -rf $(OBJECTS_DIR)
	rm -f $(LOG_DIR)/write_binary_libs*.log

.PHONY: nuke
nuke: clean_issues
	rm -rf $(WORK_HOME)/results $(WORK_HOME)/logs $(WORK_HOME)/reports $(WORK_HOME)/objects
	rm -f $(OBJECTS_DIR)/copyright.txt

.PHONY: $(foreach file,$(RESULTS_DEF) $(RESULTS_GDS) $(RESULTS_OAS),klayout_$(file))
$(foreach file,$(RESULTS_DEF) $(RESULTS_GDS) $(RESULTS_OAS),klayout_$(file)): klayout_%: check-klayout $(OBJECTS_DIR)/klayout.lyt
	$(KLAYOUT_CMD) -nn $(OBJECTS_DIR)/klayout.lyt $(RESULTS_DIR)/$*

$(eval $(call OPEN_GUI_SHORTCUT,synth,1_synth.odb))
$(eval $(call OPEN_GUI_SHORTCUT,floorplan,2_floorplan.odb))
$(eval $(call OPEN_GUI_SHORTCUT,place,3_place.odb))
$(eval $(call OPEN_GUI_SHORTCUT,cts,4_cts.odb))
$(eval $(call OPEN_GUI_SHORTCUT,route,5_route.odb))
$(eval $(call OPEN_GUI_SHORTCUT,grt,5_1_grt.odb))
$(eval $(call OPEN_GUI_SHORTCUT,final,6_final.odb))

$(foreach file,$(RESULTS_DEF),$(eval $(call OPEN_GUI,$(file),DEF_FILE)))
$(foreach file,$(RESULTS_ODB),$(eval $(call OPEN_GUI,$(file),ODB_FILE)))
$(foreach file,$(RESULTS_V),$(eval $(call OPEN_GUI,$(file),V_FILE)))

$(foreach file,$(RESULTS_ODB),$(file).def): %.def:
	ODB_FILE=$(RESULTS_DIR)/$* DEF_FILE=$(RESULTS_DIR)/$@ $(OPENROAD_CMD) $(SCRIPTS_DIR)/write_def.tcl

$(foreach file,$(RESULTS_ODB),$(file).v): %.v:
	ODB_FILE=$(RESULTS_DIR)/$* VERILOG_FILE=$(RESULTS_DIR)/$@ $(OPENROAD_CMD) $(SCRIPTS_DIR)/write_verilog.tcl

# Interactive yosys shell with exported flow environment variables.
.PHONY: yosys
yosys:
	$(YOSYS_EXE)

.PHONY: bash
bash:
	bash --init-file <(echo "PS1='\[\e[32m\]Makefile Environment \[\e[0m\] \w $ '")

.PHONY: all_defs
all_defs : $(foreach file,$(RESULTS_ODB),$(file).def)
.PHONY: all_verilog
all_verilog : $(foreach file,$(RESULTS_ODB),$(file).v)

.PHONY: handoff
handoff : all_defs all_verilog

.PHONY: test-unset-and-make-%
test-unset-and-make-%: ; $(UNSET_AND_MAKE) $*

.PHONY: run
run:
	@mkdir -p $(RESULTS_DIR) $(LOG_DIR) $(REPORTS_DIR) $(OBJECTS_DIR)
	$(RUN_CMD) --log $(abspath $(LOG_DIR)/$(RUN_LOG_NAME_STEM).log) --tee -- $(OPENROAD_CMD) -no_splash $(if $(filter %.py,$(RUN_SCRIPT)),-python) $(RUN_SCRIPT)

include $(UTILS_DIR)/utils.mk
export PRIVATE_DIR ?= ../../private_tool_scripts
-include $(PRIVATE_DIR)/private.mk

endif # FLOW_TYPE != 3d
