#!/usr/bin/env bash

QUICKSHELL_CONFIG_NAME="ii"
XDG_CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
XDG_CACHE_HOME="${XDG_CACHE_HOME:-$HOME/.cache}"
XDG_STATE_HOME="${XDG_STATE_HOME:-$HOME/.local/state}"
CONFIG_DIR="$XDG_CONFIG_HOME/quickshell/$QUICKSHELL_CONFIG_NAME"
CACHE_DIR="$XDG_CACHE_HOME/quickshell"
STATE_DIR="$XDG_STATE_HOME/quickshell"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SHELL_CONFIG_FILE="$XDG_CONFIG_HOME/illogical-impulse/config.json"
MATUGEN_DIR="$XDG_CONFIG_HOME/matugen"
terminalscheme="$SCRIPT_DIR/terminal/scheme-base.json"
COLORS_PYTHON="$XDG_CONFIG_HOME/hypr/skins/default/scripts/colors-python.sh"
if [[ -z "${BWM_COLORS_REQUEST:-}" ]]; then
    exec python3 "$XDG_CONFIG_HOME/hypr/skins/default/scripts/matugen-fast.py" --request "$0" "$@"
fi

handle_kde_material_you_colors() {
    # Check if Qt app theming is enabled in config
    if [ -f "$SHELL_CONFIG_FILE" ]; then
        enable_qt_apps=$(jq -r '.appearance.wallpaperTheming.enableQtApps' "$SHELL_CONFIG_FILE")
        if [ "$enable_qt_apps" == "false" ]; then
            return
        fi
    fi

    # Map $type_flag to allowed scheme variants for kde-material-you-colors-wrapper.sh
    local kde_scheme_variant=""
    case "$type_flag" in
        scheme-content|scheme-expressive|scheme-fidelity|scheme-fruit-salad|scheme-monochrome|scheme-neutral|scheme-rainbow|scheme-tonal-spot)
            kde_scheme_variant="$type_flag"
            ;;
        *)
            kde_scheme_variant="scheme-tonal-spot" # default
            ;;
    esac
    # BWM: the wrapper lives in the default (end-4) skin folder
    "$XDG_CONFIG_HOME"/hypr/skins/default/scripts/kde-material-you-colors-wrapper.sh --scheme-variant "$kde_scheme_variant"
}

pre_process() {
    local mode_flag="$1"
    # Set GNOME color-scheme if mode_flag is dark or light
    if [[ "$mode_flag" == "dark" ]]; then
        gsettings set org.gnome.desktop.interface color-scheme 'prefer-dark'
        python3 ~/.config/hypr/scripts/gtk-theme.py set dark
    elif [[ "$mode_flag" == "light" ]]; then
        gsettings set org.gnome.desktop.interface color-scheme 'prefer-light'
        python3 ~/.config/hypr/scripts/gtk-theme.py set light
    fi

    if [ ! -d "$CACHE_DIR"/user/generated ]; then
        mkdir -p "$CACHE_DIR"/user/generated
    fi
}

post_process() {
    local screen_width="$1"
    local screen_height="$2"
    local wallpaper_path="$3"

    # Sincronizar con swww y caché para persistencia por estilo
    if [ -n "$wallpaper_path" ] && [ -f "$wallpaper_path" ]; then
        echo "$wallpaper_path" > "$HOME/.cache/current_wallpaper"
        local current_theme
        current_theme="$(python3 /home/sasel/.config/hypr/scripts/bwm-theme-manager.py get 2>/dev/null || echo "default")"
        echo "$wallpaper_path" > "$HOME/.cache/current_wallpaper_${current_theme}"
        if command -v jq >/dev/null 2>&1; then
            local profile="$HOME/.config/illogical-impulse/config-${current_theme}.json"
            if [ -f "$profile" ]; then
                jq --arg path "$wallpaper_path" '.background.wallpaperPath = $path' "$profile" > "$profile.tmp" && mv "$profile.tmp" "$profile"
            fi
        fi
        if [ "$current_theme" == "retro" ]; then
            python3 /home/sasel/.config/hypr/scripts/bwm-theme-manager.py apply-wallpaper-colors "${still_path:-$wallpaper_path}" 2>/dev/null || true
        fi
        # swww cambió de nombre a awww (mismo uso): vale cualquiera de los dos
        local wall_bin
        wall_bin="$(command -v swww || command -v awww || true)"
        if [ -n "$wall_bin" ] && pgrep -x "$(basename "$wall_bin")-daemon" >/dev/null 2>&1; then
            # Background.qml de end-4 pinta el fondo encima: swww sólo queda debajo, sin animación
            # A video shows its first frame under mpvpaper
            "$wall_bin" img "${still_path:-$wallpaper_path}" --transition-type none 2>/dev/null || true
        fi
        # Plymouth/SDDM siguen los colores, igual que con set-wallpaper.sh
        python3 /home/sasel/.config/hypr/scripts/bwm_boot.py render >/dev/null 2>&1 &
    fi

    handle_kde_material_you_colors &
    "$SCRIPT_DIR/code/material-code-set-color.sh" &
}

