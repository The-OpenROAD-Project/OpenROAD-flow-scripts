// A mock of the Verific library for testing the Yosys Verific build option
// (--config=mock_verific). Written from Yosys's frontends/verific sources,
// which are ISC licensed. This is not Verific.

#ifndef MOCK_VERIFIC_STRINGS_H
#define MOCK_VERIFIC_STRINGS_H

#include "mock_verific.h"

namespace Verific {

class Strings {
public:
	static unsigned compare(const char *a, const char *b);
};

} // namespace Verific

#endif
