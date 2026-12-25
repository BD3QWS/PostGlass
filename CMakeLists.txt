cmake_minimum_required(VERSION 3.23)
file(STRINGS "${CMAKE_CURRENT_SOURCE_DIR}/VERSION" POSTGLASS_VERSION LIMIT_COUNT 1)
string(STRIP "${POSTGLASS_VERSION}" POSTGLASS_VERSION)
project(PostalLabelStudio VERSION ${POSTGLASS_VERSION} LANGUAGES CXX RC)

# Single source of truth: generate manifest and version resource from root VERSION.
configure_file("${CMAKE_CURRENT_SOURCE_DIR}/resources/app.manifest.in"
    "${CMAKE_CURRENT_BINARY_DIR}/generated/app.manifest" @ONLY)
configure_file("${CMAKE_CURRENT_SOURCE_DIR}/resources/version.rc.in"
    "${CMAKE_CURRENT_BINARY_DIR}/generated/version.rc" @ONLY)

if(NOT WIN32)
    message(FATAL_ERROR "PostalLabelStudio targets Windows only.")
endif()

option(POSTAL_FORM_TESTS "Build the native form-engine regression checks" OFF)
if(POSTAL_FORM_TESTS)
    enable_testing()
    add_executable(PostalFormChecks tests/form_checks.cpp src/forms.cpp src/barcode.cpp src/original.cpp src/postmark.cpp
        third_party/tinyxml2/tinyxml2.cpp
        third_party/qrcodegen/qrcodegen.cpp)
    target_include_directories(PostalFormChecks PRIVATE src third_party/json third_party/qrcodegen
        third_party/nanosvg third_party/tinyxml2 "${PROJECT_BINARY_DIR}")
    target_compile_features(PostalFormChecks PRIVATE cxx_std_17)
    target_compile_definitions(PostalFormChecks PRIVATE UNICODE _UNICODE NOMINMAX WIN32_LEAN_AND_MEAN)
    target_link_libraries(PostalFormChecks PRIVATE user32 gdiplus ole32)
    if(MSVC)
        target_compile_options(PostalFormChecks PRIVATE $<$<COMPILE_LANGUAGE:CXX>:/utf-8>)
    elseif(MINGW)
        target_link_options(PostalFormChecks PRIVATE -municode -static)
    endif()
    add_test(NAME postal-forms COMMAND PostalFormChecks)
endif()

option(POSTAL_XP "Build for Windows XP SP3 (x86, MSVC v141_xp)" OFF)
if(POSTAL_XP AND (NOT MSVC OR NOT CMAKE_SIZEOF_VOID_P EQUAL 4 OR
                  NOT CMAKE_VS_PLATFORM_TOOLSET STREQUAL "v141_xp"))
    message(FATAL_ERROR "POSTAL_XP requires the Visual Studio Win32 v141_xp toolset.")
endif()

add_executable(PostalLabelStudio WIN32
    src/main.cpp
    src/platform.cpp
    src/glass.cpp
    src/ui.cpp
    src/history.cpp src/backup.cpp
    src/storage.cpp
    src/elevation.cpp
    src/barcode.cpp
    src/forms.cpp
    src/postmark.cpp
    src/form_editor.cpp
    src/printing.cpp
    src/original.cpp
    third_party/tinyxml2/tinyxml2.cpp
    third_party/qrcodegen/qrcodegen.cpp
    resources/app.rc
)
target_include_directories(PostalLabelStudio PRIVATE resources "${CMAKE_CURRENT_BINARY_DIR}/generated" third_party/json third_party/qrcodegen
    third_party/nanosvg third_party/tinyxml2 "${PROJECT_BINARY_DIR}")
set_source_files_properties(resources/app.rc PROPERTIES
    OBJECT_DEPENDS "${CMAKE_CURRENT_BINARY_DIR}/generated/app.manifest;${CMAKE_CURRENT_BINARY_DIR}/generated/version.rc;${CMAKE_CURRENT_SOURCE_DIR}/installer/assets/postglass.ico")
