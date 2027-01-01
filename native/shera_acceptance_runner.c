#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include <fcntl.h>
#include <json-c/json.h>

#define DEFAULT_TIMEOUT_MS 3000

static void ws(const char **p) {
    while (**p == ' ' || **p == '\n' || **p == '\r' || **p == '\t') ++*p;
}
static const char *string_end(const char *p) {
    const char *q = p + 1;
    while (*q) {
        if (*q == '\\') { if (!q[1]) return NULL; q += 2; continue; }
        if (*q == '"') return q + 1;
        ++q;
    }
    return NULL;
}
static char *decoded_key(const char *start, const char *end) {
    struct json_tokener *t = json_tokener_new();
    struct json_object *v;
    char *out;
    const char *s;
    size_t n;
    if (!t) return NULL;
    v = json_tokener_parse_ex(t, start, (int)(end - start));
    if (json_tokener_get_error(t) != json_tokener_success ||
        !v || !json_object_is_type(v, json_type_string)) {
        if (v) json_object_put(v);
        json_tokener_free(t);
        return NULL;
    }
    s = json_object_get_string(v); n = strlen(s);
    out = malloc(n + 1);
    if (out) memcpy(out, s, n + 1);
    json_object_put(v); json_tokener_free(t);
    return out;
}
static int scan_value(const char **p);
static int scan_object(const char **p) {
    char **keys = NULL; size_t count = 0, cap = 0, i;
    ++*p; ws(p);
    if (**p == '}') { ++*p; return 1; }
    for (;;) {
        const char *start, *end; char *key;
        if (**p != '"') goto bad;
        start = *p; end = string_end(start); if (!end) goto bad;
        key = decoded_key(start, end); if (!key) goto bad;
        for (i = 0; i < count; ++i) if (!strcmp(keys[i], key)) {
            free(key); goto bad;
        }
        if (count == cap) {
            size_t next = cap ? cap * 2 : 8;
            char **grown = realloc(keys, next * sizeof(*keys));
            if (!grown) { free(key); goto bad; }
            keys = grown; cap = next;
        }
        keys[count++] = key; *p = end; ws(p);
        if (**p != ':') goto bad;
        ++*p; ws(p); if (!scan_value(p)) goto bad; ws(p);
        if (**p == '}') { ++*p; break; }
        if (**p != ',') goto bad;
        ++*p; ws(p);
    }
    for (i = 0; i < count; ++i) free(keys[i]);
    free(keys); return 1;
bad:
    for (i = 0; i < count; ++i) free(keys[i]);
    free(keys); return 0;
}
static int scan_value(const char **p) {
    ws(p);
    if (**p == '{') return scan_object(p);
    if (**p == '[') {
        ++*p; ws(p); if (**p == ']') { ++*p; return 1; }
        for (;;) {
            if (!scan_value(p)) return 0;
            ws(p); if (**p == ']') { ++*p; return 1; }
            if (**p != ',') return 0;
            ++*p;
        }
    }
    if (**p == '"') { const char *e = string_end(*p); if (!e) return 0; *p = e; return 1; }
    while (**p && !strchr(",]} \r\n\t", **p)) ++*p;
    return 1;
}
static int unique_keys(const char *s) {
    const char *p = s; int ok = scan_value(&p); ws(&p); return ok && *p == '\0';
}
static long integer_field(struct json_object *o, const char *name, long fallback) {
    struct json_object *v;
    return json_object_object_get_ex(o, name, &v) && json_object_is_type(v, json_type_int)
        ? (long)json_object_get_int64(v) : fallback;
}
static int run_case(struct json_object *test, int number) {
    struct json_object *binary_v, *args_v, *expect_v, *stderr_v;
    const char *binary, *expected_stderr = "";
    char **argv = NULL; size_t argc = 0, i;
    int fd, status = 0, timed_out = 0, ok = 0;
    long expected_exit, timeout_ms;
    pid_t pid;
    struct timespec start, now, pause = {0, 10000000};
    char log_path[] = "/tmp/shera-accept-XXXXXX";
    FILE *log;
    if (!json_object_object_get_ex(test, "binary", &binary_v) ||
        !json_object_is_type(binary_v, json_type_string) ||
        !json_object_object_get_ex(test, "args", &args_v) ||
        !json_object_is_type(args_v, json_type_array) ||
        !json_object_object_get_ex(test, "expect_exit", &expect_v) ||
        !json_object_is_type(expect_v, json_type_int)) return 0;
    binary = json_object_get_string(binary_v);
    expected_exit = json_object_get_int64(expect_v);
    timeout_ms = integer_field(test, "timeout_ms", DEFAULT_TIMEOUT_MS);
    if (json_object_object_get_ex(test, "expect_stderr_substring", &stderr_v) &&
        json_object_is_type(stderr_v, json_type_string))
        expected_stderr = json_object_get_string(stderr_v);
    argc = json_object_array_length(args_v);
    argv = calloc(argc + 2, sizeof(*argv));
    if (!argv) return 0;
    argv[0] = (char *)binary;
    for (i = 0; i < argc; ++i) {
        struct json_object *v = json_object_array_get_idx(args_v, i);
        if (!json_object_is_type(v, json_type_string)) goto done;
        argv[i + 1] = (char *)json_object_get_string(v);
    }
    fd = mkstemp(log_path); if (fd < 0) goto done;
    pid = fork();
    if (pid < 0) { close(fd); unlink(log_path); goto done; }
    if (pid == 0) {
        int nullfd = open("/dev/null", O_WRONLY);
        dup2(fd, STDERR_FILENO);
        if (nullfd >= 0) { dup2(nullfd, STDOUT_FILENO); close(nullfd); }
        close(fd); execv(binary, argv); _exit(127);
    }
    close(fd); clock_gettime(CLOCK_MONOTONIC, &start);
    for (;;) {
        pid_t w = waitpid(pid, &status, WNOHANG);
        if (w == pid) break;
        if (w < 0 && errno != EINTR) break;
        clock_gettime(CLOCK_MONOTONIC, &now);
        if ((now.tv_sec - start.tv_sec) * 1000L +
            (now.tv_nsec - start.tv_nsec) / 1000000L > timeout_ms) {
            timed_out = 1; kill(pid, SIGKILL); waitpid(pid, &status, 0); break;
        }
        nanosleep(&pause, NULL);
    }
    log = fopen(log_path, "rb");
    if (log) {
        char *data = NULL; long n;
        fseek(log, 0, SEEK_END); n = ftell(log); rewind(log);
        data = calloc((size_t)(n < 0 ? 0 : n) + 1, 1);
        if (data) {
            size_t wanted = (size_t)(n < 0 ? 0 : n);
            size_t received = fread(data, 1, wanted, log);
            if (received == wanted) {
                ok = !timed_out && WIFEXITED(status) && WEXITSTATUS(status) == expected_exit &&
                     (!expected_stderr[0] || strstr(data, expected_stderr) != NULL);
            }
            free(data);
        }
        fclose(log);
    }
    unlink(log_path);
    printf("%s native-case-%02d exit=%s%ld timeout=%s stderr-match=%s\n",
           ok ? "PASS" : "FAIL", number,
           WIFEXITED(status) ? "" : "signal/", WIFEXITED(status) ? (long)WEXITSTATUS(status) : (long)WTERMSIG(status),
           timed_out ? "yes" : "no", expected_stderr[0] ? (ok ? "yes" : "no") : "n/a");
done:
    free(argv);
    return ok;
}
int shera_acceptance_runner_main(int argc, char **argv) {
    FILE *f; long n; char *data; struct json_tokener *t;
    struct json_object *root, *cases; size_t i; int passed = 0, failed = 0;
    if (argc != 2) { fprintf(stderr, "usage: %s suite.json\n", argv[0]); return 2; }
    f = fopen(argv[1], "rb"); if (!f) { perror(argv[1]); return 2; }
    fseek(f, 0, SEEK_END); n = ftell(f); rewind(f);
    if (n < 0 || n > 1024 * 1024) { fclose(f); return 2; }
    data = calloc((size_t)n + 1, 1); if (!data) { fclose(f); return 2; }
    if (fread(data, 1, (size_t)n, f) != (size_t)n) { fclose(f); free(data); return 2; }
    fclose(f);
    if (!unique_keys(data)) { fprintf(stderr, "suite JSON duplicate or invalid keys\n"); free(data); return 2; }
    t = json_tokener_new(); json_tokener_set_flags(t, JSON_TOKENER_STRICT);
    root = json_tokener_parse_ex(t, data, (int)n);
    if (json_tokener_get_error(t) != json_tokener_success || !root ||
        !json_object_object_get_ex(root, "cases", &cases) ||
        !json_object_is_type(cases, json_type_array)) {
        fprintf(stderr, "invalid acceptance suite\n");
        if (root) json_object_put(root);
        json_tokener_free(t);
        free(data);
        return 2;
    }
    for (i = 0; i < json_object_array_length(cases); ++i) {
        if (run_case(json_object_array_get_idx(cases, i), (int)i + 1)) ++passed;
        else ++failed;
    }
    printf("NATIVE ACCEPTANCE: %d passed, %d failed, %zu total\n",
           passed, failed, json_object_array_length(cases));
    json_object_put(root); json_tokener_free(t); free(data);
    return failed ? 1 : 0;
}
