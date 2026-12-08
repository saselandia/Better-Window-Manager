BUILD := ../../build/bwm-qt-refresh-sync
DATA ?= $(if $(XDG_DATA_HOME),$(XDG_DATA_HOME),$(HOME)/.local/share)
TARGET := $(DATA)/bwm/plugins/generic/libbwmrefreshsync.so

.PHONY: all install clean

all:
	cmake -S . -B $(BUILD) -DCMAKE_BUILD_TYPE=Release
	cmake --build $(BUILD) -j$$(nproc)

install: all
	install -d "$(dir $(TARGET))"
	tmp="$$(mktemp "$(dir $(TARGET)).libbwmrefreshsync.so.XXXXXX")"; \
	cp "$(BUILD)/plugins/generic/libbwmrefreshsync.so" "$$tmp" && \
	chmod 755 "$$tmp" && \
	mv -f "$$tmp" "$(TARGET)"

clean:
	rm -rf $(BUILD)
