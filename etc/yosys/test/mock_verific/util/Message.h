// A mock of the Verific library for testing the Yosys Verific build option
// (--config=mock_verific). Written from Yosys's frontends/verific sources,
// which are ISC licensed. This is not Verific.

#ifndef MOCK_VERIFIC_MESSAGE_H
#define MOCK_VERIFIC_MESSAGE_H

#include <cstdarg>
#include <ctime>

#include "LineFile.h"
#include "mock_verific.h"

namespace Verific {

enum msg_type_t {
	VERIFIC_NONE,
	VERIFIC_ERROR,
	VERIFIC_WARNING,
	VERIFIC_IGNORE,
	VERIFIC_INFO,
	VERIFIC_COMMENT,
	VERIFIC_PROGRAM_ERROR,
};

// Yosys's msg_func.
typedef void (*mock_msg_callback)(msg_type_t msg_type, const char *message_id, linefile_type linefile, const char *msg, va_list args);

class Message {
public:
	static void SetConsoleOutput(unsigned on);
	static void RegisterCallBackMsg(mock_msg_callback callback);
	static const char *ReleaseString();
	static time_t ReleaseDate();
	static msg_type_t GetMessageType(const char *message_id);
	static void SetMessageType(const char *message_id, msg_type_t type);
	static void ClearMessageType(const char *message_id);
	static void SetAllMessageType(msg_type_t from, msg_type_t to);
	static void Reset();
};

} // namespace Verific

#endif
