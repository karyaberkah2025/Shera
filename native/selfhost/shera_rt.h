/* Minimal runtime for C emitted by selfhost/shc.sx. Memory is never freed
   (a compiler run is short-lived). Every violated check aborts: fail closed. */
#include <stdaRg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef int64_t V;
typedef struct { int64_t len; const char *data; } ShText;
typedef struct { int64_t len; V item[]; } ShList;

#define SH_P(x) ((void *)(intptr_t)(x))
#define SH_T(x) ((ShText *)SH_P(x))
#define SH_L(x) ((ShList *)SH_P(x))
#define SH_F(x, i) (((V *)SH_P(x))[i])

static void sh_panic(const char *why) {
    fprintf(stderr, "shera: %s\n", why);
    exit(70);
}
static void *sh_alloc(size_t n) {
    void *p = malloc(n ? n : 1);
    if (!p) sh_panic("out of memory");
    return p;
}
static V sh_text(const char *data, int64_t len) {
    ShText *t = sh_alloc(sizeof *t);
    t->len = len;
    t->data = data;
    return (V)(intptr_t)t;
}
static void sh_guard(const char *act, V msg) {
    fprintf(stderr, "shera: ask guard failed in %s", act);
    if (msg) fprintf(stderr, ": %.*s", (int)SH_T(msg)->len, SH_T(msg)->data);
    fputc('\n', stderr);
    exit(70);
}
static V sh_add(V a, V b) { V r; if (__builtin_add_overflow(a, b, &r)) sh_panic("integer overflow"); return r; }
static V sh_sub(V a, V b) { V r; if (__builtin_sub_overflow(a, b, &r)) sh_panic("integer overflow"); return r; }
static V sh_mul(V a, V b) { V r; if (__builtin_mul_overflow(a, b, &r)) sh_panic("integer overflow"); return r; }
static V sh_div(V a, V b) { if (b == 0 || (a == INT64_MIN && b == -1)) sh_panic("invalid division"); return a / b; }
static V sh_mod(V a, V b) { if (b == 0 || (a == INT64_MIN && b == -1)) sh_panic("invalid modulo"); return a % b; }
static V sh_concat(V a, V b) {
    int64_t n = SH_T(a)->len + SH_T(b)->len;
    char *d = sh_alloc((size_t)n);
    memcpy(d, SH_T(a)->data, (size_t)SH_T(a)->len);
    memcpy(d + SH_T(a)->len, SH_T(b)->data, (size_t)SH_T(b)->len);
    return sh_text(d, n);
}
static V sh_eq(V a, V b) {
    return SH_T(a)->len == SH_T(b)->len && memcmp(SH_T(a)->data, SH_T(b)->data, (size_t)SH_T(a)->len) == 0;
}
static V sh_text_len(V t) { return SH_T(t)->len; }
static V sh_byte_at(V t, V i) {
    if (i < 0 || i >= SH_T(t)->len) sh_panic("byte_at index out of bounds");
    return (unsigned char)SH_T(t)->data[i];
}
static int sh_boundary(V t, V i) {
    return i == SH_T(t)->len || ((unsigned char)SH_T(t)->data[i] & 0xC0) != 0x80;
}
static V sh_slice(V t, V a, V b) {
    if (a < 0 || b < a || b > SH_T(t)->len) sh_panic("slice bounds out of range");
    if (!sh_boundary(t, a) || !sh_boundary(t, b)) sh_panic("slice splits a UTF-8 code point");
    return sh_text(SH_T(t)->data + a, b - a);
}
static V sh_text_from_byte(V v) {
    if (v < 0 || v > 127) sh_panic("text_from_byte requires ASCII");
    char *d = sh_alloc(1);
    d[0] = (char)v;
    return sh_text(d, 1);
}
static V sh_list_new(int64_t len) {
    ShList *l = sh_alloc(sizeof *l + (size_t)len * sizeof(V));
    l->len = len;
    return (V)(intptr_t)l;
}
static V sh_push(V src, V value) {
    int64_t n = SH_L(src)->len;
    V out = sh_list_new(n + 1);
    memcpy(SH_L(out)->item, SH_L(src)->item, (size_t)n * sizeof(V));
    SH_L(out)->item[n] = value;
    return out;
}
static V sh_list_len(V l) { return SH_L(l)->len; }
static V sh_list_get(V l, V i) {
    if (i < 0 || i >= SH_L(l)->len) sh_panic("list index out of bounds");
    return SH_L(l)->item[i];
}
static V sh_rec(int n, ...) {
    V *r = sh_alloc((size_t)n * sizeof(V));
    va_list ap;
    va_start(ap, n);
    for (int i = 0; i < n; i++) r[i] = va_arg(ap, V);
    va_end(ap);
    return (V)(intptr_t)r;
}
/* Filter-program entry: stdin -> act main[Text] give Text -> stdout. */
static int sh_run(V (*entry)(V)) {
    size_t cap = 1 << 16, len = 0, got;
    char *buf = sh_alloc(cap);
    while ((got = fread(buf + len, 1, cap - len, stdin)) > 0) {
        len += got;
        if (len > (1u << 20)) sh_panic("input exceeds 1 MiB");
        if (len == cap) { cap *= 2; buf = realloc(buf, cap); if (!buf) sh_panic("out of memory"); }
    }
    if (ferror(stdin)) sh_panic("read failed");
    V out = entry(sh_text(buf, (int64_t)len));
    if (fwrite(SH_T(out)->data, 1, (size_t)SH_T(out)->len, stdout) != (size_t)SH_T(out)->len || fflush(stdout))
        sh_panic("write failed");
    return 0;
}
