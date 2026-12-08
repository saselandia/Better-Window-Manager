/* SPDX-License-Identifier: GPL-2.0-or-later
 * bwm-host-ctl: ultra-fast (<2 ms) POSIX IPC helper for bwm-plasma-host.
 * Talks directly to Hyprland's .socket.sock and bwm-plasma-host.sock without
 * spawning Python or hyprctl on hot interactive keybinds (Super, overview...).
 */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <sys/un.h>
#include <unistd.h>

static int connect_unix(const char *path, int timeout_ms) {
    int fd = socket(AF_UNIX, SOCK_STREAM, 0);
    if (fd < 0) return -1;

    struct timeval tv;
    tv.tv_sec = timeout_ms / 1000;
    tv.tv_usec = (timeout_ms % 1000) * 1000;
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));

    struct sockaddr_un addr;
    memset(&addr, 0, sizeof(addr));
    addr.sun_family = AF_UNIX;
    if (strlen(path) >= sizeof(addr.sun_path)) {
        close(fd);
        return -1;
    }
    strcpy(addr.sun_path, path);
    if (connect(fd, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
        close(fd);
        return -1;
    }
    return fd;
}

static bool write_all(int fd, const char *buf, size_t len) {
    size_t off = 0;
    while (off < len) {
        ssize_t n = write(fd, buf + off, len - off);
        if (n < 0) {
            if (errno == EINTR) continue;
            return false;
        }
        if (n == 0) return false;
        off += (size_t)n;
    }
    return true;
}

static ssize_t read_all(int fd, char *buf, size_t cap, bool stop_on_newline) {
    size_t off = 0;
    while (off + 1 < cap) {
        ssize_t n = read(fd, buf + off, cap - 1 - off);
        if (n < 0) {
            if (errno == EINTR) continue;
            break;
        }
        if (n == 0) break;
        off += (size_t)n;
        if (stop_on_newline && memchr(buf, '\n', off) != NULL) break;
    }
    buf[off] = '\0';
    return (ssize_t)off;
}

/* Minimal JSON scanner to extract "description" from the monitor object with "focused":true */
static bool extract_focused_monitor_desc(const char *json, char *out, size_t out_cap) {
    const char *p = json;
    int depth = 0;
    const char *obj_start = NULL;

    while (*p) {
        if (*p == '"') {
            p++;
            while (*p && *p != '"') {
                if (*p == '\\' && p[1]) p += 2;
                else p++;
            }
            if (*p == '"') p++;
            continue;
        }
        if (*p == '{') {
            depth++;
            if (depth == 1) obj_start = p;
        } else if (*p == '}') {
            if (depth == 1 && obj_start) {
                size_t obj_len = (size_t)(p - obj_start + 1);
                char *obj = malloc(obj_len + 1);
                if (!obj) return false;
                memcpy(obj, obj_start, obj_len);
                obj[obj_len] = '\0';

                /* Check if this top-level monitor object has "focused": true */
                const char *foc = strstr(obj, "\"focused\"");
                bool is_focused = false;
                if (foc) {
                    foc += 9;
                    while (*foc == ' ' || *foc == '\t' || *foc == '\n' || *foc == '\r' || *foc == ':') foc++;
                    if (strncmp(foc, "true", 4) == 0) is_focused = true;
                }
                if (is_focused) {
                    const char *desc = strstr(obj, "\"description\"");
                    if (desc) {
                        desc += 13;
                        while (*desc == ' ' || *desc == '\t' || *desc == '\n' || *desc == '\r' || *desc == ':') desc++;
                        if (*desc == '"') {
                            desc++;
                            size_t w = 0;
                            while (*desc && *desc != '"' && w + 1 < out_cap) {
                                if (*desc == '\\' && desc[1]) {
                                    desc++;
                                    if (*desc == 'n' || *desc == 'r') {
                                        /* never inject newlines into socket command */
                                        out[w++] = ' ';
                                    } else {
                                        out[w++] = *desc;
                                    }
                                    desc++;
                                } else {
                                    if (*desc != '\n' && *desc != '\r') out[w++] = *desc;
                                    desc++;
                                }
                            }
                            out[w] = '\0';
                            free(obj);
                            return w > 0;
                        }
                    }
                }
                free(obj);
                obj_start = NULL;
            }
            if (depth > 0) depth--;
        }
        p++;
    }
    return false;
}

