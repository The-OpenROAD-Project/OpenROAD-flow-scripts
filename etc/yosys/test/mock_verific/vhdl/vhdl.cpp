// A mock of the Verific library for testing the Yosys Verific build option
// (--config=mock_verific). Written from Yosys's frontends/verific sources,
// which are ISC licensed. This is not Verific.
//
// Reads exactly this shape of VHDL, any case, with -- comments:
//
//   library ieee; use ieee.std_logic_1164.all;
//   entity E is port (P : in|out std_logic; ...); end [entity] [E];
//   architecture A of E is begin O <= I1 xor I2; end [architecture] [A];
//
// and stops the program on anything else.

#include <cctype>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

#include "DataBase.h"
#include "VhdlIdDef.h"
#include "VhdlUnits.h"
#include "mock_verific.h"
#include "vhdl_file.h"

namespace Verific {

namespace {

struct Token {
	std::string text; // lower case
	std::string orig; // as written
	unsigned line;
};

std::vector<Token> tokenize(const std::string &source)
{
	std::vector<Token> tokens;
	unsigned line = 1;
	size_t i = 0;
	while (i < source.size()) {
		char c = source[i];
		if (c == '\n') {
			line++;
			i++;
		} else if (isspace((unsigned char)c)) {
			i++;
		} else if (source.compare(i, 2, "--") == 0) {
			while (i < source.size() && source[i] != '\n')
				i++;
		} else if (isalpha((unsigned char)c)) {
			size_t start = i;
			while (i < source.size() && (isalnum((unsigned char)source[i]) || source[i] == '_'))
				i++;
			std::string orig = source.substr(start, i - start);
			std::string text = orig;
			for (char &ch : text)
				ch = tolower((unsigned char)ch);
			tokens.push_back({text, orig, line});
		} else if (source.compare(i, 2, "<=") == 0) {
			tokens.push_back({"<=", "<=", line});
			i += 2;
		} else {
			// Punctuation, or anything else for the parser to refuse.
			tokens.push_back({std::string(1, c), std::string(1, c), line});
			i++;
		}
	}
	return tokens;
}

class Parser {
public:
	Parser(const std::string &file_name, const std::vector<Token> &tokens) : file_name_(file_name), tokens_(tokens) {}

	VhdlPrimaryUnit *parse()
	{
		expect("library");
		expect("ieee");
		expect(";");
		expect("use");
		expect("ieee");
		expect(".");
		expect("std_logic_1164");
		expect(".");
		expect("all");
		expect(";");

		expect("entity");
		Token entity = identifier();
		VhdlPrimaryUnit *unit = new VhdlPrimaryUnit(entity.orig);
		unit->mock_file_name = file_name_;
		expect("is");
		expect("port");
		expect("(");
		while (true) {
			Token port = identifier();
			for (auto &other : unit->mock_ports)
				if (other.name == port.text)
					refuse(port);
			expect(":");
			unsigned dir;
			if (accept("in"))
				dir = DIR_IN;
			else if (accept("out"))
				dir = DIR_OUT;
			else
				refuse(peek());
			expect("std_logic");
			unit->mock_ports.push_back({port.text, dir, port.line});
			if (accept(")"))
				break;
			expect(";");
		}
		expect(";");
		end("entity", entity.text);

		Token architecture = expect("architecture");
		Token name = identifier();
		unit->mock_architecture = name.text;
		unit->mock_architecture_line = architecture.line;
		expect("of");
		expect(entity.text);
		expect("is");
		expect("begin");

		Token target = identifier();
		port_of(unit, target, DIR_OUT);
		expect("<=");
		Token operand1 = identifier();
		port_of(unit, operand1, DIR_IN);
		expect("xor");
		Token operand2 = identifier();
		port_of(unit, operand2, DIR_IN);
		expect(";");
		unit->mock_target = target.text;
		unit->mock_operand1 = operand1.text;
		unit->mock_operand2 = operand2.text;
		unit->mock_statement_line = target.line;

		end("architecture", name.text);
		if (pos_ != tokens_.size())
			refuse(peek());
		return unit;
	}

private:
	const std::string file_name_;
	const std::vector<Token> &tokens_;
	size_t pos_ = 0;

	[[noreturn]] void refuse(const Token &token)
	{
		std::ostringstream what;
		what << "VHDL \"" << token.orig << "\" at " << file_name_ << ":" << token.line << " in vhdl_file::Analyze";
		mock_not_mocked(what.str().c_str());
	}

	const Token &peek()
	{
		static const Token end_of_file = {"", "end of file", 0};
		return pos_ < tokens_.size() ? tokens_[pos_] : end_of_file;
	}

	bool accept(const std::string &text)
	{
		if (pos_ < tokens_.size() && tokens_[pos_].text == text) {
			pos_++;
			return true;
		}
		return false;
	}

	Token expect(const std::string &text)
	{
		if (!accept(text))
			refuse(peek());
		return tokens_[pos_ - 1];
	}

	Token identifier()
	{
		static const char *const reserved[] = {"library", "use", "entity", "is", "port", "in", "out", "end",
				"architecture", "of", "begin", "xor", "and", "or", "not", "std_logic"};
		const Token &token = peek();
		if (token.text.empty() || !isalpha((unsigned char)token.text[0]))
			refuse(token);
		for (const char *word : reserved)
			if (token.text == word)
				refuse(token);
		pos_++;
		return token;
	}

	// end [<keyword>] [<name>] ;
	void end(const char *keyword, const std::string &name)
	{
		expect("end");
		accept(keyword);
		accept(name);
		expect(";");
	}

