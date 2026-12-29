// A mock of the Verific library for testing the Yosys Verific build option
// (--config=mock_verific). Written from Yosys's frontends/verific sources,
// which are ISC licensed. This is not Verific.

#ifndef MOCK_VERIFIC_VHDLUNITS_H
#define MOCK_VERIFIC_VHDLUNITS_H

#include <string>
#include <vector>

#include "VhdlIdDef.h"
#include "mock_verific.h"

namespace Verific {

class VhdlDesignUnit {
public:
	virtual ~VhdlDesignUnit() {}
	VhdlIdDef *Id() const;

	// Mock
	explicit VhdlDesignUnit(const std::string &orig_name) : mock_id(orig_name) {}
	VhdlIdDef mock_id;
};

// An analysed entity with its one architecture: what vhdl_file::Analyze
// read, for vhdl_file::Elaborate to build a netlist from.
class VhdlPrimaryUnit : public VhdlDesignUnit {
public:
	void SetCompileAsBlackbox();

	// Mock
	struct MockPort {
		std::string name;
		unsigned dir;
		unsigned line;
	};
	explicit VhdlPrimaryUnit(const std::string &orig_name) : VhdlDesignUnit(orig_name) {}
	std::string mock_file_name;
	std::vector<MockPort> mock_ports;
	std::string mock_architecture;
	unsigned mock_architecture_line = 0;
	// <target> <= <operand1> xor <operand2>;
	std::string mock_target, mock_operand1, mock_operand2;
	unsigned mock_statement_line = 0;
};

class VhdlLibrary {
public:
	// The unit of that name, any case, or null.
	VhdlPrimaryUnit *GetPrimUnit(const char *name) const;

	// Mock
	explicit VhdlLibrary(const char *name) : mock_name(name) {}
	~VhdlLibrary();
	std::string mock_name;
	std::vector<VhdlPrimaryUnit *> mock_units;
};

} // namespace Verific

#define FOREACH_VHDL_PRIMARY_UNIT(LIB, MI, UNIT) MOCK_FOREACH_NOT_MOCKED("FOREACH_VHDL_PRIMARY_UNIT", MI)

#endif