check_and_prompt_upscale() {
    local img="$1"
    min_width_desired="$(hyprctl monitors -j | jq '([.[].width] | max)' | xargs)" # max monitor width
    min_height_desired="$(hyprctl monitors -j | jq '([.[].height] | max)' | xargs)" # max monitor height

    if command -v identify &>/dev/null && [ -f "$img" ]; then
        local img_width img_height
        if is_video "$img"; then # Not check resolution for videos, just let em pass
            img_width=$min_width_desired
            img_height=$min_height_desired
        else
            img_width=$(identify -format "%w" "$img" 2>/dev/null)
            img_height=$(identify -format "%h" "$img" 2>/dev/null)
        fi
        if [[ "$img_width" -lt "$min_width_desired" || "$img_height" -lt "$min_height_desired" ]]; then
            action=$(notify-send "Upscale?" \
                "Image resolution (${img_width}x${img_height}) is lower than screen resolution (${min_width_desired}x${min_height_desired})" \
                -A "open_upscayl=Open Upscayl"\
                -a "Wallpaper switcher")
            if [[ "$action" == "open_upscayl" ]]; then
                if command -v upscayl &>/dev/null; then
                    nohup upscayl > /dev/null 2>&1 &
                else
                    action2=$(notify-send \
                        -a "Wallpaper switcher" \
                        -c "im.error" \
                        -A "install_upscayl=Install Upscayl (Arch)" \
                        "Install Upscayl?" \
                        "yay -S upscayl-bin")
                    if [[ "$action2" == "install_upscayl" ]]; then
                        kitty -1 yay -S upscayl-bin
                        if command -v upscayl &>/dev/null; then
                            nohup upscayl > /dev/null 2>&1 &
                        fi
                    fi
                fi
            fi
        fi
    fi
}

CUSTOM_DIR="$XDG_CONFIG_HOME/hypr/custom"
RESTORE_SCRIPT_DIR="$CUSTOM_DIR/scripts"
RESTORE_SCRIPT="$RESTORE_SCRIPT_DIR/__restore_video_wallpaper.sh"
THUMBNAIL_DIR="$RESTORE_SCRIPT_DIR/mpvpaper_thumbnails"
VIDEO_OPTS="no-audio loop hwdec=auto scale=bilinear interpolation=no video-sync=display-resample panscan=1.0 video-scale-x=1.0 video-scale-y=1.0 video-align-x=0.5 video-align-y=0.5 load-scripts=no"

is_video() {
    local extension="${1##*.}"
    [[ "$extension" == "mp4" || "$extension" == "webm" || "$extension" == "mkv" || "$extension" == "avi" || "$extension" == "mov" ]] && return 0 || return 1
}

# BWM: the video engine of each skin (mpvpaper here, with end-4's options) is in
# bwm-video-wallpaper, shared with set-wallpaper.sh and the login restore in autostart.sh
BWM_VIDEO_WALLPAPER="$XDG_CONFIG_HOME/hypr/scripts/bwm-video-wallpaper"

kill_existing_mpvpaper() {
    "$BWM_VIDEO_WALLPAPER" stop || true
}

create_restore_script() {
    local video_path=$1
    cat > "$RESTORE_SCRIPT.tmp" << EOF
#!/bin/bash
# Generated by switchwall.sh - Don't modify it by yourself.
# Time: $(date)

pkill -f -9 mpvpaper

for monitor in \$(hyprctl monitors -j | jq -r '.[] | .name'); do
    mpvpaper -o "$VIDEO_OPTS" "\$monitor" "$video_path" &
    sleep 0.1
done
EOF
    mv "$RESTORE_SCRIPT.tmp" "$RESTORE_SCRIPT"
    chmod +x "$RESTORE_SCRIPT"
}

