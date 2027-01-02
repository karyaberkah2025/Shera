/* Minimal runtime for C emitted by selfhost/shc.sx. Memory is never freed
   (a compiler run is short-lived). Every violated check aborts: fail closed. */
#include <stdarg.h>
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
    return i == 0 || i == SH_T(t)->len || (((unsigned char)SH_T(t)->data[i] & 0xC0u) != 0x80u);
}
static V sh_slice(V t, V a, V b) {
    if (a < 0 || b < a || b > SH_T(t)->len || !sh_boundary(t, a) || !sh_boundary(t, b)) sh_panic("invalid Text slice");
    return sh_text(SH_T(t)->data + a, b - a);
}
static V sh_text_from_byte(V v) {
    unsigned char b = (unsigned char)v;
    if (b < 0x80u) { char *p = sh_alloc(1); p[0] = (char)b; return sh_text(p, 1); }
    if (b < 0xC0u || b >= 0xF8u) sh_panic("invalid UTF-8 lead byte");
    if (b < 0xE0u) { char *p = sh_alloc(2); p[0] = (char)b; p[1] = (char)0x80; return sh_text(p, 2); }
    if (b < 0xF0u) { char *p = sh_alloc(3); p[0] = (char)b; p[1] = (char)0x80; p[2] = (char)0x80; return sh_text(p, 3); }
    char *p = sh_alloc(4); p[0] = (char)b; p[1] = (char)0x80; p[2] = (char)0x80; p[3] = (char)0x80; return sh_text(p, 4);
}
static V sh_text_from_int(V n) {
    if (n == 0) return sh_text("0", 1);
    if (n == INT64_MIN) return sh_text("-9223372036854775808", 20);
    char buf[32]; size_t i = sizeof buf; uint64_t u = n < 0 ? (uint64_t)(-(n + 1)) + 1u : (uint64_t)n;
    do { buf[--i] = (char)('0' + u % 10u); u /= 10u; } while (u);
    if (n < 0) buf[--i] = '-';
    return sh_text(buf + i, (int64_t)(sizeof buf - i));
}
static V sh_list_new(void) { ShList *p = sh_alloc(sizeof(int64_t)); p->len = 0; return (V)(intptr_t)p; }
static V sh_list_len(V x) { return SH_L(x)->len; }
static V sh_list_get(V x, V i) { if (i < 0 || i >= SH_L(x)->len) sh_panic("List index out of bounds"); return SH_L(x)->item[i]; }
static V sh_list_push(V x, V v) {
    if (SH_L(x)->len >= 65536) sh_panic("List capacity exceeded");
    ShList *p = sh_alloc(sizeof(int64_t) + (size_t)(SH_L(x)->len + 1) * sizeof(V));
    p->len = SH_L(x)->len + 1;
    memcpy(p->item, SH_L(x)->item, (size_t)SH_L(x)->len * sizeof(V));
    p->item[p->len - 1] = v;
    return (V)(intptr_t)p;
}
static V sh_rec(int n, ...) {
    va_list ap; va_start(ap, n);
    V *p = sh_alloc((size_t)n * sizeof(V));
    for (int i = 0; i < n; ++i) p[i] = va_arg(ap, V);
    va_end(ap); return (V)(intptr_t)p;
}
static V sh_bool(V x) { return x ? 1 : 0; }
static V sh_run(V (*entry)(V)) {
    char *buf = NULL; size_t cap = 0; ssize_t n = getline(&buf, &cap, stdin);
    if (n < 0) n = 0;
    V out = entry(sh_text(buf, (int64_t)n));
    if (out) { ShText *t = SH_T(out); fwrite(t->data, 1, (size_t)t->len, stdout); }
    return 0;
}
