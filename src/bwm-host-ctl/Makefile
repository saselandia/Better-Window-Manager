BUILD := ../../build/bwm-host-ctl
DATA ?= $(if $(XDG_DATA_HOME),$(XDG_DATA_HOME),$(HOME)/.local/share)
TARGET := $(DATA)/bwm/bin/bwm-host-ctl
CC ?= gcc
CFLAGS ?= -O2 -Wall -Wextra -Werror

.PHONY: all install clean

all: $(BUILD)/bwm-host-ctl

$(BUILD)/bwm-host-ctl: bwm-host-ctl.c
	mkdir -p $(BUILD)
	$(CC) $(CFLAGS) -o $@ $<

install: all
	install -d "$(dir $(TARGET))"
	tmp="$$(mktemp "$(dir $(TARGET)).bwm-host-ctl.XXXXXX")"; \
	cp "$(BUILD)/bwm-host-ctl" "$$tmp" && \
	chmod 755 "$$tmp" && \
	mv -f "$$tmp" "$(TARGET)"

clean:
	rm -rf $(BUILD)