remove_restore() {
    cat > "$RESTORE_SCRIPT.tmp" << EOF
#!/bin/bash
# The content of this script will be generated by switchwall.sh - Don't modify it by yourself.
EOF
    mv "$RESTORE_SCRIPT.tmp" "$RESTORE_SCRIPT"
}

set_wallpaper_path() {
    local path="$1"
    if [ -f "$SHELL_CONFIG_FILE" ]; then
        jq --arg path "$path" '.background.wallpaperPath = $path' "$SHELL_CONFIG_FILE" > "$SHELL_CONFIG_FILE.tmp" && mv "$SHELL_CONFIG_FILE.tmp" "$SHELL_CONFIG_FILE"
    fi
}

set_thumbnail_path() {
    local path="$1"
    if [ -f "$SHELL_CONFIG_FILE" ]; then
        jq --arg path "$path" '.background.thumbnailPath = $path' "$SHELL_CONFIG_FILE" > "$SHELL_CONFIG_FILE.tmp" && mv "$SHELL_CONFIG_FILE.tmp" "$SHELL_CONFIG_FILE"
    fi
}

categorize_wallpaper() {
    img_cat=$("$SCRIPT_DIR/../ai/gemini-categorize-wallpaper.sh" "$1")
    # notify-send "Wallpaper category" "$img_cat"
    echo "$img_cat" > "$STATE_DIR/user/generated/wallpaper/category.txt"
}

