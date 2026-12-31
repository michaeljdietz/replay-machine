/* Asks a libretro emulator what can be set for one game: loads both, writes down the options the emulator
   offers, and leaves. Works with every core, no list needed. coreopts CORE.so GAME [SYSTEM_DIR]  (OPT_SAVES =
   where the emulator may write)  ->  JSON on stdout: {"core": name, "options": [[key, words, standard,
   [[value, words], ...]], ...]} */
#include <dlfcn.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#define MAXV 128 /* values of one option, as in libretro.h */

/* The questions of a libretro emulator that this program answers, numbered as in libretro.h. */
enum {
    GET_CAN_DUPE = 3,
    GET_SYSTEM_DIRECTORY = 9,
    SET_PIXEL_FORMAT = 10,
    GET_VARIABLE = 15,
    SET_VARIABLES = 16,
    GET_VARIABLE_UPDATE = 17,
    GET_LOG_INTERFACE = 27,
    GET_CORE_ASSETS_DIRECTORY = 30,
    GET_SAVE_DIRECTORY = 31,
    GET_LANGUAGE = 39,
    GET_CORE_OPTIONS_VERSION = 52,
    SET_CORE_OPTIONS = 53,
    SET_CORE_OPTIONS_INTL = 54,
    SET_CORE_OPTIONS_V2 = 67,
    SET_CORE_OPTIONS_V2_INTL = 68,
};