	void port_of(VhdlPrimaryUnit *unit, const Token &token, unsigned dir)
	{
		for (auto &port : unit->mock_ports)
			if (port.name == token.text && port.dir == dir)
				return;
		refuse(token);
	}
};

std::vector<VhdlLibrary *> &vhdl_libraries()
{
	static std::vector<VhdlLibrary *> all;
	return all;
}

std::string &default_library_path()
{
	static std::string path;
	return path;
}

} // namespace

// VhdlLibrary and its units

VhdlIdDef *VhdlDesignUnit::Id() const { return const_cast<VhdlIdDef *>(&mock_id); }

const char *VhdlIdDef::OrigName() const { return mock_orig_name.c_str(); }

void VhdlPrimaryUnit::SetCompileAsBlackbox() { mock_not_mocked("VhdlPrimaryUnit::SetCompileAsBlackbox"); }

VhdlLibrary::~VhdlLibrary()
{
	for (VhdlPrimaryUnit *unit : mock_units)
		delete unit;
}

VhdlPrimaryUnit *VhdlLibrary::GetPrimUnit(const char *name) const
{
	std::string lower = name;
	for (char &c : lower)
		c = tolower((unsigned char)c);
	for (VhdlPrimaryUnit *unit : mock_units) {
		std::string unit_name = unit->mock_id.mock_orig_name;
		for (char &c : unit_name)
			c = tolower((unsigned char)c);
		if (unit_name == lower)
			return unit;
	}
	return nullptr;
}

// vhdl_file

unsigned vhdl_file::Analyze(const char *file_name, const char *lib_name, unsigned vhdl_mode)
{
	if (vhdl_mode != VHDL_2008)
		mock_not_mocked("vhdl_file::Analyze in a mode other than VHDL_2008");
	if (default_library_path().empty())
		mock_not_mocked("vhdl_file::Analyze with no default library path");

	std::ifstream file(file_name);
	if (!file)
		mock_not_mocked((std::string("vhdl_file::Analyze of unreadable file ") + file_name).c_str());
	std::stringstream source;
	source << file.rdbuf();

	std::vector<Token> tokens = tokenize(source.str());
	VhdlPrimaryUnit *unit = Parser(file_name, tokens).parse();

	VhdlLibrary *library = GetLibrary(lib_name, 1);
	if (library->GetPrimUnit(unit->Id()->OrigName()))
		mock_not_mocked("vhdl_file::Analyze of a unit already analysed");
	library->mock_units.push_back(unit);
	return 1;
}

unsigned vhdl_file::Elaborate(const char *unit_name, const char *lib_name, const char *architecture_name, Map *parameters)
{
	if (architecture_name)
		mock_not_mocked("vhdl_file::Elaborate of a named architecture");
	if (parameters && parameters->Size())
		mock_not_mocked("vhdl_file::Elaborate with parameters");
	VhdlLibrary *vhdl_library = GetLibrary(lib_name, 0);
	VhdlPrimaryUnit *unit = vhdl_library ? vhdl_library->GetPrimUnit(unit_name) : nullptr;
	if (!unit)
		mock_not_mocked((std::string("vhdl_file::Elaborate of unknown unit ") + unit_name).c_str());

	const char *file_name = unit->mock_file_name.c_str();
	Cell *cell = new Cell(unit->Id()->OrigName(), Library::mock_get(lib_name));
	Netlist *netlist = new Netlist(unit->mock_architecture.c_str(), cell);
	netlist->mock_linefile = LineFile::mock_make(file_name, unit->mock_architecture_line);

	auto net_of = [&](const std::string &name) -> Net * {
		for (Net *net : netlist->mock_nets)
			if (net->mock_name == name)
				return net;
		mock_not_mocked("vhdl_file::Elaborate of a statement on an unknown signal");
	};

	for (auto &mock_port : unit->mock_ports) {
		linefile_type linefile = LineFile::mock_make(file_name, mock_port.line);
		Net *net = new Net(mock_port.name.c_str());
		net->mock_linefile = linefile;
		net->mock_user_declared = true;
		net->mock_owner = netlist;
		netlist->mock_nets.push_back(net);
		Port *port = new Port(mock_port.name.c_str(), mock_port.dir);
		port->mock_linefile = linefile;
		port->mock_user_declared = true;
		port->mock_net = net;
		netlist->mock_ports.push_back(port);
	}

	Instance *instance = new Instance("i1", PRIM_XOR, net_of(unit->mock_operand1), net_of(unit->mock_operand2), net_of(unit->mock_target));
	instance->mock_linefile = LineFile::mock_make(file_name, unit->mock_statement_line);
	netlist->mock_instances.push_back(instance);

	Netlist::mock_set_present_design(netlist);
	return 1;
}

unsigned vhdl_file::ElaborateAll(const char *) { mock_not_mocked("vhdl_file::ElaborateAll"); }

VhdlLibrary *vhdl_file::GetLibrary(const char *lib_name, unsigned create)
{
	for (VhdlLibrary *library : vhdl_libraries())
		if (library->mock_name == lib_name)
			return library;
	if (!create)
		return nullptr;
	VhdlLibrary *library = new VhdlLibrary(lib_name);
	vhdl_libraries().push_back(library);
	return library;
}

// The mock reads no packages from it: it knows ieee.std_logic_1164.
void vhdl_file::SetDefaultLibraryPath(const char *path) { default_library_path() = path; }

void vhdl_file::PrettyPrint(const char *, const char *, const char *) { mock_not_mocked("vhdl_file::PrettyPrint"); }

void vhdl_file::Reset()
{
	for (VhdlLibrary *library : vhdl_libraries())
		delete library;
	vhdl_libraries().clear();
	default_library_path().clear();
}

} // namespace Verific
