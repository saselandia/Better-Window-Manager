-- Auxiliar Qt de Breeze: recarga el tema Kvantum en las apps que lo están usando.
-- Los plugins genéricos y las rutas que ya tuviera el usuario se conservan.
return function(original)
    local data = os.getenv("XDG_DATA_HOME") or os.getenv("HOME") .. "/.local/share"
    local root = data .. "/bwm/plugins"
    local file = io.open(root .. "/generic/libbwmstylesync.so", "r")
    if not file then return original end
    file:close()
    local function append(value, addition, separator)
        for part in value:gmatch("[^" .. separator .. "]+") do
            if part == addition then return value end
        end
        return value == "" and addition or value .. separator .. addition
    end
    return {
        QT_PLUGIN_PATH = append(original.QT_PLUGIN_PATH, root, ":"),
        QT_QPA_GENERIC_PLUGINS = append(original.QT_QPA_GENERIC_PLUGINS, "bwmstylesync", ","),
    }
end
