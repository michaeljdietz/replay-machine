/* hold.so, loaded into the cab's button driver. The two Start buttons (and the coin, which is made from 1P
   Start) can reach the Pi as very short or flickering contacts: they also run through the adapter that
   switches between two boards. Many games want Start held for a few frames and miss that. So a press lasts at
   least SHORTEST_PRESS_MS ms, and it only ends when the contact has been open for LONGEST_DROPOUT_MS ms.
   Everything else goes through untouched. The first presses are written to the log named in CAB_START_LOG, as
   they really came in. */
#define _GNU_SOURCE
#include <linux/input.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>
#define SHORTEST_PRESS_MS 150
#define LONGEST_DROPOUT_MS 60
static struct {
    int code, down, wait, drops, fd;
    long began, opened, raw, last;
    const char *name;
} keys[] = {{KEY_1, .name = "1P Start"}, {KEY_2, .name = "2P Start"}, {KEY_5, .name = "coin"}};
static int logged;
static long now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000L + t.tv_nsec / 1000000;
}
static ssize_t pass_on(int fd, const void *b, size_t n) {
    return syscall(SYS_write, fd, b, n);
}
static void send(int fd, int code, int v) {
    struct input_event e;
    memset(&e, 0, sizeof e);
    e.type = EV_KEY;
    e.code = code;
    e.value = v;
    pass_on(fd, &e, sizeof e);
    e.type = EV_SYN;
    e.code = SYN_REPORT;
    e.value = 0;
    pass_on(fd, &e, sizeof e);
}
static void flush(void) {
    long t = now();
    for (unsigned i = 0; i < sizeof keys / sizeof *keys; i++)
        if (keys[i].wait && t - keys[i].opened >= LONGEST_DROPOUT_MS &&
            t - keys[i].began >= SHORTEST_PRESS_MS) {
            send(keys[i].fd, keys[i].code, 0);
            keys[i].wait = keys[i].down = 0;
            const char *f = getenv("CAB_START_LOG");
            if (f && logged < 60) {
                FILE *o = fopen(f, logged ? "a" : "w");
                if (o) {
                    fprintf(o, "%s: contact closed for %ld ms in all, %d dropouts, over %ld ms\n",
                            keys[i].name, keys[i].raw, keys[i].drops, keys[i].opened - keys[i].began);
                    fclose(o);
                }
                logged++;
            }
        }
}
ssize_t write(int fd, const void *b, size_t n) {
    const struct input_event *e = b;
    if (n == sizeof *e && e->type == EV_KEY)
        for (unsigned i = 0; i < sizeof keys / sizeof *keys; i++)
            if (e->code == keys[i].code) {
                long t = now();
                keys[i].fd = fd;
                if (e->value) {
                    if (keys[i].wait) {
                        keys[i].wait = 0;
                        keys[i].drops++;
                        keys[i].last = t;
                        return n;
                    } /* it was only a dropout: the game never saw it */
                    if (!keys[i].down) {
                        keys[i].down = 1;
                        keys[i].began = keys[i].last = t;
                        keys[i].raw = keys[i].drops = 0;
                    }
                } else {
                    if (keys[i].down && !keys[i].wait) {
                        keys[i].wait = 1;
                        keys[i].opened = t;
                        keys[i].raw += t - keys[i].last;
                    }
                    return n;
                }
            }
    return pass_on(fd, b, n);
}
int usleep(useconds_t us) {
    flush();
    struct timespec t = {us / 1000000, (us % 1000000) * 1000L};
    return nanosleep(&t, NULL);
}
