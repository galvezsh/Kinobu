/* Kinobu: the speed of two-finger scrolling, which GNOME has no setting for.
 *
 * GNOME Shell asks libinput how far the fingers moved; this small library, loaded into GNOME Shell only
 * for the users who chose a speed in Ripple, answers with that distance times the speed. Mouse wheels
 * ask another function and are not touched. Nothing else in GNOME Shell changes, and without the file,
 * or with anything odd in it, the answer is libinput's own.
 *
 * The speed: ~/.config/kinobu/scroll-speed, a percentage (25 to 200), read again when it changes. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

struct libinput_event_pointer;
typedef double (*scroll_value)(struct libinput_event_pointer *, int);

static scroll_value libinputs;
static char path[4096];

__attribute__((constructor)) static void start(void)
{
    const char *home = getenv("HOME");

    unsetenv("LD_PRELOAD");         /* the apps GNOME Shell opens must not load this */
    if (home && strcmp(program_invocation_short_name, "gnome-shell") == 0
        && snprintf(path, sizeof path, "%s/.config/kinobu/scroll-speed", home) >= (int) sizeof path)
        path[0] = '\0';
    libinputs = (scroll_value) dlsym(RTLD_NEXT, "libinput_event_pointer_get_scroll_value");
}

/* The speed chosen, 1.0 for anything that is not a sensible one */
static double speed(void)
{
    static struct timespec read_at;
    static double chosen = 1.0;
    struct stat now;
    FILE *file;
    int percent;

    if (!path[0] || stat(path, &now) != 0)
        return 1.0;
    if (now.st_mtim.tv_sec == read_at.tv_sec && now.st_mtim.tv_nsec == read_at.tv_nsec)
        return chosen;
    read_at = now.st_mtim;
    chosen = 1.0;
    file = fopen(path, "re");
    if (file) {
        if (fscanf(file, "%d", &percent) == 1 && percent >= 25 && percent <= 200)
            chosen = percent / 100.0;
        fclose(file);
    }
    return chosen;
}

__attribute__((visibility("default")))
double libinput_event_pointer_get_scroll_value(struct libinput_event_pointer *event, int axis)
{
    return libinputs ? libinputs(event, axis) * speed() : 0.0;
}
