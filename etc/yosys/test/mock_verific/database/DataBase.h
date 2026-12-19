// A mock of the Verific library for testing the Yosys Verific build option
// (--config=mock_verific). Written from Yosys's frontends/verific sources,
// which are ISC licensed. This is not Verific.
//
// The netlist database: libraries of cells, each with netlists of ports,
// nets and instances. Members named mock_* are the mock's own, for the
// vhdl component to build netlists with; Yosys does not use them.

#ifndef MOCK_VERIFIC_DATABASE_H
#define MOCK_VERIFIC_DATABASE_H

#include <string>
#include <utility>
#include <vector>

#include "Array.h"
#include "DBCompileFlags.h"
#include "LineFile.h"
#include "Map.h"
#include "Message.h"
#include "Strings.h"
#include "mock_verific.h"

namespace Verific {

class Cell;
class Instance;
class Library;
class Net;
class NetBus;
class Netlist;
class Port;
class PortBus;
class PortRef;

enum {
	DIR_NONE,
	DIR_IN,
	DIR_OUT,
	DIR_INOUT,
};

// Instance types.
enum {
	PRIM_NONE,
	PRIM_AND,
	PRIM_BUF,
	PRIM_BUFIF1,
	PRIM_DFF,
	PRIM_DFFRS,
	PRIM_DLATCH,
	PRIM_DLATCHRS,
	PRIM_FADD,
	PRIM_GND,
	PRIM_HDL_ASSERTION,
	PRIM_INV,
	PRIM_MUX,
	PRIM_NAND,
	PRIM_NOR,
	PRIM_OR,
	PRIM_PWR,
	PRIM_SVA_EXPECT,
	PRIM_TRI,
	PRIM_X,
	PRIM_XNOR,
	PRIM_XOR,
	PRIM_Z,
	OPER_ADDER,
	OPER_CLOCKED_WRITE_PORT,
	OPER_DECODER,
	OPER_DIVIDER,
	OPER_ENABLED_DECODER,
	OPER_EQUAL,
	OPER_LESSTHAN,
	OPER_MINUS,
	OPER_MODULO,
	OPER_MULTIPLIER,
	OPER_NEQUAL,
	OPER_NTO1MUX,
	OPER_READ_PORT,
	OPER_REDUCE_AND,
	OPER_REDUCE_NAND,
	OPER_REDUCE_NOR,
	OPER_REDUCE_OR,
	OPER_REDUCE_XNOR,
	OPER_REDUCE_XOR,
	OPER_REMAINDER,
	OPER_SELECTOR,
	OPER_SHIFT_LEFT,
	OPER_SHIFT_RIGHT,
	OPER_UMINUS,
	OPER_WIDE_AND,
	OPER_WIDE_BUF,
	OPER_WIDE_CASE_SELECT_BOX,
	OPER_WIDE_DFF,
	OPER_WIDE_DFFRS,
	OPER_WIDE_DLATCH,
	OPER_WIDE_DLATCHRS,
	OPER_WIDE_INV,
	OPER_WIDE_MUX,
	OPER_WIDE_NTO1MUX,
	OPER_WIDE_OR,
	OPER_WIDE_SELECTOR,
	OPER_WIDE_TRI,
	OPER_WIDE_XNOR,
	OPER_WIDE_XOR,
	OPER_WRITE_PORT,
};

class Att {
public:
	Att(const char *key, const char *value);
	const char *Key() const;
	const char *Value() const;

private:
	std::string key_;
	std::string value_;
	bool has_value_;
};

// The type of a net or port. The mock has one: STD_LOGIC.
class TypeRange {
public:
	unsigned IsTypeScalar() const;
	unsigned IsTypeEnum() const;
	const char *GetTypeName() const;
	long long GetScalarRangeLeftBound() const;
	long long GetScalarRangeRightBound() const;
	int LeftRangeBound() const;
	int RightRangeBound() const;
	unsigned NumBits() const;
	Map *GetEnumIdMap() const;
	TypeRange *GetNext() const;

	// Mock: the STD_LOGIC type.
	static TypeRange *mock_std_logic();

private:
	TypeRange() {}
};

class DesignObj {
public:
	virtual ~DesignObj();
	const char *Name() const;
	linefile_type Linefile() const;
	Att *GetAtt(const char *key) const;
	const char *GetAttValue(const char *key) const;
	unsigned AddAtt(Att *att);
	unsigned IsFromVhdl() const;
	unsigned IsFromVerilog() const;
	unsigned IsUserDeclared() const;

