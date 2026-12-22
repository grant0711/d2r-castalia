cmake_minimum_required(VERSION 3.25)
project(castalia VERSION 1.1.3 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

include(FetchContent)
set(D2RLPLUGIN_BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
set(D2RLPLUGIN_BUILD_TESTS OFF CACHE BOOL "" FORCE)

FetchContent_Declare(
  D2RLPluginSDK
  GIT_REPOSITORY https://github.com/D2RLoader/PluginSDK.git
  # Pin to PluginSDK 0.6.0 / ABI 5 (D2RLoader 1.4.2-beta+)
  GIT_TAG        0b8f35a75278d2c83b499c06bb6641fd69c3e8b5
)
FetchContent_MakeAvailable(D2RLPluginSDK)

add_library(castalia SHARED
  src/castalia_plugin.cpp
  src/autohost_module.cpp
  src/server_module.cpp
  src/inventory_sorter.cpp
  src/castalia.rc
)

target_link_libraries(castalia PRIVATE D2RLPlugin::D2RLPlugin)

set_target_properties(castalia PROPERTIES
  OUTPUT_NAME "castalia"
)

if(MSVC)
  target_compile_options(castalia PRIVATE /W3 /permissive- /EHsc)
endif()
