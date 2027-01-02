#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include "shera_lexer.h"

typedef struct {
    unsigned n, realm_line, realm_col;
    int saw_text, saw_realm;
    char last[16];
} Ctx;

static int cb(void *v, const char *k, const char *s, size_t n,
              unsigned line, unsigned col) {
    Ctx *x = v;
    x->n++;
    snprintf(x->last, sizeof(x->last), "%s", k);
    if (!strcmp(k, "REALM")) {
        x->saw_realm = 1;
        x->realm_line = line;
        x->realm_col = col;
    }
    if (!strcmp(k, "TEXT") && n == 7 &&
        !memcmp(s, "a\n\r\t\"\\z", 7)) x->saw_text = 1;
    return 0;
}

int main(void) {
    char err[256] = {0};
    Ctx x = {0};
    const unsigned char good[] =
        "/// docs\n## docs\n-- line\n--[[ block ]]\n"
        "act main [] give Text { give \"a\\n\\r\\t\\\"\\\\z\" }\n";
    assert(!shera_lex(good, sizeof(good)-1, cb, &x, err, sizeof(err)));
    assert(x.n > 10 && !strcmp(x.last, "EOF") && x.saw_text);

    const unsigned char unicode_col[] = "\"é\" realm x";
    memset(&x, 0, sizeof(x));
    assert(!shera_lex(unicode_col, sizeof(unicode_col)-1, cb, &x, err, sizeof(err)));
    assert(x.saw_realm && x.realm_line == 1 && x.realm_col == 5);

    const unsigned char bad_utf8[] = {0xC0, 0xAF};
    memset(&x, 0, sizeof(x));
    assert(shera_lex(bad_utf8, sizeof(bad_utf8), cb, &x, err, sizeof(err)));
    assert(strstr(err, "invalid UTF-8 input"));

    const unsigned char raw_newline[] = "\"a\nb\"";
    assert(shera_lex(raw_newline, sizeof(raw_newline)-1, cb, &x, err, sizeof(err)));
    assert(strstr(err, "raw newline in string literal"));

    const unsigned char bad_escape[] = "\"a\\q\"";
    assert(shera_lex(bad_escape, sizeof(bad_escape)-1, cb, &x, err, sizeof(err)));
    assert(strstr(err, "invalid string escape"));

    const unsigned char unterminated[] = "\"unterminated";
    assert(shera_lex(unterminated, sizeof(unterminated)-1, cb, &x, err, sizeof(err)));
    assert(strstr(err, "unterminated string"));

    const unsigned char block[] = "--[[ never closed";
    assert(shera_lex(block, sizeof(block)-1, cb, &x, err, sizeof(err)));
    assert(strstr(err, "unterminated block comment"));

    unsigned char *large = malloc(1024u * 1024u + 1u);
    assert(large != NULL);
    memset(large, ' ', 1024u * 1024u + 1u);
    assert(shera_lex(large, 1024u * 1024u + 1u, cb, &x, err, sizeof(err)));
    assert(strstr(err, "source exceeds 1 MiB"));
    free(large);

    puts("native lexer assertions: PASS (8 groups)");
    return 0;
}
