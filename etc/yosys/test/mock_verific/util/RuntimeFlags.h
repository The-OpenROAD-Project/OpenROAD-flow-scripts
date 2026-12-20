// A mock of the Verific library for testing the Yosys Verific build option
// (--config=mock_verific). Written from Yosys's frontends/verific sources,
// which are ISC licensed. This is not Verific.

#ifndef MOCK_VERIFIC_RUNTIMEFLAGS_H
#define MOCK_VERIFIC_RUNTIMEFLAGS_H

#include "mock_verific.h"

namespace Verific {

class Map;

class RuntimeFlags {
public:
	static void SetVar(const char *name, unsigned long value);
	static unsigned long GetVar(const char *name);
	static bool HasUnsignedVar(const char *name);
	static bool HasStringVar(const char *name);
	static const char *GetStringVar(const char *name);
	static void SetStringVar(const char *name, const char *value);
	static Map *GetVarMap();
	static Map *GetStringVarMap();
	static void DeleteAllFlags();
};

} // namespace Verific

#endif
