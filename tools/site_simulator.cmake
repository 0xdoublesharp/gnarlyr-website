# Passed to the simulator build as CMAKE_PROJECT_INCLUDE. The simulator's key script cannot hold
# Vol- during a wheel turn, which is how the DAP Neo opens Quick Settings. This builds a copy of
# the script reader that also accepts up+cw and up+ccw. The firmware checkout is never changed.
if(NOT ECHO_BOARD STREQUAL "fosi-neo")
    return()
endif()

function(site_simulator_wheel_chords)
    set(source "${PROJECT_SOURCE_DIR}/platform/sim/sim_script.c")
    file(READ "${source}" script)
    set(patched "${script}")
    string(REPLACE [==[#if BOARD_INPUT_HAS_WHEEL
    if ((length == 2]==] [==[#if BOARD_INPUT_HAS_WHEEL
    script->seed[script->count] = KEY_CHORD_NONE;
    if (prefixed(text, length, "up+") && text[3] == 'c') {
        script->seed[script->count] = KEY_CHORD_MENU;
        text += 3;
        length -= 3;
    }
    if ((length == 2]==] patched "${patched}")
    string(REPLACE [==[            events[count++] = (SimScriptEvent){.frame = frame, .wheel = script->wheel[index]};
            frame += SIM_SCRIPT_GAP_FRAMES;
]==] [==[            bool side = script->seed[index] != KEY_CHORD_NONE;
            if (side) {
                events[count++] =
                    (SimScriptEvent){.frame = frame, .key = KEY_VOLUME_DOWN, .pressed = true};
                frame += SIM_SCRIPT_TAP_FRAMES;
            }
            events[count++] = (SimScriptEvent){.frame = frame, .wheel = script->wheel[index]};
            if (side) {
                frame += SIM_SCRIPT_TAP_FRAMES;
                events[count++] =
                    (SimScriptEvent){.frame = frame, .key = KEY_VOLUME_DOWN, .pressed = false};
            }
            frame += SIM_SCRIPT_GAP_FRAMES;
]==] patched "${patched}")
    if(patched STREQUAL script)
        message(WARNING "This firmware's sim_script.c has changed. DAP Neo recipes that use up+cw may fail.")
        return()
    endif()
    file(CONFIGURE OUTPUT "${CMAKE_BINARY_DIR}/site/sim_script.c" CONTENT "@patched@" @ONLY)
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${source}")
    get_target_property(sources player_sim_options SOURCES)
    list(TRANSFORM sources REPLACE "^(.*/)?sim_script\\.c$" "${CMAKE_BINARY_DIR}/site/sim_script.c")
    set_property(TARGET player_sim_options PROPERTY SOURCES ${sources})
endfunction()

cmake_language(DEFER DIRECTORY "${CMAKE_SOURCE_DIR}" CALL site_simulator_wheel_chords)
