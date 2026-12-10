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

# ---- the host (Phase 3) ------------------------------------------------------
file(GLOB HOST_SOURCES CONFIGURE_DEPENDS "${CMAKE_SOURCE_DIR}/src/host/*.c")
if(NOT HOST_SOURCES)
  message(STATUS "no host yet (src/host): building the lifted C only")
  add_custom_target(cncr_lift_check ALL DEPENDS cncr_gen)
  return()
endif()
message(FATAL_ERROR "src/host has sources but this file does not build them yet (Phase 3)")
