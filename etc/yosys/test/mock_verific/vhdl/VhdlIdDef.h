// A mock of the Verific library for testing the Yosys Verific build option
// (--config=mock_verific). Written from Yosys's frontends/verific sources,
// which are ISC licensed. This is not Verific.

#ifndef MOCK_VERIFIC_VHDLIDDEF_H
#define MOCK_VERIFIC_VHDLIDDEF_H

#include <string>

#include "mock_verific.h"

namespace Verific {

// The identifier of a design unit.
class VhdlIdDef {
public:
	// The name as written in the source.
	const char *OrigName() const;

	// Mock
	explicit VhdlIdDef(const std::string &orig_name) : mock_orig_name(orig_name) {}
	std::string mock_orig_name;
};

} // namespace Verific

#endif