static bool get_focused_monitor_desc(const char *runtime_dir, char *out, size_t out_cap) {
    const char *sig = getenv("HYPRLAND_INSTANCE_SIGNATURE");
    if (!sig || !*sig) return false;

    char sock_path[256];
    int n = snprintf(sock_path, sizeof(sock_path), "%s/hypr/%s/.socket.sock", runtime_dir, sig);
    if (n <= 0 || (size_t)n >= sizeof(sock_path)) return false;

    int fd = connect_unix(sock_path, 500);
    if (fd < 0) return false;

    static const char req[] = "j/monitors";
    if (!write_all(fd, req, sizeof(req) - 1)) {
        close(fd);
        return false;
    }

    char *buf = malloc(131072);
    if (!buf) {
        close(fd);
        return false;
    }
    ssize_t got = read_all(fd, buf, 131072, false);
    close(fd);

    bool ok = got > 0 && extract_focused_monitor_desc(buf, out, out_cap);
    free(buf);
    return ok;
}

static int send_host_cmd(const char *runtime_dir, const char *cmd, bool print_reply) {
    char sock_path[256];
    int n = snprintf(sock_path, sizeof(sock_path), "%s/bwm-plasma-host.sock", runtime_dir);
    if (n <= 0 || (size_t)n >= sizeof(sock_path)) return 1;

    int fd = connect_unix(sock_path, 1500);
    if (fd < 0) return 1;

    size_t cmd_len = strlen(cmd);
    char *line = malloc(cmd_len + 2);
    if (!line) {
        close(fd);
        return 1;
    }
    memcpy(line, cmd, cmd_len);
    line[cmd_len] = '\n';
    line[cmd_len + 1] = '\0';

    bool wrote = write_all(fd, line, cmd_len + 1);
    free(line);
    if (!wrote) {
        close(fd);
        return 1;
    }

    char reply[4096];
    ssize_t got = read_all(fd, reply, sizeof(reply), true);
    close(fd);
    if (got <= 0) return 1;

    /* Trim trailing newline/CR */
    while (got > 0 && (reply[got - 1] == '\n' || reply[got - 1] == '\r')) {
        reply[--got] = '\0';
    }
    if (print_reply && got > 0) {
        puts(reply);
    }
    if (strcmp(reply, "ok") == 0) return 0;
    if (strcmp(reply, "err") == 0 || got == 0) return 1;
    return print_reply ? 0 : 1;
}

int main(int argc, char **argv) {
    if (argc < 2) {
        fprintf(stderr, "Usage: bwm-host-ctl toggle-launcher | send <command...>\n");
        return 2;
    }

    char fallback_runtime[64];
    const char *runtime_dir = getenv("XDG_RUNTIME_DIR");
    if (!runtime_dir || !*runtime_dir) {
        snprintf(fallback_runtime, sizeof(fallback_runtime), "/run/user/%u", (unsigned)getuid());
        runtime_dir = fallback_runtime;
    }

    if (strcmp(argv[1], "toggle-launcher") == 0) {
        char desc[512] = {0};
        char cmd[600];
        if (get_focused_monitor_desc(runtime_dir, desc, sizeof(desc))) {
            snprintf(cmd, sizeof(cmd), "toggle-launcher %s", desc);
        } else {
            snprintf(cmd, sizeof(cmd), "toggle-launcher");
        }
        return send_host_cmd(runtime_dir, cmd, false);
    }

    if (strcmp(argv[1], "send") == 0 && argc >= 3) {
        char cmd[1024];
        size_t pos = 0;
        for (int i = 2; i < argc; i++) {
            size_t len = strlen(argv[i]);
            if (pos + len + 2 >= sizeof(cmd)) return 2;
            if (i > 2) cmd[pos++] = ' ';
            memcpy(cmd + pos, argv[i], len);
            pos += len;
        }
        cmd[pos] = '\0';
        return send_host_cmd(runtime_dir, cmd, false);
    }

    fprintf(stderr, "Unknown command: %s\n", argv[1]);
    return 2;
}
