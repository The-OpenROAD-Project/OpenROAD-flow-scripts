// A mock of the Verific library for testing the Yosys Verific build option
// (--config=mock_verific). Written from Yosys's frontends/verific sources,
// which are ISC licensed. This is not Verific.

#include <algorithm>
#include <cstring>
#include <string>
#include <vector>

#include "DataBase.h"
#include "mock_verific.h"

namespace Verific {

// Att

Att::Att(const char *key, const char *value) : key_(key), value_(value ? value : ""), has_value_(value != nullptr) {}

const char *Att::Key() const { return key_.c_str(); }

const char *Att::Value() const { return has_value_ ? value_.c_str() : nullptr; }

// TypeRange

TypeRange *TypeRange::mock_std_logic()
{
	static TypeRange std_logic;
	return &std_logic;
}

// STD_LOGIC is an enumeration, not a scalar range of numbers.
unsigned TypeRange::IsTypeScalar() const { return 0; }

unsigned TypeRange::IsTypeEnum() const { return 1; }

const char *TypeRange::GetTypeName() const { return "STD_LOGIC"; }

long long TypeRange::GetScalarRangeLeftBound() const { mock_not_mocked("TypeRange::GetScalarRangeLeftBound"); }

long long TypeRange::GetScalarRangeRightBound() const { mock_not_mocked("TypeRange::GetScalarRangeRightBound"); }

int TypeRange::LeftRangeBound() const { mock_not_mocked("TypeRange::LeftRangeBound"); }

int TypeRange::RightRangeBound() const { mock_not_mocked("TypeRange::RightRangeBound"); }

unsigned TypeRange::NumBits() const { mock_not_mocked("TypeRange::NumBits"); }

Map *TypeRange::GetEnumIdMap() const { mock_not_mocked("TypeRange::GetEnumIdMap"); }

TypeRange *TypeRange::GetNext() const { mock_not_mocked("TypeRange::GetNext"); }

// DesignObj

DesignObj::DesignObj(const char *name) : mock_name(name) {}

DesignObj::~DesignObj()
{
	for (Att *att : mock_atts)
		delete att;
}

const char *DesignObj::Name() const { return mock_name.c_str(); }

linefile_type DesignObj::Linefile() const { return mock_linefile; }

Att *DesignObj::GetAtt(const char *key) const
{
	for (Att *att : mock_atts)
		if (strcmp(att->Key(), key) == 0)
			return att;
	return nullptr;
}

const char *DesignObj::GetAttValue(const char *key) const
{
	Att *att = GetAtt(key);
	return att ? att->Value() : nullptr;
}

unsigned DesignObj::AddAtt(Att *att)
{
	if (GetAtt(att->Key()))
		mock_not_mocked("DesignObj::AddAtt of an attribute already there");
	mock_atts.push_back(att);
	return 1;
}

// Everything the mock builds comes from VHDL.
unsigned DesignObj::IsFromVhdl() const { return 1; }

unsigned DesignObj::IsFromVerilog() const { mock_not_mocked("DesignObj::IsFromVerilog"); }

unsigned DesignObj::IsUserDeclared() const { return mock_user_declared; }

// Libset and Library

static std::vector<Library *> &libraries()
{
	static std::vector<Library *> all;
	return all;
}

Libset *Libset::Global() { mock_not_mocked("Libset::Global"); }

void Libset::Reset()
{
	for (Library *library : libraries())
		delete library;
	libraries().clear();
	Netlist::mock_set_present_design(nullptr);
}

Library *Library::Primitives() { mock_not_mocked("Library::Primitives"); }

Library *Library::Operators() { mock_not_mocked("Library::Operators"); }

Library *Library::mock_get(const char *name)
{
	for (Library *library : libraries())
		if (library->mock_name == name)
			return library;
	Library *library = new Library(name);
	libraries().push_back(library);
	return library;
}

Library::~Library()
{
	for (Cell *cell : mock_cells)
		delete cell;
}

// Cell

Cell::Cell(const char *name, Library *owner) : DesignObj(name), mock_owner(owner) { owner->mock_cells.push_back(this); }

Cell::~Cell()
{
	for (Netlist *netlist : mock_netlists)
		delete netlist;
}

Library *Cell::Owner() const { return mock_owner; }

unsigned Cell::NumOfNetlists() const { mock_not_mocked("Cell::NumOfNetlists"); }

Netlist *Cell::GetFirstNetlist() const { mock_not_mocked("Cell::GetFirstNetlist"); }

// Netlist

static Netlist *present_design = nullptr;

Netlist::Netlist(const char *name, Cell *owner) : DesignObj(name), mock_owner(owner) { owner->mock_netlists.push_back(this); }

Netlist::~Netlist()
{
	for (Instance *instance : mock_instances)
		delete instance;
	for (Port *port : mock_ports)
		delete port;
	for (Net *net : mock_nets)
		delete net;
}

void Netlist::mock_set_present_design(Netlist *netlist) { present_design = netlist; }

Netlist *Netlist::PresentDesign()
{
	if (!present_design)
		mock_not_mocked("Netlist::PresentDesign with no design elaborated");
	return present_design;
}

Cell *Netlist::Owner() const { return mock_owner; }

const char *Netlist::CellBaseName() const { return mock_owner->Name(); }

unsigned Netlist::IsBlackBox() const { return 0; }

unsigned Netlist::IsEmptyBox() const { return 0; }

unsigned Netlist::IsOperator() const { return 0; }

unsigned Netlist::IsPrimitive() const { return 0; }

unsigned Netlist::IsSigned() const { mock_not_mocked("Netlist::IsSigned"); }

TypeRange *Netlist::GetTypeRange(const char *name) const
{
	// The netlist itself has no type.
	if (mock_name == name)
		return nullptr;
	for (Net *net : mock_nets)
		if (net->mock_name == name)
			return TypeRange::mock_std_logic();
	mock_not_mocked((std::string("Netlist::GetTypeRange of '") + name + "'").c_str());
}

unsigned Netlist::IndexOf(Port *port) const
{
	auto it = std::find(mock_ports.begin(), mock_ports.end(), port);
	if (it == mock_ports.end())
		mock_not_mocked("Netlist::IndexOf a port of another netlist");
	return it - mock_ports.begin();
}

unsigned Netlist::NumOfRefs() const { mock_not_mocked("Netlist::NumOfRefs"); }

Array *Netlist::GetReferences() const { mock_not_mocked("Netlist::GetReferences"); }

Port *Netlist::GetPort(const char *) const { mock_not_mocked("Netlist::GetPort"); }

PortBus *Netlist::GetPortBus(const char *) const { mock_not_mocked("Netlist::GetPortBus"); }

void Netlist::ChangePortBusStructures(unsigned) { mock_not_mocked("Netlist::ChangePortBusStructures"); }

void Netlist::Flatten() { mock_not_mocked("Netlist::Flatten"); }

// The netlists the mock builds have no dangling logic: check that.
void Netlist::RemoveDanglingLogic(unsigned)
{
	for (Instance *instance : mock_instances) {
		Net *output = instance->mock_output;
		bool read = false;
		for (Port *port : mock_ports)
			if (port->mock_net == output && port->mock_dir == DIR_OUT)
				read = true;
		for (Instance *other : mock_instances)
			if (other->mock_input1 == output || other->mock_input2 == output)
				read = true;
		if (!read)
			mock_not_mocked("Netlist::RemoveDanglingLogic of a dangling instance");
	}
}

void Netlist::SetName(const char *) { mock_not_mocked("Netlist::SetName"); }

void Netlist::Add(Port *) { mock_not_mocked("Netlist::Add(Port *)"); }

void Netlist::Add(Net *) { mock_not_mocked("Netlist::Add(Net *)"); }

Net *Netlist::Buf(Net *) { mock_not_mocked("Netlist::Buf"); }

// OperWideCaseSelector

unsigned OperWideCaseSelector::GetNumBranches() const { mock_not_mocked("OperWideCaseSelector::GetNumBranches"); }

unsigned OperWideCaseSelector::GetNumConditions(unsigned) const { mock_not_mocked("OperWideCaseSelector::GetNumConditions"); }

void OperWideCaseSelector::GetCondition(unsigned, unsigned, Array *, Array *) const
{
	mock_not_mocked("OperWideCaseSelector::GetCondition");
}

// Port

Port::Port(const char *name, unsigned dir) : DesignObj(name), mock_dir(dir) {}

// The mock builds no buses.
PortBus *Port::Bus() const { return nullptr; }

unsigned Port::GetDir() const { return mock_dir; }

Net *Port::GetNet() const { return mock_net; }

unsigned Port::IsOutput() const { mock_not_mocked("Port::IsOutput"); }

// PortBus: the mock builds none.

unsigned PortBus::Size() const { mock_not_mocked("PortBus::Size"); }

int PortBus::LeftIndex() const { mock_not_mocked("PortBus::LeftIndex"); }

int PortBus::RightIndex() const { mock_not_mocked("PortBus::RightIndex"); }

unsigned PortBus::IsUp() const { mock_not_mocked("PortBus::IsUp"); }

unsigned PortBus::GetDir() const { mock_not_mocked("PortBus::GetDir"); }

Port *PortBus::ElementAtIndex(int) const { mock_not_mocked("PortBus::ElementAtIndex"); }

int PortBus::IndexOf(Port *) const { mock_not_mocked("PortBus::IndexOf"); }

// Net

Net::Net(const char *name) : DesignObj(name) {}

Netlist *Net::Owner() const { return mock_owner; }

unsigned Net::IsExternalTo(Netlist *netlist) const { return mock_owner != netlist; }

unsigned Net::IsGnd() const { mock_not_mocked("Net::IsGnd"); }

unsigned Net::IsPwr() const { mock_not_mocked("Net::IsPwr"); }

unsigned Net::IsX() const { mock_not_mocked("Net::IsX"); }

unsigned Net::IsConstant() const { mock_not_mocked("Net::IsConstant"); }

unsigned Net::IsRamNet() const { return 0; }

void Net::BlastNet() { mock_not_mocked("Net::BlastNet"); }

unsigned Net::Size() const { mock_not_mocked("Net::Size"); }

const char *Net::GetWideInitialValue() const { mock_not_mocked("Net::GetWideInitialValue"); }

// The mock's VHDL has no initial values.
char Net::GetInitialValue() const { return 0; }

NetBus *Net::Bus() const { mock_not_mocked("Net::Bus"); }

Instance *Net::Driver() const { mock_not_mocked("Net::Driver"); }

TypeRange *Net::GetOrigTypeRange() const { mock_not_mocked("Net::GetOrigTypeRange"); }

void Net::Connect(Port *) { mock_not_mocked("Net::Connect"); }

// NetBus: the mock builds none.

unsigned NetBus::Size() const { mock_not_mocked("NetBus::Size"); }

int NetBus::LeftIndex() const { mock_not_mocked("NetBus::LeftIndex"); }

int NetBus::RightIndex() const { mock_not_mocked("NetBus::RightIndex"); }

unsigned NetBus::IsUp() const { mock_not_mocked("NetBus::IsUp"); }

Net *NetBus::ElementAtIndex(int) const { mock_not_mocked("NetBus::ElementAtIndex"); }

// PortRef: the mock builds none.

Instance *PortRef::GetInst() const { mock_not_mocked("PortRef::GetInst"); }

Port *PortRef::GetPort() const { mock_not_mocked("PortRef::GetPort"); }

Net *PortRef::GetNet() const { mock_not_mocked("PortRef::GetNet"); }

unsigned PortRef::IsOutput() const { mock_not_mocked("PortRef::IsOutput"); }

// Instance

Instance::Instance(const char *name, unsigned type, Net *input1, Net *input2, Net *output) :
		DesignObj(name), mock_type(type), mock_input1(input1), mock_input2(input2), mock_output(output)
{
	if (type != PRIM_XOR)
		mock_not_mocked("an instance that is not PRIM_XOR");
}

unsigned Instance::Type() const { return mock_type; }

Netlist *Instance::View() const { mock_not_mocked("Instance::View"); }

Netlist *Instance::Owner() const { mock_not_mocked("Instance::Owner"); }

unsigned Instance::IsOperator() const { mock_not_mocked("Instance::IsOperator"); }

unsigned Instance::IsPrimitive() const { mock_not_mocked("Instance::IsPrimitive"); }

Net *Instance::GetInput() const { mock_not_mocked("Instance::GetInput"); }

Net *Instance::GetInput1() const { return mock_input1; }

Net *Instance::GetInput2() const { return mock_input2; }

Net *Instance::GetOutput() const { return mock_output; }

Net *Instance::GetControl() const { mock_not_mocked("Instance::GetControl"); }

Net *Instance::GetCin() const { mock_not_mocked("Instance::GetCin"); }

Net *Instance::GetCout() const { mock_not_mocked("Instance::GetCout"); }

Net *Instance::GetClock() const { mock_not_mocked("Instance::GetClock"); }

Net *Instance::GetSet() const { mock_not_mocked("Instance::GetSet"); }

Net *Instance::GetReset() const { mock_not_mocked("Instance::GetReset"); }

Net *Instance::GetAsyncCond() const { mock_not_mocked("Instance::GetAsyncCond"); }

Net *Instance::GetAsyncVal() const { mock_not_mocked("Instance::GetAsyncVal"); }

unsigned Instance::InputSize() const { mock_not_mocked("Instance::InputSize"); }

unsigned Instance::Input1Size() const { mock_not_mocked("Instance::Input1Size"); }

unsigned Instance::Input2Size() const { mock_not_mocked("Instance::Input2Size"); }

unsigned Instance::OutputSize() const { mock_not_mocked("Instance::OutputSize"); }

Net *Instance::GetInputBit(unsigned) const { mock_not_mocked("Instance::GetInputBit"); }

Net *Instance::GetInput1Bit(unsigned) const { mock_not_mocked("Instance::GetInput1Bit"); }

Net *Instance::GetInput2Bit(unsigned) const { mock_not_mocked("Instance::GetInput2Bit"); }

Net *Instance::GetOutputBit(unsigned) const { mock_not_mocked("Instance::GetOutputBit"); }

Net *Instance::GetNet(Port *) const { mock_not_mocked("Instance::GetNet"); }

void Instance::Connect(Port *, Net *) { mock_not_mocked("Instance::Connect"); }

void Instance::Disconnect(Port *) { mock_not_mocked("Instance::Disconnect"); }

} // namespace Verific
