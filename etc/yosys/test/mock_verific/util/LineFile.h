// A mock of the Verific library for testing the Yosys Verific build option
// (--config=mock_verific). Written from Yosys's frontends/verific sources,
// which are ISC licensed. This is not Verific.

#ifndef MOCK_VERIFIC_LINEFILE_H
#define MOCK_VERIFIC_LINEFILE_H

#include <string>

#include "mock_verific.h"

namespace Verific {

class LineFile;
typedef LineFile *linefile_type;

// A source location: a file name and a line number.
class LineFile {
public:
	static const char *GetFileName(linefile_type linefile);
	static unsigned GetLineNo(linefile_type linefile);
	static void DeleteAllLineFiles();

	// Mock: a location, owned by the table DeleteAllLineFiles() empties.
	static linefile_type mock_make(const char *file_name, unsigned line_no);

private:
	LineFile(const char *file_name, unsigned line_no);
	std::string file_name_;
	unsigned line_no_;
};

} // namespace Verific

#endif
