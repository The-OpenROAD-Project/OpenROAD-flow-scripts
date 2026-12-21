// A mock of the Verific library for testing the Yosys Verific build option
// (--config=mock_verific). Written from Yosys's frontends/verific sources,
// which are ISC licensed. This is not Verific.

#ifndef MOCK_VERIFIC_MAP_H
#define MOCK_VERIFIC_MAP_H

#include "mock_verific.h"

namespace Verific {

enum {
	POINTER_HASH = 1,
	STRING_HASH = 2,
};

typedef unsigned long MapIter;
typedef unsigned long SetIter;

// A map nothing is inserted into: the supported case only creates empty
// maps (no parameters) and asks for their size.
class Map {
public:
	explicit Map(unsigned hash_type);
	~Map();
	unsigned Size() const;
	unsigned Insert(const void *key, const void *value, unsigned force_overwrite = 0);
	void *GetValue(const void *key) const;
};

} // namespace Verific

#define FOREACH_MAP_ITEM(M, MI, K, V) MOCK_FOREACH_NOT_MOCKED("FOREACH_MAP_ITEM", MI)

#endif
