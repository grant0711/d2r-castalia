cmake_minimum_required(VERSION 3.25)
project(castalia-expedition VERSION 0.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

include(FetchContent)
set(D2RLPLUGIN_BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
set(D2RLPLUGIN_BUILD_TESTS OFF CACHE BOOL "" FORCE)

FetchContent_Declare(
  D2RLPluginSDK
  GIT_REPOSITORY https://github.com/D2RLoader/PluginSDK.git
  # Pin to final ABI 4 commit (upstream master bumped to ABI 5 in 720d237e1a)
  GIT_TAG        1f417b4229fbf31448a4dc9cd4bcf028db82c3ce
)
FetchContent_MakeAvailable(D2RLPluginSDK)

add_library(castalia-expedition SHARED
  src/castalia_expedition.cpp
  src/castalia_expedition.rc
)

target_link_libraries(castalia-expedition PRIVATE D2RLPlugin::D2RLPlugin)

set_target_properties(castalia-expedition PROPERTIES
  OUTPUT_NAME "castalia-expedition"
)

if(MSVC)
  target_compile_options(castalia-expedition PRIVATE /W3 /permissive- /EHsc)
endif()
