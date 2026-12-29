// A mock of the Verific library for testing the Yosys Verific build option
// (--config=mock_verific). Written from Yosys's frontends/verific sources,
// which are ISC licensed. This is not Verific.

#ifndef MOCK_VERIFIC_VHDL_FILE_H
#define MOCK_VERIFIC_VHDL_FILE_H

#include "DataBase.h"
#include "mock_verific.h"

namespace Verific {

class VhdlLibrary;

class vhdl_file {
public:
	enum {
		VHDL_87,
		VHDL_93,
		VHDL_2K,
		VHDL_2008,
		VHDL_2019,
		UNDEFINED,
	};

	// Analyses the one design the mock reads: an entity of std_logic
	// ports and an architecture with one `<out> <= <in> xor <in>;`.
	static unsigned Analyze(const char *file_name, const char *lib_name, unsigned vhdl_mode);
	// Builds that design's netlist: its ports and one PRIM_XOR instance.
	static unsigned Elaborate(const char *unit_name, const char *lib_name, const char *architecture_name, Map *parameters);
	static unsigned ElaborateAll(const char *lib_name);
	static VhdlLibrary *GetLibrary(const char *lib_name, unsigned create);
	static void SetDefaultLibraryPath(const char *path);
	static void PrettyPrint(const char *file_name, const char *unit_name, const char *lib_name);
	static void Reset();
};

} // namespace Verific

#endif
