.pragma library

function toColor(value) {
    if (value && value.r !== undefined && value.g !== undefined && value.b !== undefined)
        return value;
    return Qt.color(String(value || "#000000"));
}

function ink(value) {
    const color = toColor(value);
    function linear(v) { return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }
    const luminance = 0.2126 * linear(color.r) + 0.7152 * linear(color.g) + 0.0722 * linear(color.b);
    return luminance > 0.179 ? "#000000" : "#ffffff";
}

function mix(first, second, amount) {
    const a = toColor(first);
    const b = toColor(second);
    return Qt.rgba(a.r * (1 - amount) + b.r * amount,
                   a.g * (1 - amount) + b.g * amount,
                   a.b * (1 - amount) + b.b * amount, 1);
}