set_target_properties(PostalLabelStudio PROPERTIES
    OUTPUT_NAME "PostGlass"
    CXX_STANDARD 17
    CXX_STANDARD_REQUIRED YES
    CXX_EXTENSIONS NO
    MSVC_RUNTIME_LIBRARY "MultiThreaded"
)
target_compile_definitions(PostalLabelStudio PRIVATE
    UNICODE _UNICODE WIN32_LEAN_AND_MEAN NOMINMAX)
target_link_libraries(PostalLabelStudio PRIVATE comctl32 user32 gdi32 gdiplus advapi32 shell32 ole32 comdlg32 winspool)

if(POSTAL_XP)
    target_compile_definitions(PostalLabelStudio PRIVATE
        WINVER=0x0501 _WIN32_WINNT=0x0501 NTDDI_VERSION=0x05010300)
    target_link_options(PostalLabelStudio PRIVATE /SUBSYSTEM:WINDOWS,5.01)
else()
    target_compile_definitions(PostalLabelStudio PRIVATE WINVER=0x0601 _WIN32_WINNT=0x0601)
endif()

if(MSVC)
    target_compile_options(PostalLabelStudio PRIVATE $<$<COMPILE_LANGUAGE:CXX>:/W4;/utf-8;/permissive->)
    if(POSTAL_XP)
        target_compile_options(PostalLabelStudio PRIVATE $<$<COMPILE_LANGUAGE:CXX>:/arch:IA32>)
    endif()
    # app.rc embeds our manifest as resource 1.
    target_link_options(PostalLabelStudio PRIVATE /MANIFEST:NO)
elseif(MINGW)
    target_compile_options(PostalLabelStudio PRIVATE $<$<COMPILE_LANGUAGE:CXX>:-Wall;-Wextra;-Wpedantic>)
    target_link_options(PostalLabelStudio PRIVATE -municode -static)
endif()

if(MINGW)
    set_property(SOURCE resources/app.rc APPEND PROPERTY COMPILE_OPTIONS "-c65001")
endif()

# Copy distribution templates alongside the executable when template pack is present.
# After a fresh slim git clone, run: powershell -ExecutionPolicy Bypass -File scripts/fetch_templates.ps1
if(EXISTS "${PROJECT_SOURCE_DIR}/atlas/018.cpform")
    add_custom_target(PostalTemplateFiles ALL
        COMMAND "${CMAKE_COMMAND}" -E copy_directory "${PROJECT_SOURCE_DIR}/atlas" "$<TARGET_FILE_DIR:PostalLabelStudio>/atlas"
        COMMAND "${CMAKE_COMMAND}" "-DSOURCE=${PROJECT_SOURCE_DIR}/templates"
            "-DDESTINATION=$<TARGET_FILE_DIR:PostalLabelStudio>/templates"
            -P "${PROJECT_SOURCE_DIR}/scripts/copy_templates.cmake"
        VERBATIM)
    add_dependencies(PostalLabelStudio PostalTemplateFiles)
endif()

if(POSTAL_FORM_TESTS)
    add_executable(HistoryProbe EXCLUDE_FROM_ALL tests/history_probe.cpp src/glass.cpp src/history.cpp src/backup.cpp src/printing.cpp
        src/storage.cpp src/forms.cpp src/barcode.cpp src/original.cpp src/postmark.cpp
        third_party/tinyxml2/tinyxml2.cpp third_party/qrcodegen/qrcodegen.cpp resources/app.rc)
    target_include_directories(HistoryProbe PRIVATE resources src third_party/json third_party/qrcodegen
        third_party/nanosvg third_party/tinyxml2 "${PROJECT_BINARY_DIR}")
    target_compile_features(HistoryProbe PRIVATE cxx_std_17)
    target_compile_definitions(HistoryProbe PRIVATE UNICODE _UNICODE NOMINMAX WIN32_LEAN_AND_MEAN POSTAL_HISTORY_PROBE)
    target_link_libraries(HistoryProbe PRIVATE user32 gdi32 gdiplus advapi32 shell32 ole32 comdlg32 winspool)
    if(MINGW)
        target_link_options(HistoryProbe PRIVATE -municode -static)
    elseif(MSVC)
        target_compile_options(HistoryProbe PRIVATE $<$<COMPILE_LANGUAGE:CXX>:/utf-8>)
        target_link_options(HistoryProbe PRIVATE /MANIFEST:NO)
    endif()
endif()
