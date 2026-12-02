CC = gcc
CXX = g++
FLAGS = -std=c99 -Os -Wall -Wextra -Werror -Wpedantic -Wconversion -Wshadow -Wstrict-prototypes -Wmissing-prototypes -Wvla -fno-common
CXXFLAGS = -std=c++17 -O2 -fno-exceptions -fno-rtti -Wall -Wextra -Werror -Wpedantic
CORE = otr_sched.c otr_wire.c

all: libotr.so

libotr.so: $(CORE) otr_sched.h otr_wire.h
	$(CC) $(FLAGS) -fPIC -shared $(CORE) -o $@

check: libotr.so
	python3 replay.py ./libotr.so > actual.csv
	diff -u golden.csv actual.csv

cpp-hil: $(CORE) otr_sched.h otr_wire.h adapters/otr_fprime.hpp adapters/hil_actuator_test.cpp
	$(CC) $(FLAGS) -c otr_sched.c -o otr_sched.o
	$(CC) $(FLAGS) -c otr_wire.c -o otr_wire.o
	$(CXX) $(CXXFLAGS) adapters/hil_actuator_test.cpp otr_sched.o otr_wire.o -o hil_actuator_test
	./hil_actuator_test
	rm -f otr_sched.o otr_wire.o hil_actuator_test

clean:
	rm -f libotr.so actual.csv otr_bench otr_sched.o otr_wire.o hil_actuator_test

.PHONY: all check cpp-hil clean
