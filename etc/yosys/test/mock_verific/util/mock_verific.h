// A mock of the Verific library for testing the Yosys Verific build option
// (--config=mock_verific). Written from Yosys's frontends/verific sources,
// which are ISC licensed. This is not Verific.
//
// The mock supports one case: flow/designs/src/hello-vhdl/hello_vhdl.vhd
// read with `verific -vhdl` and `verific -import`. Everything else Yosys
// calls exists so that Yosys compiles and links, and stops the program in
// mock_not_mocked().

#ifndef MOCK_VERIFIC_H
#define MOCK_VERIFIC_H

// Yosys reads `using namespace Verific;` when this is defined.
#define VERIFIC_NAMESPACE Verific

namespace Verific {

// Prints "mock Verific: <what> is not mocked" to stderr and aborts.
[[noreturn]] void mock_not_mocked(const char *what);

} // namespace Verific

// A FOREACH_* loop over a std::vector member of the mock.
#define MOCK_FOREACH(VEC, MI, ITEM) \
	for ((MI) = 0; (MI) < (VEC).size() && (((ITEM) = (VEC)[(MI)]), 1); (MI)++)

// A FOREACH_* loop the supported case never runs.
#define MOCK_FOREACH_NOT_MOCKED(NAME, MI) \
	for ((MI) = 0, ::Verific::mock_not_mocked(NAME);;)

#endif
