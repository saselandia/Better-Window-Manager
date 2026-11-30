PREFIX ?= $(if $(XDG_DATA_HOME),$(XDG_DATA_HOME),$(HOME)/.local/share)/bwm
BUILD ?= ../../build/bwm-qt-style-sync

all:
	cmake -S . -B $(BUILD) -DCMAKE_BUILD_TYPE=RelWithDebInfo
	cmake --build $(BUILD) -j4

install: all
	install -d "$(PREFIX)/plugins/generic"
	install -m 755 "$(BUILD)/plugins/generic/libbwmstylesync.so" "$(PREFIX)/plugins/generic/.libbwmstylesync.so.tmp"
	mv -f "$(PREFIX)/plugins/generic/.libbwmstylesync.so.tmp" "$(PREFIX)/plugins/generic/libbwmstylesync.so"

check: all
	python3 check-live.py --build $(BUILD)

.PHONY: all install check
