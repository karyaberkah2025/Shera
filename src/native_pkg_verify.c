/*
 * Shera package trust PoC.
 *
 * Native trust-budget evaluator over a parsed JSON manifest. This PoC uses
 * json-c for bounded JSON parsing. Ed25519 verification is deliberately NOT
 * claimed here; public_key.pem is checked for readability only.
 *
 * Policy: mutation_score >= 0.80 and fail closed on UNKNOWN/BREACH in every
 * listed realm. Treating every realm as critical is conservative until the
 * manifest/policy schema carries an authenticated critical-realm policy.
 */
#include <errno.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <json-c/json.h>

#define MAX_MANIFEST_BYTES (1024U * 1024U)
#define MIN_MUTATION_SCORE 0.80

static int read_file(const char *path, char **buffer, size_t *length) {
    FILE *file = fopen(path, "rb");
    long size;
    char *data;
    if (!file) {
        fprintf(stderr, "cannot open %s: %s\n", path, strerror(errno));
        return 0;
    }
    if (fseek(file, 0, SEEK_END) != 0 || (size = ftell(file)) < 0 ||
        (unsigned long)size > MAX_MANIFEST_BYTES || fseek(file, 0, SEEK_SET) != 0) {
        fprintf(stderr, "invalid or oversized input: %s\n", path);
        fclose(file);
        return 0;
    }
    data = (char *)malloc((size_t)size + 1U);
    if (!data) {
        fclose(file);
        fprintf(stderr, "out of memory\n");
        return 0;
    }
    if (fread(data, 1U, (size_t)size, file) != (size_t)size || ferror(file)) {
        fprintf(stderr, "cannot read %s\n", path);
        free(data);
        fclose(file);
        return 0;
    }
    data[size] = '\0';
    fclose(file);
    *buffer = data;
    *length = (size_t)size;
    return 1;
}

static struct json_object *required_member(struct json_object *object,
                                           const char *key,
                                           enum json_type expected) {
    struct json_object *value = NULL;
    if (!json_object_is_type(object, json_type_object) ||
        !json_object_object_get_ex(object, key, &value) ||
        !json_object_is_type(value, expected)) {
        fprintf(stderr, "manifest field '%s' is missing or has wrong type\n", key);
        return NULL;
    }
    return value;
}

static int verify_manifest(struct json_object *root) {
    struct json_object *score_value;
    struct json_object *summary;
    struct json_object *realms;
    double score;
    size_t index;

    if (!json_object_is_type(root, json_type_object)) {
        fprintf(stderr, "manifest root must be an object\n");
        return 1;
    }
    score_value = required_member(root, "mutation_score", json_type_double);
    if (!score_value) {
        /* JSON-C may represent integral JSON numbers as int. */
        if (!json_object_object_get_ex(root, "mutation_score", &score_value) ||
            (!json_object_is_type(score_value, json_type_int) &&
             !json_object_is_type(score_value, json_type_double))) {
            fprintf(stderr, "mutation_score must be numeric\n");
            return 1;
        }
    }
    score = json_object_get_double(score_value);
    if (!isfinite(score) || score < 0.0 || score > 1.0) {
        fprintf(stderr, "mutation_score must be finite and in [0,1]\n");
        return 1;
    }
    if (score < MIN_MUTATION_SCORE) {
        fprintf(stderr, "TRUST REJECTED: mutation_score %.6f is below %.2f\n",
                score, MIN_MUTATION_SCORE);
        return 1;
    }

    summary = required_member(root, "obligations_summary", json_type_object);
    if (!summary) return 1;
    realms = required_member(summary, "realms", json_type_array);
    if (!realms) return 1;

    for (index = 0; index < json_object_array_length(realms); ++index) {
        struct json_object *realm_record = json_object_array_get_idx(realms, index);
        struct json_object *realm_name;
        struct json_object *counts;
        struct json_object *unknown;
        struct json_object *breach;
        const char *name;

        realm_name = required_member(realm_record, "realm", json_type_string);
        counts = required_member(realm_record, "by_verdict", json_type_object);
        if (!realm_name || !counts) return 1;
        name = json_object_get_string(realm_name);
        if (!name || name[0] == '\0') {
            fprintf(stderr, "realm name must not be empty\n");
            return 1;
        }
        unknown = required_member(counts, "UNKNOWN", json_type_int);
        breach = required_member(counts, "BREACH", json_type_int);
        if (!unknown || !breach) return 1;
        if (json_object_get_int64(unknown) < 0 || json_object_get_int64(breach) < 0) {
            fprintf(stderr, "verdict counts must not be negative\n");
            return 1;
        }
        if (json_object_get_int64(unknown) > 0) {
            fprintf(stderr, "TRUST REJECTED: UNKNOWN obligation in realm '%s'\n", name);
            return 1;
        }
        if (json_object_get_int64(breach) > 0) {
            fprintf(stderr, "TRUST REJECTED: BREACH obligation in realm '%s'\n", name);
            return 1;
        }
    }

    puts("TRUST ACCEPTED: native manifest policy checks passed");
    return 0;
}

int main(int argc, char **argv) {
    char *manifest_text = NULL;
    char *key_text = NULL;
    size_t manifest_length = 0U, key_length = 0U;
    struct json_tokener *tokener = NULL;
    struct json_object *root = NULL;
    enum json_tokener_error parse_error;
    size_t parsed_length;
    int result;

    if (argc != 3) {
        fprintf(stderr, "usage: %s Shera.pkg.json public_key.pem\n", argv[0]);
        return 2;
    }
    if (!read_file(argv[1], &manifest_text, &manifest_length) ||
        !read_file(argv[2], &key_text, &key_length)) {
        free(manifest_text);
        free(key_text);
        return 2;
    }
    /* Prevent silently accepting an empty key path; signature verification is
       intentionally deferred and this file is NOT treated as authenticated. */
    if (key_length == 0U) {
        fprintf(stderr, "public key file is empty (Ed25519 verification is not implemented)\n");
        free(manifest_text);
        free(key_text);
        return 2;
    }

    tokener = json_tokener_new();
    if (!tokener) {
        free(manifest_text);
        free(key_text);
        return 2;
    }
    json_tokener_set_flags(tokener, JSON_TOKENER_STRICT);
    root = json_tokener_parse_ex(tokener, manifest_text, (int)manifest_length);
    parse_error = json_tokener_get_error(tokener);
    parsed_length = json_tokener_get_parse_end(tokener);
    while (parsed_length < manifest_length &&
           (manifest_text[parsed_length] == ' ' || manifest_text[parsed_length] == '\n' ||
            manifest_text[parsed_length] == '\r' || manifest_text[parsed_length] == '\t')) {
        ++parsed_length;
    }
    if (parse_error != json_tokener_success || !root || parsed_length != manifest_length) {
        fprintf(stderr, "invalid JSON manifest: %s\n", json_tokener_error_desc(parse_error));
        if (root) json_object_put(root);
        json_tokener_free(tokener);
        free(manifest_text);
        free(key_text);
        return 1;
    }

    result = verify_manifest(root);
    json_object_put(root);
    json_tokener_free(tokener);
    free(manifest_text);
    free(key_text);
    return result;
}
