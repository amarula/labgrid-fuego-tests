cmake_minimum_required(VERSION 3.10)
project(lwip_func_tests C)

if(NOT DEFINED LWIP_DIR)
  message(FATAL_ERROR "LWIP_DIR must point to the lwIP source tree")
endif()

set(LWIP_CONTRIB_DIR "${LWIP_DIR}/contrib")
set(LWIP_DEFINITIONS "")
set(LWIP_MBEDTLS_DEFINITIONS "")
set(LWIP_MBEDTLS_INCLUDE_DIRS "")
set(LWIP_MBEDTLS_LINK_LIBRARIES "")
set(LWIP_SANITIZER_LIBS "")
include("${LWIP_DIR}/contrib/ports/CMakeCommon.cmake")
set(LWIP_COMPILER_FLAGS -O2 -g -Wall)

set(LWIP_INCLUDE_DIRS
  "${CMAKE_CURRENT_SOURCE_DIR}"
  "${LWIP_DIR}/src/include"
  "${LWIP_CONTRIB_DIR}"
  "${LWIP_CONTRIB_DIR}/ports/unix/port/include"
)
include("${LWIP_DIR}/src/Filelists.cmake")
include("${LWIP_CONTRIB_DIR}/ports/unix/Filelists.cmake")

set(test_sources
  httpd_test.c
  tftpd_test.c
  mdns_test.c
  snmp_test.c
  sntp_test.c
)
foreach(source IN LISTS test_sources)
  get_filename_component(name "${source}" NAME_WE)
  add_executable(${name} "${CMAKE_CURRENT_SOURCE_DIR}/func_tests/${source}")
  target_include_directories(${name} PRIVATE ${LWIP_INCLUDE_DIRS})
  target_compile_options(${name} PRIVATE ${LWIP_COMPILER_FLAGS})
  target_link_libraries(${name} PRIVATE lwipcore lwipallapps lwipcontribportunix m pthread rt)
endforeach()