struct var {
    const char *key, *value;
};
struct val {
    const char *value, *label;
};
struct opt1 {
    const char *key, *desc, *info;
    struct val values[MAXV];
    const char *def;
};
struct opt2 {
    const char *key, *desc, *desc_cat, *info, *info_cat, *cat;
    struct val values[MAXV];
    const char *def;
};
struct opts2 {
    void *cats;
    struct opt2 *defs;
};
struct intl {
    void *us, *local;
};
struct game {
    const char *path;
    const void *data;
    size_t size;
    const char *meta;
};
struct info {
    const char *name, *version, *ext;
    bool full, block;
};
struct log_interface {
    void (*log)(int, const char *, ...);
};
static char *out;
static size_t used, room;
static const char *dir;
static void add(const char *f, ...) {
    va_list a;
    char b[4096];
    va_start(a, f);
    int n = vsnprintf(b, sizeof b, f, a);
    va_end(a);
    if (n >= (int)sizeof b)
        n = sizeof b - 1;
    if (used + n + 1 > room) {
        room = (used + n + 1) * 2;
        out = realloc(out, room);
    }
    memcpy(out + used, b, n + 1);
    used += n;
}
static void add_string(const char *s) {
    add("\"");
    for (; s && *s; s++) {
        unsigned char c = *s;
        if (c == '"' || c == '\\')
            add("\\%c", c);
        else if (c < 32)
            add("\\u%04x", c);
        else
            add("%c", c);
    }
    add("\"");
}
static void start(void) {
    used = 0;
    add("[");
}
static void add_option_start(int i, const char *k, const char *d, const char *std) {
    add(i ? ",[" : "[");
    add_string(k);
    add(",");
    add_string(d);
    add(",");
    add_string(std);
    add(",[");
}
static void add_values(struct val *v, const char **std) {
    for (int i = 0; i < MAXV && v[i].value; i++) {
        add(i ? ",[" : "[");
        add_string(v[i].value);
        add(",");
        add_string(v[i].label ? v[i].label : v[i].value);
        add("]");
    }
    add("]]");
}
static void take_options(struct opt1 *o) {
    if (!o)
        return;
    start();
    for (int i = 0; o[i].key; i++) {
        add_option_start(i, o[i].key, o[i].desc, o[i].def ? o[i].def : o[i].values[0].value);
        add_values(o[i].values, 0);
    }
    add("]");
}
static void take_options_v2(struct opts2 *q) {
    if (!q || !q->defs)
        return;
    struct opt2 *o = q->defs;
    start();
    for (int i = 0; o[i].key; i++) {
        add_option_start(i, o[i].key, o[i].desc, o[i].def ? o[i].def : o[i].values[0].value);
        add_values(o[i].values, 0);
    }
    add("]");
}
static void take_old_options(struct var *v) {
    start();
    for (int i = 0; v[i].key; i++) {
        char *b = strdup(v[i].value ? v[i].value : ""), *p = strstr(b, "; ");
        if (p)
            *p = 0;
        char *q = p ? p + 2 : b + strlen(b);
        char *c = strdup(q), *e = strchr(c, '|');
        if (e)
            *e = 0;
        add_option_start(i, v[i].key, b, c);
        int n = 0;
        for (char *t = strtok(q, "|"); t; t = strtok(0, "|")) {
            add(n++ ? ",[" : "[");
            add_string(t);
            add(",");
            add_string(t);
            add("]");
        }
        add("]]");
    }
    add("]");
}
static void no_log(int l, const char *f, ...) {}
static bool env(unsigned c, void *d) {
    switch (c & 0xffff) {
    case GET_CAN_DUPE:
        *(bool *)d = true;
        return true;
    case GET_SYSTEM_DIRECTORY:
    case GET_CORE_ASSETS_DIRECTORY:
        *(const char **)d = dir;
        return true;
    case GET_SAVE_DIRECTORY:
        *(const char **)d = getenv("OPT_SAVES") ? getenv("OPT_SAVES") : "/tmp";
        return true;
    case SET_PIXEL_FORMAT:
        return true;
    case GET_VARIABLE:
        ((struct var *)d)->value = 0;
        return false;
    case SET_VARIABLES:
        take_old_options(d);
        return true;
    case GET_VARIABLE_UPDATE:
        *(bool *)d = false;
        return true;
    case GET_LOG_INTERFACE:
        ((struct log_interface *)d)->log = no_log;
        return true;
    case GET_LANGUAGE:
        *(unsigned *)d = 0;
        return true;
    case GET_CORE_OPTIONS_VERSION:
        *(unsigned *)d = 2;
        return true;
    case SET_CORE_OPTIONS:
        take_options(d);
        return true;
    case SET_CORE_OPTIONS_INTL:
        take_options(((struct intl *)d)->us);
        return true;
    case SET_CORE_OPTIONS_V2:
        take_options_v2(d);
        return true;
    case SET_CORE_OPTIONS_V2_INTL:
        take_options_v2(((struct intl *)d)->us);
        return true;
    }
    return false;
}
static void video(const void *a, unsigned w, unsigned h, size_t p) {}
static void one(int16_t l, int16_t r) {}
static size_t many(const int16_t *d, size_t n) {
    return n;
}
static void poll(void) {}
static int16_t state(unsigned a, unsigned b, unsigned c, unsigned d) {
    return 0;
}
int main(int n, char **a) {
    if (n < 3)
        return 2;
    dir = n > 3 ? a[3] : "/tmp";
    int real = dup(1);
    dup2(open("/dev/null", O_WRONLY), 1);
    alarm(40);
    void *h = dlopen(a[1], RTLD_LAZY);
    if (!h) {
        fprintf(stderr, "%s\n", dlerror());
        return 1;
    }
#define F(t, x, ...)                                                                                         \
    t (*x)(__VA_ARGS__) = (t(*)(__VA_ARGS__))dlsym(h, "retro_" #x);                                          \
    if (!x)                                                                                                  \
    return 1
    F(void, set_environment, bool (*)(unsigned, void *));
    F(void, set_video_refresh, void *);
    F(void, set_audio_sample, void *);
    F(void, set_audio_sample_batch, void *);
    F(void, set_input_poll, void *);
    F(void, set_input_state, void *);
    F(void, get_system_info, struct info *);
    F(void, init, void);
    F(bool, load_game, struct game *);
    struct info i = {0};
    get_system_info(&i);
    add("[]");
    set_environment(env);
    init();
    set_video_refresh(video);
    set_audio_sample(one);
    set_audio_sample_batch(many);
    set_input_poll(poll);
    set_input_state(state);
    struct game g = {a[2], 0, 0, 0};
    if (!i.full) {
        FILE *f = fopen(a[2], "rb");
        if (!f)
            return 1;
        fseek(f, 0, 2);
        g.size = ftell(f);
        rewind(f);
        void *b = malloc(g.size);
        if (fread(b, 1, g.size, f) != g.size)
            return 1;
        g.data = b;
        fclose(f);
    }
    bool ok = load_game(&g);
    char *q = out;
    out = 0;
    used = room = 0;
    add("{\"core\":");
    add_string(i.name);
    add(",\"ok\":%s,\"options\":", ok ? "true" : "false");
    dprintf(real, "%s%s}\n", out, q);
    _exit(0); /* no goodbye: some cores crash there */
}
