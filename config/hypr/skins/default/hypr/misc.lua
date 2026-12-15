-- Opciones propias de la skin default (end-4) cargadas al final de modules/appearance.lua.
-- Aplica la transparencia de ventanas configurada en Ajustes → Interfaz (appearance.windowOpacity).

local function clamp(value, lo, hi)
    if value < lo then return lo end
    if value > hi then return hi end
    return value
end

local function read_window_opacity()
    local home = os.getenv("HOME")
    if not home then return nil end
    local cfg = io.open(home .. "/.config/illogical-impulse/config.json", "r")
    if not cfg then return nil end
    local text = cfg:read("*a")
    cfg:close()
    if not text then return nil end

    local block = text:match('"windowOpacity"%s*:%s*(%b{})')
    if not block then return nil end
    if not block:match('"enable"%s*:%s*true') then return nil end

    local active = tonumber(block:match('"active"%s*:%s*([%d%.]+)')) or 0.94
    local inactive = tonumber(block:match('"inactive"%s*:%s*([%d%.]+)')) or 0.85
    return clamp(active, 0.50, 1.00), clamp(inactive, 0.40, 1.00)
end

local active_opacity, inactive_opacity = read_window_opacity()
if active_opacity and inactive_opacity then
    hl.config({
        decoration = {
            active_opacity   = active_opacity,
            inactive_opacity = inactive_opacity,
        },
    })
end