	// Mock
	explicit DesignObj(const char *name);
	std::string mock_name;
	linefile_type mock_linefile = nullptr;
	bool mock_user_declared = false;
	std::vector<Att *> mock_atts;
};

#define FOREACH_ATTRIBUTE(OBJ, MI, ATT) MOCK_FOREACH((OBJ)->mock_atts, MI, ATT)

class Libset {
public:
	static Libset *Global();
	static void Reset();
};

class Library : public DesignObj {
public:
	static Library *Primitives();
	static Library *Operators();

	// Mock: the library of that name, created on first use.
	static Library *mock_get(const char *name);
	explicit Library(const char *name) : DesignObj(name) {}
	~Library() override;
	std::vector<Cell *> mock_cells;
};

class Cell : public DesignObj {
public:
	Library *Owner() const;
	unsigned NumOfNetlists() const;
	Netlist *GetFirstNetlist() const;

	// Mock
	Cell(const char *name, Library *owner);
	~Cell() override;
	Library *mock_owner;
	std::vector<Netlist *> mock_netlists;
};

class Netlist : public DesignObj {
public:
	static Netlist *PresentDesign();
	Cell *Owner() const;
	const char *CellBaseName() const;
	unsigned IsBlackBox() const;
	unsigned IsEmptyBox() const;
	unsigned IsOperator() const;
	unsigned IsPrimitive() const;
	unsigned IsSigned() const;
	TypeRange *GetTypeRange(const char *name) const;
	unsigned IndexOf(Port *port) const;
	unsigned NumOfRefs() const;
	Array *GetReferences() const;
	Port *GetPort(const char *name) const;
	PortBus *GetPortBus(const char *name) const;
	void ChangePortBusStructures(unsigned hierarchical);
	void Flatten();
	void RemoveDanglingLogic(unsigned keep);
	void SetName(const char *name);
	void Add(Port *port);
	void Add(Net *net);
	Net *Buf(Net *net);

	// Mock: a netlist the mock builds is owned by its cell and owns
	// everything in it.
	Netlist(const char *name, Cell *owner);
	~Netlist() override;
	static void mock_set_present_design(Netlist *netlist);
	Cell *mock_owner;
	std::vector<Port *> mock_ports;
	std::vector<PortBus *> mock_portbuses;
	std::vector<Net *> mock_nets;
	std::vector<NetBus *> mock_netbuses;
	std::vector<Instance *> mock_instances;
	std::vector<std::pair<const char *, const char *>> mock_parameters;
};

#define FOREACH_PORT_OF_NETLIST(NL, MI, P) MOCK_FOREACH((NL)->mock_ports, MI, P)
#define FOREACH_PORTBUS_OF_NETLIST(NL, MI, PB) MOCK_FOREACH((NL)->mock_portbuses, MI, PB)
#define FOREACH_NET_OF_NETLIST(NL, MI, N) MOCK_FOREACH((NL)->mock_nets, MI, N)
#define FOREACH_NETBUS_OF_NETLIST(NL, MI, NB) MOCK_FOREACH((NL)->mock_netbuses, MI, NB)
#define FOREACH_INSTANCE_OF_NETLIST(NL, MI, I) MOCK_FOREACH((NL)->mock_instances, MI, I)
#define FOREACH_PARAMETER_OF_NETLIST(NL, MI, K, V) \
	for ((MI) = 0; (MI) < (NL)->mock_parameters.size() && \
			(((K) = (NL)->mock_parameters[(MI)].first), ((V) = (NL)->mock_parameters[(MI)].second), 1); (MI)++)

#define FOREACH_LIBRARY_OF_LIBSET(LS, MI, L) MOCK_FOREACH_NOT_MOCKED("FOREACH_LIBRARY_OF_LIBSET", MI)
#define FOREACH_CELL_OF_LIBRARY(L, MI, C) MOCK_FOREACH_NOT_MOCKED("FOREACH_CELL_OF_LIBRARY", MI)
#define FOREACH_NETLIST_OF_CELL(C, MI, NL) MOCK_FOREACH_NOT_MOCKED("FOREACH_NETLIST_OF_CELL", MI)

class OperWideCaseSelector : public Netlist {
public:
	unsigned GetNumBranches() const;
	unsigned GetNumConditions(unsigned branch) const;
	void GetCondition(unsigned branch, unsigned condition, Array *left_bound, Array *right_bound) const;
};

class Port : public DesignObj {
public:
	Port(const char *name, unsigned dir);
	PortBus *Bus() const;
	unsigned GetDir() const;
	Net *GetNet() const;
	unsigned IsOutput() const;

