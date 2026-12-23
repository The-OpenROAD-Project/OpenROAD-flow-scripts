// A mock of the Verific library for testing the Yosys Verific build option
// (--config=mock_verific). Written from Yosys's frontends/verific sources,
// which are ISC licensed. This is not Verific.

#ifndef MOCK_VERIFIC_ARRAY_H
#define MOCK_VERIFIC_ARRAY_H

#include <vector>

#include "mock_verific.h"

namespace Verific {

// An ordered list of pointers.
class Array {
public:
	Array();
	explicit Array(unsigned capacity);
	~Array();
	unsigned Size() const;
	void *At(unsigned index) const;
	void *GetLast() const;
	void InsertLast(const void *item);
	void Insert(const void *item);

private:
	std::vector<void *> items_;
};

// Mock: the size of an array that may be null.
unsigned mock_array_size(const Array *array);

} // namespace Verific

#define FOREACH_ARRAY_ITEM(A, I, ITEM) \
	for ((I) = 0; (unsigned long)(I) < ::Verific::mock_array_size(A) && (((ITEM) = (decltype(ITEM))(A)->At(I)), 1); (I)++)

#endif
