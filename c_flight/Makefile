CC = gcc
FLAGS = -std=c99 -Os -Wall -Wextra -Werror -Wpedantic -Wconversion -Wshadow -Wstrict-prototypes -Wmissing-prototypes -Wvla -fno-common
CORE = otr_sched.c otr_wire.c

all: libotr.so

libotr.so: $(CORE) otr_sched.h otr_wire.h
	$(CC) $(FLAGS) -fPIC -shared $(CORE) -o $@

check: libotr.so
	python3 replay.py ./libotr.so > actual.csv
	diff -u golden.csv actual.csv

static:
	cppcheck --std=c99 --enable=warning,style,performance,portability --error-exitcode=1 $(CORE)

proof:
	cbmc proof.c otr_sched.c --function main --unwind 21 --unwinding-assertions --bounds-check --pointer-check --signed-overflow-check

fuzz:
	clang -std=c99 -g -O1 -fsanitize=fuzzer,address,undefined fuzz_wire.c otr_wire.c -o fuzz_wire
	mkdir -p corpus
	python3 -c 'from pathlib import Path; Path("corpus/sample").write_bytes(bytes.fromhex("010100180000000100000001000003840000000ef89c7b87"))'
	./fuzz_wire -runs=100000 corpus
.PHONY: all check static proof fuzz