	// Mock
	unsigned mock_dir;
	Net *mock_net = nullptr;
};

class PortBus : public DesignObj {
public:
	unsigned Size() const;
	int LeftIndex() const;
	int RightIndex() const;
	unsigned IsUp() const;
	unsigned GetDir() const;
	Port *ElementAtIndex(int index) const;
	int IndexOf(Port *port) const;

private:
	PortBus() : DesignObj("") {}
};

#define FOREACH_PORT_OF_PORTBUS(PB, SI, P) MOCK_FOREACH_NOT_MOCKED("FOREACH_PORT_OF_PORTBUS", SI)

class Net : public DesignObj {
public:
	explicit Net(const char *name);
	Netlist *Owner() const;
	unsigned IsExternalTo(Netlist *netlist) const;
	unsigned IsGnd() const;
	unsigned IsPwr() const;
	unsigned IsX() const;
	unsigned IsConstant() const;
	unsigned IsRamNet() const;
	void BlastNet();
	unsigned Size() const;
	const char *GetWideInitialValue() const;
	char GetInitialValue() const;
	NetBus *Bus() const;
	Instance *Driver() const;
	TypeRange *GetOrigTypeRange() const;
	void Connect(Port *port);

	// Mock
	Netlist *mock_owner = nullptr;
};

#define FOREACH_PORTREF_OF_NET(N, SI, PR) MOCK_FOREACH_NOT_MOCKED("FOREACH_PORTREF_OF_NET", SI)

class NetBus : public DesignObj {
public:
	unsigned Size() const;
	int LeftIndex() const;
	int RightIndex() const;
	unsigned IsUp() const;
	Net *ElementAtIndex(int index) const;

private:
	NetBus() : DesignObj("") {}
};

#define FOREACH_NET_OF_NETBUS(NB, MI, N) MOCK_FOREACH_NOT_MOCKED("FOREACH_NET_OF_NETBUS", MI)

class PortRef {
public:
	Instance *GetInst() const;
	Port *GetPort() const;
	Net *GetNet() const;
	unsigned IsOutput() const;

private:
	PortRef() {}
};

class Instance : public DesignObj {
public:
	unsigned Type() const;
	Netlist *View() const;
	Netlist *Owner() const;
	unsigned IsOperator() const;
	unsigned IsPrimitive() const;
	Net *GetInput() const;
	Net *GetInput1() const;
	Net *GetInput2() const;
	Net *GetOutput() const;
	Net *GetControl() const;
	Net *GetCin() const;
	Net *GetCout() const;
	Net *GetClock() const;
	Net *GetSet() const;
	Net *GetReset() const;
	Net *GetAsyncCond() const;
	Net *GetAsyncVal() const;
	unsigned InputSize() const;
	unsigned Input1Size() const;
	unsigned Input2Size() const;
	unsigned OutputSize() const;
	Net *GetInputBit(unsigned index) const;
	Net *GetInput1Bit(unsigned index) const;
	Net *GetInput2Bit(unsigned index) const;
	Net *GetOutputBit(unsigned index) const;
	Net *GetNet(Port *port) const;
	void Connect(Port *port, Net *net);
	void Disconnect(Port *port);

	// Mock: a two-input gate of mock_type.
	Instance(const char *name, unsigned type, Net *input1, Net *input2, Net *output);
	unsigned mock_type;
	Net *mock_input1;
	Net *mock_input2;
	Net *mock_output;
};

#define FOREACH_PORTREF_OF_INST(I, MI, PR) MOCK_FOREACH_NOT_MOCKED("FOREACH_PORTREF_OF_INST", MI)
#define FOREACH_PARAMETER_OF_INST(I, MI, K, V) MOCK_FOREACH_NOT_MOCKED("FOREACH_PARAMETER_OF_INST", MI)

} // namespace Verific

#endif
