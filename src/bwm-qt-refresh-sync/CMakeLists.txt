cmake_minimum_required(VERSION 3.22)
project(bwm-qt-refresh-sync LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_AUTOMOC ON)

find_package(Qt6 REQUIRED COMPONENTS Core CorePrivate Gui)

qt_add_plugin(bwmrefreshsync SHARED
    CLASS_NAME BwmRefreshSyncPlugin
    PLUGIN_TYPE generic
)
target_sources(bwmrefreshsync PRIVATE refreshsync.cpp refreshsync.json)
set_target_properties(bwmrefreshsync PROPERTIES
    LIBRARY_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/plugins/generic"
)
target_link_libraries(bwmrefreshsync PRIVATE Qt6::Core Qt6::CorePrivate Qt6::Gui)

install(TARGETS bwmrefreshsync LIBRARY DESTINATION plugins/generic)

include(CTest)
if(BUILD_TESTING)
    find_package(Qt6 REQUIRED COMPONENTS Test GuiPrivate)
    add_executable(test-refreshsync test-refreshsync.cpp)
    target_link_libraries(test-refreshsync PRIVATE Qt6::Core Qt6::CorePrivate Qt6::Gui Qt6::GuiPrivate Qt6::Test)
    add_test(NAME refreshsync-recalibration COMMAND test-refreshsync)
    set_tests_properties(refreshsync-recalibration PROPERTIES
        ENVIRONMENT "QT_QPA_PLATFORM=offscreen;QT_PLUGIN_PATH=${CMAKE_BINARY_DIR}/plugins;QT_QPA_GENERIC_PLUGINS=bwmrefreshsync"
    )
endif()
