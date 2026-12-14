// macOS dynamic app for the official CardputerZero SDL2/LVGL emulator.
#include <SDL2/SDL.h>
#include <array>
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <signal.h>
#include <spawn.h>
#include <string>
#include <sys/wait.h>
#include <unistd.h>
#include <vector>

extern char **environ;
// This is the small LVGL 9.5 C ABI exported by the pinned emulator.
// Opaque declarations avoid building a second copy of LVGL in the plugin.
struct lv_obj_t;
struct lv_timer_t;
extern "C" lv_obj_t *lv_screen_active();
extern "C" lv_obj_t *lv_canvas_create(lv_obj_t *);
extern "C" void lv_canvas_set_buffer(lv_obj_t *, void *, int32_t, int32_t, int);
extern "C" void lv_obj_invalidate(lv_obj_t *);
extern "C" lv_timer_t *lv_timer_create(void (*)(lv_timer_t *), uint32_t, void *);

namespace {
constexpr int width = 320, height = 170;
constexpr unsigned bytes = width * height * 2;
alignas(8) std::array<unsigned char, bytes> pixels{};
std::array<unsigned char, bytes + 4> message{};
size_t received = 0;
lv_obj_t *screen = nullptr;
int commands = -1, frames = -1;
pid_t renderer = -1;
unsigned frameCount = 0;
void quit() {
    SDL_Event event{};
    event.type = SDL_QUIT;
    SDL_PushEvent(&event);
}
[[noreturn]] void fail(const char *message) {
    std::fprintf(stderr, "[Location Zero] %s\n", message);
    std::exit(EXIT_FAILURE);
}
void stopRenderer() {
    if (commands >= 0) {
        close(commands);
        commands = -1;
    }
    if (frames >= 0) {
        close(frames);
        frames = -1;
    }
    if (renderer > 0) {
        // The renderer exits when the input pipe closes.
        for (int i = 0; i < 50 && waitpid(renderer, nullptr, WNOHANG) == 0; i++)
            usleep(20000);
        if (waitpid(renderer, nullptr, WNOHANG) == 0) {
            kill(renderer, SIGTERM);
            waitpid(renderer, nullptr, 0);
        }
        renderer = -1;
    }
}
void send(const char *line) {
    if (commands < 0)
        return;
    const size_t n = std::strlen(line);
    if (write(commands, line, n) != static_cast<ssize_t>(n))
        fail("renderer input pipe closed");
}

void startRenderer(){
    const char *python = getenv("LZ_PYTHON"), *script = getenv("LZ_SCRIPT");
    if(!python || !script) fail("Start with simulator/Run.command");
    int input[2], output[2];
    if (pipe(input) < 0) {
        fail(std::strerror(errno));
    }
    if (pipe(output) < 0) {
        close(input[0]);
        close(input[1]);
        fail(std::strerror(errno));
    }
    posix_spawn_file_actions_t actions;
    posix_spawn_file_actions_init(&actions);
    posix_spawn_file_actions_adddup2(&actions, input[0], STDIN_FILENO);
    posix_spawn_file_actions_adddup2(&actions, output[1], STDOUT_FILENO);
    for (int fd : {input[0], input[1], output[0], output[1]})
        posix_spawn_file_actions_addclose(&actions, fd);
    char *argv[] = {const_cast<char *>(python),const_cast<char *>(script), nullptr};
    int result = posix_spawn(&renderer, python, &actions, nullptr, argv, environ);
    posix_spawn_file_actions_destroy(&actions);
    close(input[0]);
    close(output[1]);
    if (result != 0) {
        close(input[1]);
        close(output[0]);
        fail(std::strerror(result));
    }
    commands = input[1];
    frames = output[0];
    fcntl(commands, F_SETNOSIGPIPE, 1);
    fcntl(frames, F_SETFL, fcntl(frames, F_GETFL) | O_NONBLOCK);
}
void readFrames(lv_timer_t *) {
    while (frames >= 0) {
        ssize_t n = read(frames, message.data() + received, message.size() - received);
        if (n < 0) {
            if (errno == EINTR)
                continue;
            if (errno != EAGAIN && errno != EWOULDBLOCK)
                fail(std::strerror(errno));
            return;
        }
        if (n == 0) {
            close(frames);
            frames = -1;
            fail("renderer ended");
        }
        received += static_cast<size_t>(n);
        if (received >= 4) {
            uint32_t payload = 0;
            std::memcpy(&payload, message.data(), 4);
            if (payload != bytes) {
                fail("Unexpected LCD frame dimensions");
            }
        }
        if (received == message.size()) {
            std::memcpy(pixels.data(), message.data() + 4, bytes);
            received = 0;
            ++frameCount;
            lv_obj_invalidate(screen);
        }
    }
}

bool held = false;
Uint32 pressed = 0;
void tick(lv_timer_t *timer) {
    readFrames(timer);
    if (held && SDL_GetTicks()-pressed >= 750) quit();
    if (!getenv("LZ_TEST")) return;
    static const SDL_Keycode sequence[] = {
        SDLK_RETURN, SDLK_TAB, SDLK_DOWN, SDLK_RETURN,
        SDLK_4, SDLK_w, SDLK_a, SDLK_s, SDLK_d, SDLK_SPACE, SDLK_0, SDLK_BACKSPACE, SDLK_1,
        SDLK_RETURN, SDLK_2, SDLK_RETURN,
        SDLK_MINUS, SDLK_3, SDLK_1, SDLK_PERIOD, SDLK_8, SDLK_RETURN,
        SDLK_1, SDLK_2, SDLK_0, SDLK_PERIOD, SDLK_9, SDLK_RETURN,
        SDLK_5, SDLK_ESCAPE, SDLK_DOWN, SDLK_UP, SDLK_6,
        SDLK_9, SDLK_7, SDLK_ESCAPE, SDLK_7, SDLK_RIGHT, SDLK_6, SDLK_RETURN,
        SDLK_9, SDLK_9, SDLK_UP, SDLK_6, SDLK_ESCAPE, SDLK_5
    };
    static size_t sent = 0;
    static Uint32 started = SDL_GetTicks();
    if (SDL_GetTicks()-started > 12000) fail("Timed out waiting for a frame");
    if (frameCount <= sent) return;
    if (sent == sizeof(sequence)/sizeof(sequence[0])) {
        std::printf("LCD smoke test completed: %u frames\n", frameCount);
        quit();
        return;
    }
    const auto key = sequence[sent++];
    for (Uint32 type : {SDL_KEYDOWN, SDL_KEYUP}){
        SDL_Event event{};
        event.type = type;
        event.key.windowID = SDL_GetWindowID(SDL_GetWindowFromID(1));
        event.key.keysym.sym = key;
        event.key.keysym.scancode = SDL_GetScancodeFromKey(key);
        event.key.state = type == SDL_KEYDOWN ? SDL_PRESSED : SDL_RELEASED;
        SDL_PushEvent(&event);
    }
}
} // namespace

