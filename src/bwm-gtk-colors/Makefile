BUILD_DIR ?= ../../build/bwm-gtk-colors
PREFIX ?= $(HOME)/.local/share/bwm
all:
	cmake -S . -B $(BUILD_DIR) -DCMAKE_BUILD_TYPE=Release
	cmake --build $(BUILD_DIR) -j4
install: all
	install -d $(PREFIX)/bin
	install -m755 $(BUILD_DIR)/bwm-gtk-colors $(PREFIX)/bin/.bwm-gtk-colors.tmp
	mv -f $(PREFIX)/bin/.bwm-gtk-colors.tmp $(PREFIX)/bin/bwm-gtk-colors
	install -d $(PREFIX)/licenses/bwm-gtk-colors
	install -m644 LICENSES/*.txt README.md $(PREFIX)/licenses/bwm-gtk-colors/
.PHONY: all install
