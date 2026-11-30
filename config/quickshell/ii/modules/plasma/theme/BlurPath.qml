// Compatibility property used by the themed OSD/switcher adapters. KSvg now
// selects the native variants and fallback itself, using the shared ImageSet
// synchronized by NativeThemeEffects; never assemble translucent/ paths here.
import QtQuick

QtObject {
    required property string path
    readonly property string resolved: path
}