extern "C" void *lv_sdl_keyboard_create() { return nullptr; }
extern "C" void lv_sdl_keyboard_handler(SDL_Event *event) {
    if (event->type != SDL_KEYDOWN && event->type != SDL_KEYUP) return;
    const auto key = event->key.keysym.sym;
    if (key == SDLK_ESCAPE || key == SDLK_HOME) {
        if (event->type == SDL_KEYDOWN && !held) {
            held = true;
            pressed = SDL_GetTicks();
        } else if (event->type == SDL_KEYUP && held) {
            held = false;
            if (SDL_GetTicks()-pressed >= 750) quit();
            else send("esc\n");
        }
        return;
    }
    if (event->type != SDL_KEYDOWN) return;
    switch (key) {
    case SDLK_UP: send("up\n"); return;
    case SDLK_DOWN: send("down\n"); return;
    case SDLK_LEFT: send("left\n"); return;
    case SDLK_RIGHT: send("right\n"); return;
    case SDLK_BACKSPACE: send("backspace\n"); return;
    }
    if (event->key.repeat) return;
    if (key >= 32 && key <= 126) {
        const auto mods = event->key.keysym.mod;
        if (mods & (KMOD_CTRL | KMOD_GUI | KMOD_ALT)) return;
        const bool shift = mods & KMOD_SHIFT;
        char ch = static_cast<char>(key);
        if (key >= SDLK_a && key <= SDLK_z) {
            if (shift != static_cast<bool>(mods & KMOD_CAPS))
                ch = static_cast<char>(key - 'a' + 'A');
        } else if (shift) {
            const char *base = "1234567890-=[];',./`\\";
            const char *shifted = "!@#$%^&*()_+{}:\"<>?~|";
            if (const char *pos = std::strchr(base, ch))
                ch = shifted[pos - base];
        }
        char line[] = {ch, '\n', 0};
        send(line);
    } else if (key == SDLK_TAB) send("tab\n");
    else if (key == SDLK_RETURN || key == SDLK_KP_ENTER) send("enter\n");
}

extern "C" void ui_init() {
    if (screen) {
        stopRenderer();
        received = frameCount = 0;
        held = false;
        pixels.fill(0);
        lv_obj_invalidate(screen);
        startRenderer();
        return;
    }
    screen = lv_canvas_create(lv_screen_active());
    lv_canvas_set_buffer(screen, pixels.data(), width, height, 0x12);
    std::atexit(stopRenderer);
    startRenderer();
    lv_timer_create(tick, 16, nullptr);
}
