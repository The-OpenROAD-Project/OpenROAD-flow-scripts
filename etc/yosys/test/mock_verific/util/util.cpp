// A mock of the Verific library for testing the Yosys Verific build option
// (--config=mock_verific). Written from Yosys's frontends/verific sources,
// which are ISC licensed. This is not Verific.

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <string>
#include <vector>

#include "LineFile.h"
#include "Message.h"
#include "NameSpace.h"
#include "RuntimeFlags.h"
#include "Strings.h"
#include "mock_verific.h"
#include "../edif/MockEdifHeader.h"
#include "../verilog_nl/MockNlHeader.h"

static_assert(MOCK_VERIFIC_EDIF_HEADER_PRESENT == 1, "missing header-only component header");
static_assert(MOCK_VERIFIC_VERILOG_NL_HEADER_PRESENT == 1, "missing sibling non-component header");

namespace Verific {

void mock_not_mocked(const char *what)
{
	fprintf(stderr, "mock Verific: %s is not mocked\n", what);
	fflush(stderr);
	abort();
}

// LineFile

static std::vector<LineFile *> &line_files()
{
	static std::vector<LineFile *> table;
	return table;
}

LineFile::LineFile(const char *file_name, unsigned line_no) : file_name_(file_name), line_no_(line_no) {}

linefile_type LineFile::mock_make(const char *file_name, unsigned line_no)
{
	LineFile *linefile = new LineFile(file_name, line_no);
	line_files().push_back(linefile);
	return linefile;
}

const char *LineFile::GetFileName(linefile_type linefile)
{
	if (!linefile)
		mock_not_mocked("LineFile::GetFileName of no location");
	return linefile->file_name_.c_str();
}

unsigned LineFile::GetLineNo(linefile_type linefile)
{
	if (!linefile)
		mock_not_mocked("LineFile::GetLineNo of no location");
	return linefile->line_no_;
}

void LineFile::DeleteAllLineFiles()
{
	for (LineFile *linefile : line_files())
		delete linefile;
	line_files().clear();
}

// Message: the mock writes no messages, so it keeps no callback.

void Message::SetConsoleOutput(unsigned) {}

void Message::RegisterCallBackMsg(mock_msg_callback) {}

const char *Message::ReleaseString() { return "mock Verific for testing Yosys's Verific build option, not Verific"; }

time_t Message::ReleaseDate() { return 0; }

msg_type_t Message::GetMessageType(const char *) { mock_not_mocked("Message::GetMessageType"); }

void Message::SetMessageType(const char *, msg_type_t) { mock_not_mocked("Message::SetMessageType"); }

void Message::ClearMessageType(const char *) { mock_not_mocked("Message::ClearMessageType"); }

void Message::SetAllMessageType(msg_type_t, msg_type_t) { mock_not_mocked("Message::SetAllMessageType"); }

void Message::Reset() {}

// RuntimeFlags: Yosys sets them; the mock keeps them and reads none.

static std::map<std::string, unsigned long> &runtime_flags()
{
	static std::map<std::string, unsigned long> flags;
	return flags;
}

void RuntimeFlags::SetVar(const char *name, unsigned long value) { runtime_flags()[name] = value; }

unsigned long RuntimeFlags::GetVar(const char *) { mock_not_mocked("RuntimeFlags::GetVar"); }

bool RuntimeFlags::HasUnsignedVar(const char *) { mock_not_mocked("RuntimeFlags::HasUnsignedVar"); }

bool RuntimeFlags::HasStringVar(const char *) { mock_not_mocked("RuntimeFlags::HasStringVar"); }

const char *RuntimeFlags::GetStringVar(const char *) { mock_not_mocked("RuntimeFlags::GetStringVar"); }

void RuntimeFlags::SetStringVar(const char *, const char *) { mock_not_mocked("RuntimeFlags::SetStringVar"); }

Map *RuntimeFlags::GetVarMap() { mock_not_mocked("RuntimeFlags::GetVarMap"); }

Map *RuntimeFlags::GetStringVarMap() { mock_not_mocked("RuntimeFlags::GetStringVarMap"); }

void RuntimeFlags::DeleteAllFlags() { runtime_flags().clear(); }

// Strings

unsigned Strings::compare(const char *, const char *) { mock_not_mocked("Strings::compare"); }

// NameSpace

NameSpace::NameSpace(unsigned) {}

char *NameSpace::ReName(const char *name)
{
	if (!name)
		mock_not_mocked("NameSpace::ReName of no name");
	return strdup(name);
}

} // namespace Verific
