# =============================================================================
# Command & Conquer: Renegade - static recompilation
#
#   .venv/bin/python -I tools/gen/analyse.py GAME work/analysis   # the lift's inputs
#   .venv/bin/python -I run_lift.py                               # -> work/gen/
#   cmake -S . -B build-macos -G Ninja && cmake --build build-macos
#
# The lifted C of the modules (tools/gen/modules.py) compiles to cncr_gen.
# With the host (src/host, Phase 3 of docs/PLAN.md) and pcrecomp's
# runtime/win32hle it makes `cncr`, the program. Until there is a host, the
# build compiles the lifted C only: a check of the lift.
# =============================================================================
cmake_minimum_required(VERSION 3.20)
project(cncr C)

if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE RelWithDebInfo)
endif()
if(NOT (APPLE OR CMAKE_SYSTEM_NAME STREQUAL "Linux"))
  message(FATAL_ERROR "macOS first, Linux next")
endif()
if(NOT CMAKE_SIZEOF_VOID_P EQUAL 8)
  message(FATAL_ERROR "a 64-bit host: the guest's 4 GB is one block of its memory (based)")
endif()

# pcrecomp: PCRECOMP, else work/pcrecomp (app/pcrecomp.lock's commit), else
# ../pcrecomp beside this repository.
if(EXISTS "${CMAKE_SOURCE_DIR}/work/pcrecomp/runtime/recomp32/recomp_types.h")
  set(_PCRECOMP_DEFAULT "${CMAKE_SOURCE_DIR}/work/pcrecomp")
else()
  set(_PCRECOMP_DEFAULT "${CMAKE_SOURCE_DIR}/../pcrecomp")
endif()
set(PCRECOMP "${_PCRECOMP_DEFAULT}" CACHE PATH "pcrecomp checkout")
set(GEN_DIR "${CMAKE_SOURCE_DIR}/work/gen" CACHE PATH "the lifted C (run_lift.py --out)")
file(GLOB GEN_SOURCES CONFIGURE_DEPENDS "${GEN_DIR}/*.c")
if(NOT GEN_SOURCES)
  message(FATAL_ERROR "${GEN_DIR} is empty -- run run_lift.py first")
endif()
if(NOT EXISTS "${PCRECOMP}/runtime/recomp32/recomp_types.h")
  message(FATAL_ERROR "no pcrecomp at ${PCRECOMP}: pass -DPCRECOMP=DIR")
endif()

# A fixed address for the guest's 4 GB lets the lifted code add a constant,
# not a global it reloads after every store (tpw-recomp's, stl-recomp's and
# jpog-recomp's choice: 16 TB up is free on a Mac, arm64 and x86-64).
if(APPLE)
  set(CNCR_MEM_BASE "0x100000000000ull" CACHE STRING "host address of the guest's 4 GB (empty: anywhere)")
else()
  set(CNCR_MEM_BASE "" CACHE STRING "host address of the guest's 4 GB (empty: anywhere)")
endif()

# The lifted code and the runtime agree on these (pcrecomp's recomp32), as
# stl-recomp and jpog-recomp build them: the x87 stack as a ring with a
# function's own pushes in locals, and indirect calls cached per call site and
# in one table (one thread at a time runs lifted code, under win32hle's
# machine lock).
set(CNCR_RECOMP_DEFS RECOMP_RETADDR=0u RECOMP_LOCAL_REGS RECOMP_X87_RING RECOMP_X87_LOCAL
    RECOMP_RESOLVE_CACHE=16384 RECOMP_ICALL_SITE_CACHE)

add_library(cncr_gen OBJECT ${GEN_SOURCES})
set_target_properties(cncr_gen PROPERTIES POSITION_INDEPENDENT_CODE ON)
target_include_directories(cncr_gen PRIVATE ${GEN_DIR} ${PCRECOMP}/runtime/win32hle ${PCRECOMP}/runtime/recomp32)
target_compile_definitions(cncr_gen PRIVATE ${CNCR_RECOMP_DEFS})
if(CNCR_MEM_BASE)
  target_compile_definitions(cncr_gen PRIVATE RECOMP_MEM_BASE=${CNCR_MEM_BASE})
