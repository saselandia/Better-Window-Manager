cmake_minimum_required(VERSION 3.25)
project(bwm-screenshot VERSION 0.1 LANGUAGES C CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_AUTOMOC ON)

find_package(Qt6 REQUIRED COMPONENTS Widgets DBus Network WaylandClient)
find_package(LayerShellQt 6.7.5 REQUIRED)
find_package(PkgConfig REQUIRED)
pkg_check_modules(WAYLAND_CLIENT REQUIRED IMPORTED_TARGET wayland-client)
pkg_get_variable(WAYLAND_PROTOCOLS_DIR wayland-protocols pkgdatadir)
pkg_get_variable(HYPRLAND_PROTOCOLS_DIR hyprland-protocols pkgdatadir)
find_program(WAYLAND_SCANNER wayland-scanner REQUIRED)

foreach(XML_CHECK
    "${WAYLAND_PROTOCOLS_DIR}/staging/ext-foreign-toplevel-list/ext-foreign-toplevel-list-v1.xml"
    "${WAYLAND_PROTOCOLS_DIR}/staging/ext-image-capture-source/ext-image-capture-source-v1.xml"
    "${WAYLAND_PROTOCOLS_DIR}/staging/ext-image-copy-capture/ext-image-copy-capture-v1.xml"
    "${HYPRLAND_PROTOCOLS_DIR}/protocols/hyprland-toplevel-mapping-v1.xml")
    if(NOT EXISTS "${XML_CHECK}")
        message(FATAL_ERROR "Missing required Wayland protocol XML: ${XML_CHECK}")
    endif()
endforeach()

add_library(bwm-screenshot-protocols STATIC)
foreach(PROTOCOL foreign mapping source copy wlr)
    if(PROTOCOL STREQUAL "foreign")
        set(XML "${WAYLAND_PROTOCOLS_DIR}/staging/ext-foreign-toplevel-list/ext-foreign-toplevel-list-v1.xml")
    elseif(PROTOCOL STREQUAL "mapping")
        set(XML "${HYPRLAND_PROTOCOLS_DIR}/protocols/hyprland-toplevel-mapping-v1.xml")
    elseif(PROTOCOL STREQUAL "source")
        set(XML "${WAYLAND_PROTOCOLS_DIR}/staging/ext-image-capture-source/ext-image-capture-source-v1.xml")
    elseif(PROTOCOL STREQUAL "copy")
        set(XML "${WAYLAND_PROTOCOLS_DIR}/staging/ext-image-copy-capture/ext-image-copy-capture-v1.xml")
    else()
        set(XML "${CMAKE_CURRENT_SOURCE_DIR}/../bwm-plasma-host/protocols/wlr-foreign-toplevel-management-unstable-v1.xml")
    endif()
    add_custom_command(OUTPUT bwm-ss-${PROTOCOL}-client.h bwm-ss-${PROTOCOL}-protocol.c
        COMMAND ${WAYLAND_SCANNER} client-header ${XML} bwm-ss-${PROTOCOL}-client.h
        COMMAND ${WAYLAND_SCANNER} private-code ${XML} bwm-ss-${PROTOCOL}-protocol.c
        DEPENDS ${XML} VERBATIM)
    target_sources(bwm-screenshot-protocols PRIVATE
        ${CMAKE_CURRENT_BINARY_DIR}/bwm-ss-${PROTOCOL}-protocol.c
        ${CMAKE_CURRENT_BINARY_DIR}/bwm-ss-${PROTOCOL}-client.h)
endforeach()
target_link_libraries(bwm-screenshot-protocols PUBLIC PkgConfig::WAYLAND_CLIENT)
target_include_directories(bwm-screenshot-protocols PUBLIC ${CMAKE_CURRENT_BINARY_DIR})

add_library(bwm-screenshot-math STATIC capture_math.cpp)
target_link_libraries(bwm-screenshot-math PUBLIC Qt6::Gui)

add_executable(bwm-screenshot
    main.cpp
    hyprland_state.cpp
    wayland_capture.cpp
    interactive_picker.cpp
    screenshot_service.cpp
)
target_include_directories(bwm-screenshot PRIVATE ${CMAKE_CURRENT_BINARY_DIR})
target_link_libraries(bwm-screenshot PRIVATE
    bwm-screenshot-math
    bwm-screenshot-protocols
    Qt6::Widgets
    Qt6::DBus
    Qt6::Network
    Qt6::WaylandClient
    LayerShellQt::Interface
    PkgConfig::WAYLAND_CLIENT
)

include(CTest)
if(BUILD_TESTING)
    find_package(Qt6 REQUIRED COMPONENTS Test)
    add_executable(test-capture-math test_capture_math.cpp)
    target_link_libraries(test-capture-math PRIVATE bwm-screenshot-math Qt6::Test)
    add_test(NAME capture-math COMMAND test-capture-math)
endif()