switch() {
    imgpath="$1"
    mode_flag="$2"
    type_flag="$3"
    color_flag="$4"
    color="$5"

    # Start Gemini auto-categorization if enabled
    aiStylingEnabled=$(jq -r '.background.widgets.clock.cookie.aiStyling' "$SHELL_CONFIG_FILE")
    if [[ "$aiStylingEnabled" == "true" && "$colors_only" != "1" ]]; then
        categorize_wallpaper "$imgpath" &
    fi

    if [[ "$colors_only" != "1" ]]; then
        read scale screenx screeny screensizey < <(hyprctl monitors -j | jq '.[] | select(.focused) | .scale, .x, .y, .height' | xargs)
        cursorposx=$(hyprctl cursorpos -j | jq '.x' 2>/dev/null) || cursorposx=960
        cursorposx=$(bc <<< "scale=0; ($cursorposx - $screenx) * $scale / 1")
        cursorposy=$(hyprctl cursorpos -j | jq '.y' 2>/dev/null) || cursorposy=540
        cursorposy=$(bc <<< "scale=0; ($cursorposy - $screeny) * $scale / 1")
        cursorposy_inverted=$((screensizey - cursorposy))
    fi

    matugen_args=(--source-color-index 0)

    if [[ "$color_flag" == "1" ]]; then
        matugen_args+=(color hex "$color")
        generate_colors_material_args=(--color "$color")
    elif [[ "$colors_only" == "1" ]]; then
        matugen_args+=(image "$imgpath")
        generate_colors_material_args=(--path "$imgpath")
    else
        if [[ -z "$imgpath" ]]; then
            echo 'Aborted'
            exit 0
        fi

        check_and_prompt_upscale "$imgpath" &
        kill_existing_mpvpaper

        if is_video "$imgpath"; then
            # BWM: without mpvpaper bwm-video-wallpaper says which package to install and the
            # first frame stays as the wallpaper; only ffmpeg is needed to go on
            missing_deps=()
            if ! command -v ffmpeg &> /dev/null; then
                missing_deps+=("ffmpeg")
            fi
            if [ ${#missing_deps[@]} -gt 0 ]; then
                echo "Missing deps: ${missing_deps[*]}"
                echo "Arch: sudo pacman -S ${missing_deps[*]}"
                action=$(notify-send \
                    -a "Wallpaper switcher" \
                    -c "im.error" \
                    -A "install_arch=Install (Arch)" \
                    "Can't switch to video wallpaper" \
                    "Missing dependencies: ${missing_deps[*]}")
                if [[ "$action" == "install_arch" ]]; then
                    kitty -1 sudo pacman -S "${missing_deps[*]}"
                    if command -v mpvpaper &>/dev/null && command -v ffmpeg &>/dev/null; then
                        notify-send 'Wallpaper switcher' 'Alright, try again!' -a "Wallpaper switcher"
                    fi
                fi
                exit 0
            fi

            # Set wallpaper path
            set_wallpaper_path "$imgpath"

            # Set video wallpaper
            local video_path="$imgpath"
            "$BWM_VIDEO_WALLPAPER" play "$video_path" || true

            # Extract first frame for color generation
            # BWM: cached by bwm-video-wallpaper (not in ~/.config/hypr, which is the repo)
            thumbnail="$("$BWM_VIDEO_WALLPAPER" poster "$imgpath" || true)"

            # Set thumbnail path
            set_thumbnail_path "$thumbnail"

            if [ -f "$thumbnail" ]; then
                matugen_args+=(image "$thumbnail")
                generate_colors_material_args=(--path "$thumbnail")
                still_path="$thumbnail"
            else
                echo "Cannot create image to colorgen"
                exit 1
            fi
        else
            matugen_args+=(image "$imgpath")
            generate_colors_material_args=(--path "$imgpath")
            # Update wallpaper path in config
            set_wallpaper_path "$imgpath"
            still_path="$imgpath"
        fi
    fi

    # Determine mode if not set
    if [[ -z "$mode_flag" ]]; then
        current_mode=$(gsettings get org.gnome.desktop.interface color-scheme 2>/dev/null | tr -d "'")
        if [[ "$current_mode" == "prefer-dark" ]]; then
            mode_flag="dark"
        else
            mode_flag="light"
        fi
    fi

    # enforce dark mode for terminal
    if [[ -n "$mode_flag" ]]; then
        matugen_args+=(--mode "$mode_flag")
        if [[ $(jq -r '.appearance.wallpaperTheming.terminalGenerationProps.forceDarkMode' "$SHELL_CONFIG_FILE") == "true" ]]; then
            generate_colors_material_args+=(--mode "dark")
        else
            generate_colors_material_args+=(--mode "$mode_flag")
        fi
    fi
    [[ -n "$type_flag" ]] && matugen_args+=(--type "$type_flag") && generate_colors_material_args+=(--scheme "$type_flag")
    generate_colors_material_args+=(--termscheme "$terminalscheme" --blend_bg_fg)
    generate_colors_material_args+=(--cache "$STATE_DIR/user/generated/color.txt")

    pre_process "$mode_flag"

    # BWM: shell, apps and terminal theming are always on (end-4's enableAppsAndShell was removed)

    # Set harmony and related properties (single jq call)
    if [ -f "$SHELL_CONFIG_FILE" ]; then
        IFS=$'\t' read -r harmony harmonize_threshold term_fg_boost < <(
            jq -r '[
                (.appearance.wallpaperTheming.terminalGenerationProps.harmony // ""),
                (.appearance.wallpaperTheming.terminalGenerationProps.harmonizeThreshold // ""),
                (.appearance.wallpaperTheming.terminalGenerationProps.termFgBoost // "")
            ] | @tsv' "$SHELL_CONFIG_FILE" 2>/dev/null || true
        )
        [[ "$harmony" != "null" && -n "$harmony" ]] && generate_colors_material_args+=(--harmony "$harmony")
        [[ "$harmonize_threshold" != "null" && -n "$harmonize_threshold" ]] && generate_colors_material_args+=(--harmonize_threshold "$harmonize_threshold")
        [[ "$term_fg_boost" != "null" && -n "$term_fg_boost" ]] && generate_colors_material_args+=(--term_fg_boost "$term_fg_boost")
    fi

    # Fast path: reuse cached Matugen + material_colors outputs when wallpaper, settings and templates match.
    mkdir -p "$STATE_DIR/user/generated"
    local cache_script="$XDG_CONFIG_HOME/hypr/skins/default/scripts/palette-cache.py"
    local cache_args=(
        --mode "${mode_flag:-dark}"
        --scheme "${type_flag:-}"
        --harmony "${harmony:-}"
        --threshold "${harmonize_threshold:-}"
        --boost "${term_fg_boost:-}"
    )
    if [[ -n "$color" ]]; then
        cache_args+=(--color "$color")
    elif [[ -n "${thumbnail:-}" && -f "${thumbnail:-}" ]]; then
        cache_args+=(--image "$thumbnail")
    elif [[ -n "$imgpath" ]]; then
        cache_args+=(--image "$imgpath")
    fi

    if [[ -f "$cache_script" ]] && python3 "$cache_script" restore "${cache_args[@]}" 2>/dev/null; then
        "$SCRIPT_DIR"/applycolor.sh
    else
        # Run matugen and generate_colors_material in parallel (independent outputs); keep failures visible.
        local matugen_pid gen_pid matugen_rc=0 gen_rc=0
        python3 "$XDG_CONFIG_HOME/hypr/skins/default/scripts/matugen-fast.py" "${matugen_args[@]}" &
        matugen_pid=$!
        bash "$COLORS_PYTHON" "$SCRIPT_DIR/generate_colors_material.py" "${generate_colors_material_args[@]}" \
            > "$STATE_DIR"/user/generated/material_colors.scss &
        gen_pid=$!
        wait "$matugen_pid" || matugen_rc=$?
        wait "$gen_pid" || gen_rc=$?
        if [[ "$matugen_rc" -ne 0 || "$gen_rc" -ne 0 ]]; then
            return 1
        fi
        if [[ -f "$cache_script" ]]; then
            python3 "$cache_script" save "${cache_args[@]}" >/dev/null 2>&1 &
        fi
        "$SCRIPT_DIR"/applycolor.sh
    fi

    # set-wallpaper.sh already handles the background, profiles and BWM app hooks.
    if [[ "$colors_only" == "1" ]]; then
        # Qt apps, as end-4's post_process does
        handle_kde_material_you_colors &
        return 0
    fi

    # Pass screen width, height, and wallpaper path to post_process
    max_width_desired="$(hyprctl monitors -j | jq '([.[].width] | min)' | xargs)"
    max_height_desired="$(hyprctl monitors -j | jq '([.[].height] | min)' | xargs)"
    post_process "$max_width_desired" "$max_height_desired" "$imgpath"
}

main() {
    imgpath=""
    mode_flag=""
    type_flag=""
    color_flag=""
    color=""
    noswitch_flag=""
    colors_only=""

    get_type_from_config() {
        jq -r '.appearance.palette.type' "$SHELL_CONFIG_FILE" 2>/dev/null || echo "auto"
    }
    get_accent_color_from_config() {
        jq -r '.appearance.palette.accentColor' "$SHELL_CONFIG_FILE" 2>/dev/null || echo ""
    }
    set_accent_color() {
        local color="$1"
        jq --arg color "$color" '.appearance.palette.accentColor = $color' "$SHELL_CONFIG_FILE" > "$SHELL_CONFIG_FILE.tmp" && mv "$SHELL_CONFIG_FILE.tmp" "$SHELL_CONFIG_FILE"
    }

    detect_scheme_type_from_image() {
        local img="$1"
        bash "$COLORS_PYTHON" "$SCRIPT_DIR/scheme_for_image.py" "$img" | tr -d '\n'
    }

    while [[ $# -gt 0 ]]; do
        case "$1" in
            --colors-only)
                colors_only="1"
                shift
                ;;
            --mode)
                mode_flag="$2"
                shift 2
                ;;
            --type)
                type_flag="$2"
                shift 2
                ;;
            --color)
                if [[ "$2" =~ ^#?[A-Fa-f0-9]{6}$ ]]; then
                    set_accent_color "$2"
                    shift 2
                elif [[ "$2" == "clear" ]]; then
                    set_accent_color ""
                    shift 2
                else
                    set_accent_color $(hyprpicker --no-fancy)
                    shift
                fi
                ;;
            --image)
                imgpath="$2"
                shift 2
                ;;
            --noswitch)
                noswitch_flag="1"
                imgpath=$(jq -r '.background.wallpaperPath' "$SHELL_CONFIG_FILE" 2>/dev/null || echo "")
                shift
                ;;
            *)
                if [[ -z "$imgpath" ]]; then
                    imgpath="$1"
                fi
                shift
                ;;
        esac
    done

    # If accentColor is set in config, use it
    config_color="$(get_accent_color_from_config)"
    if [[ "$config_color" =~ ^#?[A-Fa-f0-9]{6}$ ]]; then
        color_flag="1"
        color="$config_color"
    fi

    # If type_flag is not set, get it from config
    if [[ -z "$type_flag" ]]; then
        type_flag="$(get_type_from_config)"
    fi

    # Validate type_flag (allow 'auto' as well)
    allowed_types=(scheme-content scheme-expressive scheme-fidelity scheme-fruit-salad scheme-monochrome scheme-neutral scheme-rainbow scheme-tonal-spot auto)
    valid_type=0
    for t in "${allowed_types[@]}"; do
        if [[ "$type_flag" == "$t" ]]; then
            valid_type=1
            break
        fi
    done
    if [[ $valid_type -eq 0 ]]; then
        echo "[switchwall.sh] Warning: Invalid type '$type_flag', defaulting to 'auto'" >&2
        type_flag="auto"
    fi

    # Only prompt for wallpaper if not using --color and not using --noswitch and no imgpath set
    if [[ -z "$imgpath" && -z "$color_flag" && -z "$noswitch_flag" ]]; then
        # BWM: sólo cuenta ~/Pictures/Wallpapers (kdialog no se puede bloquear a una carpeta:
        # arranca ahí y se descarta lo elegido fuera de ella)
        wallpapers_dir="$(xdg-user-dir PICTURES)/Wallpapers"
        mkdir -p "$wallpapers_dir"
        imgpath="$(kdialog --getopenfilename "$wallpapers_dir/" --title 'Choose wallpaper')"
        if [[ -n "$imgpath" ]]; then
            case "$(realpath -m -- "$imgpath")" in
                "$(realpath -m -- "$wallpapers_dir")"/*) ;;
                *)
                    notify-send "Wallpaper" "Sólo se admiten fondos de $wallpapers_dir" -a "Shell" 2>/dev/null || true
                    imgpath=""
                    ;;
            esac
        fi
    fi

    if [[ -n "$imgpath" && -z "$noswitch_flag" ]]; then
        set_accent_color ""
        color_flag=""
        color=""
    fi

    # If type_flag is 'auto', detect scheme type from image (after imgpath is set)
    if [[ "$type_flag" == "auto" ]]; then
        if [[ -n "$imgpath" && -f "$imgpath" ]]; then
            detected_type="$(detect_scheme_type_from_image "$imgpath")"
            # Only use detected_type if it's valid
            valid_detected=0
            for t in "${allowed_types[@]}"; do
                if [[ "$detected_type" == "$t" && "$detected_type" != "auto" ]]; then
                    valid_detected=1
                    break
                fi
            done
            if [[ $valid_detected -eq 1 ]]; then
                type_flag="$detected_type"
            else
                echo "[switchwall] Warning: Could not auto-detect a valid scheme, defaulting to 'scheme-tonal-spot'" >&2
                type_flag="scheme-tonal-spot"
            fi
        else
            echo "[switchwall] Warning: No image to auto-detect scheme from, defaulting to 'scheme-tonal-spot'" >&2
            type_flag="scheme-tonal-spot"
        fi
    fi

    # If mode_flag is dark or light, try to find a variant with that mode suffix
    if [[ "$mode_flag" == "dark" || "$mode_flag" == "light" ]]; then
        # Get directory, filename without extension, and extension
        local imgdir="$(dirname "$imgpath")"
        local imgbase="$(basename "$imgpath")"
        local imgname="${imgbase%.*}"
        local imgext="${imgbase##*.}"

        # Strip existing -dark or -light suffix
        local stripped_name="${imgname%-dark}"
        stripped_name="${stripped_name%-light}"

        # Construct the new path with the requested mode suffix
        local new_imgpath="${imgdir}/${stripped_name}-${mode_flag}.${imgext}"
        local new_stripped_imgpath="${imgdir}/${stripped_name}.${imgext}"

        # If the variant exists, use it
        if [[ -f "$new_imgpath" ]]; then
            imgpath="$new_imgpath"
        elif [[ -f "$new_stripped_imgpath" ]]; then
            imgpath="$new_stripped_imgpath"
        fi
    fi

    switch "$imgpath" "$mode_flag" "$type_flag" "$color_flag" "$color"
}

main "$@"
