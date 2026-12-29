#!/bin/sh
# Checks binary linkage contracts of the Bazel-built Yosys, yosys-abc, and
# slang plugin:
# 1. yosys and yosys-abc do not embed or import GPLv3 GNU Readline.
# 2. slang.so does not embed Verific symbols when Yosys is built with Verific.
set -eu
yosys=$1
slang=$2
abc="$(dirname "$yosys")/yosys-abc"

if ! command -v nm >/dev/null 2>&1; then
	echo "ERROR: nm is required to inspect binary symbols" >&2
	exit 1
fi
for bin in "$yosys" "$abc" "$slang"; do
	if [ ! -f "$bin" ]; then
		echo "ERROR: binary not found: $bin" >&2
		exit 1
	fi
done

dump_syms() {
	bin=$1
	if ! syms=$(nm -C "$bin"); then
		echo "FAIL: nm -C failed on $bin" >&2
		exit 1
	fi
	if [ -z "$syms" ]; then
		echo "FAIL: nm -C returned no symbols for $bin" >&2
		exit 1
	fi
	printf '%s\n' "$syms"
}

check_contract() {
	bin=$1
	required_pattern=$2
	required_label=$3
	forbidden_pattern=$4
	forbidden_label=$5

	syms=$(dump_syms "$bin")
	if ! printf '%s\n' "$syms" | grep -Eq "$required_pattern"; then
		echo "FAIL: $bin is missing expected $required_label symbols (cannot verify contract)" >&2
		exit 1
	fi
	if matches=$(printf '%s\n' "$syms" | grep -E "$forbidden_pattern" | head -n 5) && [ -n "$matches" ]; then
		echo "FAIL: $bin contains unexpected $forbidden_label symbols:" >&2
		printf '%s\n' "$matches" >&2
		exit 1
	fi

	# On ELF targets, require the dynamic symbol scan to succeed and return
	# symbols. On Mach-O, plain nm -C already reports dynamic symbols.
	if ! raw_magic=$(od -An -tx1 -N4 "$bin"); then
		echo "FAIL: od failed reading header of $bin" >&2
		exit 1
	fi
	magic=$(printf '%s' "$raw_magic" | tr -d ' \t\n')
	case "$magic" in
		[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F])
			;;
		*)
			echo "FAIL: invalid binary header '$magic' for $bin" >&2
			exit 1
			;;
	esac
	if [ "$magic" = "7f454c46" ]; then
		if ! dsyms=$(nm -D -C "$bin"); then
			echo "FAIL: nm -D -C failed on ELF binary $bin" >&2
			exit 1
		fi
		if [ -z "$dsyms" ]; then
			echo "FAIL: nm -D -C returned no dynamic symbols for ELF binary $bin" >&2
			exit 1
		fi
		if dmatches=$(printf '%s\n' "$dsyms" | grep -E "$forbidden_pattern" | head -n 5) && [ -n "$dmatches" ]; then
			echo "FAIL: $bin exports or imports unexpected dynamic $forbidden_label symbols:" >&2
			printf '%s\n' "$dmatches" >&2
			exit 1
		fi
	fi
}

READLINE_RE='(^| )[TtUu] _?(readline|rl_initialize|add_history)($|@)'
check_contract "$yosys" '(Yosys::| _?main$)' 'Yosys' "$READLINE_RE" 'GNU Readline'
check_contract "$abc" '(Abc_Start| _?main$)' 'ABC' "$READLINE_RE" 'GNU Readline'
check_contract "$slang" 'slang' 'slang plugin' 'Verific::' 'Verific'

echo "PASS: yosys and yosys-abc have no GNU Readline and slang.so has no Verific symbols"