endif()
set(GEN_OPT "-O2" CACHE STRING "optimisation for the generated C")
target_compile_options(cncr_gen PRIVATE ${GEN_OPT} -w -fno-strict-aliasing -fwrapv)

# ---- the host ---------------------------------------------------------------
# src/host on pcrecomp's runtime/win32hle: `cncr`, the program, and
# libcncr.dylib (.so), the same game for the app to load, entered at
# cncr_main. Until src/host exists, the build compiles the lifted C only.
file(GLOB HOST_SOURCES CONFIGURE_DEPENDS "${CMAKE_SOURCE_DIR}/src/host/*.c")
list(FILTER HOST_SOURCES EXCLUDE REGEX "/exe\\.c$")
if(NOT HOST_SOURCES)
  message(STATUS "no host yet (src/host): building the lifted C only")
  add_custom_target(cncr_lift_check ALL DEPENDS cncr_gen)
  return()
endif()
if(APPLE)
  enable_language(OBJC)
endif()

# SDL2 and SDL2_ttf from pkg-config (Homebrew / Linux), or as the frameworks
# the app carries: CNCR_SDL_FRAMEWORKS names their folder (jpog-recomp's).
set(CNCR_SDL_FRAMEWORKS "" CACHE PATH "a folder with SDL2.framework and SDL2_ttf.framework (empty: pkg-config)")
add_library(cncr_sdl INTERFACE)
if(CNCR_SDL_FRAMEWORKS)
  set(SDL_INCLUDE ${CMAKE_BINARY_DIR}/sdl-include)
  file(REMOVE_RECURSE ${SDL_INCLUDE})
  file(GLOB SDL_HEADERS ${CNCR_SDL_FRAMEWORKS}/SDL2.framework/Headers/*.h ${CNCR_SDL_FRAMEWORKS}/SDL2_ttf.framework/Headers/*.h)
  file(COPY ${SDL_HEADERS} DESTINATION ${SDL_INCLUDE}/SDL2)
  target_include_directories(cncr_sdl INTERFACE ${SDL_INCLUDE} ${SDL_INCLUDE}/SDL2)
  find_library(CNCR_SDL2 SDL2 PATHS ${CNCR_SDL_FRAMEWORKS} NO_DEFAULT_PATH REQUIRED)
  find_library(CNCR_SDL2_TTF SDL2_ttf PATHS ${CNCR_SDL_FRAMEWORKS} NO_DEFAULT_PATH REQUIRED)
  target_link_libraries(cncr_sdl INTERFACE ${CNCR_SDL2} ${CNCR_SDL2_TTF})
else()
  find_package(PkgConfig REQUIRED)
  pkg_check_modules(SDL2 REQUIRED IMPORTED_TARGET sdl2)
  pkg_check_modules(SDL2_TTF REQUIRED IMPORTED_TARGET SDL2_ttf)
  target_link_libraries(cncr_sdl INTERFACE PkgConfig::SDL2 PkgConfig::SDL2_TTF)
endif()

set(HLE ${PCRECOMP}/runtime/win32hle)
file(GLOB HLE_SOURCES CONFIGURE_DEPENDS "${HLE}/*.c")
list(FILTER HLE_SOURCES EXCLUDE REGEX "_selftest\\.c$")
add_library(cncr_obj OBJECT ${HOST_SOURCES} ${HLE_SOURCES})
set_target_properties(cncr_obj PROPERTIES POSITION_INDEPENDENT_CODE ON)
target_include_directories(cncr_obj PRIVATE src/host ${GEN_DIR} ${HLE} ${PCRECOMP}/runtime/recomp32)
target_compile_definitions(cncr_obj PRIVATE ${CNCR_RECOMP_DEFS})
if(CNCR_MEM_BASE)
  target_compile_definitions(cncr_obj PRIVATE RECOMP_MEM_BASE=${CNCR_MEM_BASE})
endif()
target_compile_options(cncr_obj PRIVATE -fno-strict-aliasing -fwrapv)
target_link_libraries(cncr_obj PUBLIC cncr_sdl pthread m)

# Movies: pcrecomp's bink.c decodes Bink through ffmpeg. CNCR_FFMPEG names a
# static build (include/, lib/), for the app; without it, pkg-config's when
# not building on the app's frameworks. With neither, the movies are skipped.
set(CNCR_FFMPEG "" CACHE PATH "a static ffmpeg: include/ and lib/ (empty: pkg-config's, if any)")
if(CNCR_FFMPEG)
  foreach(lib avformat avcodec swresample avutil)
    if(NOT EXISTS ${CNCR_FFMPEG}/lib/lib${lib}.a)
      message(FATAL_ERROR "CNCR_FFMPEG: no lib${lib}.a in ${CNCR_FFMPEG}/lib")
    endif()
    list(APPEND CNCR_FFMPEG_LIBS ${CNCR_FFMPEG}/lib/lib${lib}.a)
  endforeach()
  target_include_directories(cncr_obj SYSTEM PRIVATE ${CNCR_FFMPEG}/include)
  target_compile_definitions(cncr_obj PRIVATE HLE_WITH_FFMPEG)
  if(APPLE)
    target_link_libraries(cncr_obj PUBLIC ${CNCR_FFMPEG_LIBS} m
                          "-framework CoreFoundation" "-framework CoreVideo" "-framework CoreMedia")
  else()
    target_link_libraries(cncr_obj PUBLIC ${CNCR_FFMPEG_LIBS} m)
  endif()
  message(STATUS "movies: ffmpeg from ${CNCR_FFMPEG}")
elseif(NOT CNCR_SDL_FRAMEWORKS)
  find_package(PkgConfig REQUIRED)
  pkg_check_modules(FFMPEG IMPORTED_TARGET libavformat libavcodec libavutil libswresample)
  if(FFMPEG_FOUND)
    target_compile_definitions(cncr_obj PRIVATE HLE_WITH_FFMPEG)
    target_link_libraries(cncr_obj PUBLIC PkgConfig::FFMPEG)
    message(STATUS "movies: ffmpeg ${FFMPEG_libavcodec_VERSION}")
  else()
    message(STATUS "movies: no ffmpeg, so no pictures")
  endif()
endif()

# Direct3D 8: Metal on a Mac (src/host/d3d_metal.m), Vulkan on Linux.
if(APPLE)
  target_sources(cncr_obj PRIVATE ${HLE}/d3d_metal.m src/host/d3d_metal.m)
  set_source_files_properties(${HLE}/d3d_metal.m PROPERTIES COMPILE_OPTIONS "-fno-objc-arc")
  set_source_files_properties(src/host/d3d_metal.m PROPERTIES COMPILE_OPTIONS "-fobjc-arc")
  target_link_libraries(cncr_obj PUBLIC "-framework Metal" "-framework Foundation")
else()
  target_link_libraries(cncr_obj PUBLIC dl m pthread)
endif()

add_executable(cncr src/host/exe.c)
target_link_libraries(cncr PRIVATE cncr_obj cncr_gen)
if(CNCR_SDL_FRAMEWORKS)
  set_target_properties(cncr PROPERTIES BUILD_RPATH ${CNCR_SDL_FRAMEWORKS})
endif()

add_library(cncr_game SHARED)
set_target_properties(cncr_game PROPERTIES OUTPUT_NAME cncr)
target_link_libraries(cncr_game PRIVATE cncr_obj cncr_gen)
