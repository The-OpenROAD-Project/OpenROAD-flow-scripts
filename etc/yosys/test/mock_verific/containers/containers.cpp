// A mock of the Verific library for testing the Yosys Verific build option
// (--config=mock_verific). Written from Yosys's frontends/verific sources,
// which are ISC licensed. This is not Verific.

#include "Array.h"
#include "Map.h"
#include "mock_verific.h"

namespace Verific {

// Array

Array::Array() {}

Array::Array(unsigned capacity) { items_.reserve(capacity); }

Array::~Array() {}

unsigned Array::Size() const { return items_.size(); }

void *Array::At(unsigned index) const
{
	if (index >= items_.size())
		mock_not_mocked("Array::At past the end");
	return items_[index];
}

void *Array::GetLast() const { mock_not_mocked("Array::GetLast"); }

void Array::InsertLast(const void *item) { items_.push_back(const_cast<void *>(item)); }

void Array::Insert(const void *) { mock_not_mocked("Array::Insert"); }

unsigned mock_array_size(const Array *array) { return array ? array->Size() : 0; }

// Map

Map::Map(unsigned hash_type)
{
	if (hash_type != POINTER_HASH && hash_type != STRING_HASH)
		mock_not_mocked("Map with this hash type");
}

Map::~Map() {}

unsigned Map::Size() const { return 0; }

unsigned Map::Insert(const void *, const void *, unsigned) { mock_not_mocked("Map::Insert"); }

void *Map::GetValue(const void *) const { mock_not_mocked("Map::GetValue"); }

} // namespace Verific
