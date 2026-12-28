# Keep a single playback session running while we sample the real, headless display.
# Only the website build gets this hook. Normal simulator screenshots are unchanged.
function(site_simulator_capture)
    set(source "${PROJECT_SOURCE_DIR}/platform/sim/main.c")
    file(READ "${source}" main)
    string(REPLACE "        session->frames++;" [==[        session->frames++;
        const char *folder = getenv("SITE_CAPTURE_DIR");
        if (folder != NULL && getenv("SITE_CAPTURE_START") && getenv("SITE_CAPTURE_MS")) {
            static unsigned index = 0;
            unsigned start = (unsigned)strtoul(getenv("SITE_CAPTURE_START"), NULL, 10);
            unsigned interval = (unsigned)strtoul(getenv("SITE_CAPTURE_MS"), NULL, 10);
            if (session->frames == start + index * interval / FRAME_PERIOD_MS) {
                char path[4096];
                int n = snprintf(path, sizeof path, "%s/%03u.bmp", folder, index++);
                if (n < 0 || (size_t)n >= sizeof path || !sim_display_save_bmp(path)) {
                    SDL_Log("Could not capture website animation frame: %s", SDL_GetError());
                    exit(EXIT_FAILURE);
                }
            }
        }]==] patched "${main}")
    if(patched STREQUAL main)
        message(FATAL_ERROR "Cannot locate the simulator's frame counter for website animations")
    endif()
    file(CONFIGURE OUTPUT "${CMAKE_BINARY_DIR}/site/main.c" CONTENT "@patched@" @ONLY)
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${source}")
    get_target_property(sources player_sim SOURCES)
    list(TRANSFORM sources REPLACE "^(.*/)?main\\.c$" "${CMAKE_BINARY_DIR}/site/main.c")
    set_property(TARGET player_sim PROPERTY SOURCES ${sources})
endfunction()
cmake_language(DEFER DIRECTORY "${CMAKE_SOURCE_DIR}" CALL site_simulator_capture)

# The USB snapshot test uses one synthetic 4 GiB drive and DAC for all boards.
# Set only the example data in the snapshot loop, leaving the firmware renderer
# and its independent test cases alone.
function(site_usb_samples)
    set(source "${PROJECT_SOURCE_DIR}/tests/app/test_usb_screen.c")
    file(READ "${source}" test)
    string(REPLACE "        Variant variant = list[index];" [==[        Variant variant = list[index];
        if (variant.status.view == APP_USB_STORAGE) {
#if BOARD_INPUT_HAS_WHEEL
            variant.scene.drives[0].sectors = 286656;
            variant.scene.usage[0].free_sectors = 196608;
#elif BOARD_COMPACT_DISPLAY
            variant.scene.drives[0].sectors = 445313;
            variant.scene.usage[0].free_sectors = 425782;
#endif
            UsbMeter *meter = &variant.scene.meter;
            for (int d = 0; d < USB_METER_DIRECTIONS; d++) {
                for (int i = 0; i < USB_METER_SAMPLES; i++) {
                    meter->history[d][i] /= 8;
                }
            }
            meter->peak /= 8;
            variant.scene.rate = usb_meter_total(meter, 0);
        } else {
            variant.scene.dac.gain_register = BOARD_AUDIO_GAIN_LOW_REG;
        }]==] patched "${test}")
    if(patched STREQUAL test)
        message(FATAL_ERROR "Cannot locate the USB snapshot scenes for the website")
    endif()
    file(CONFIGURE OUTPUT "${CMAKE_BINARY_DIR}/site/test_usb_screen.c" CONTENT "@patched@" @ONLY)
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${source}")
    get_target_property(sources test_usb_screen SOURCES)
    list(TRANSFORM sources REPLACE "^(.*/)?test_usb_screen\\.c$" "${CMAKE_BINARY_DIR}/site/test_usb_screen.c")
    set_property(TARGET test_usb_screen PROPERTY SOURCES ${sources})
    target_include_directories(test_usb_screen PRIVATE "${PROJECT_SOURCE_DIR}/tests/app")
endfunction()
cmake_language(DEFER DIRECTORY "${CMAKE_SOURCE_DIR}" CALL site_usb_samples)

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
