// A mock of the Verific library for testing the Yosys Verific build option
// (--config=mock_verific). Written from Yosys's frontends/verific sources,
// which are ISC licensed. This is not Verific.

#ifndef MOCK_VERIFIC_NAMESPACE_H
#define MOCK_VERIFIC_NAMESPACE_H

#include "mock_verific.h"

namespace Verific {

class NameSpace {
public:
	explicit NameSpace(unsigned hash_type);
	// The name an architecture is known by: a copy the caller keeps.
	char *ReName(const char *name);
};

} // namespace Verific

#endif
