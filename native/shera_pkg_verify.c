/*
 * Shera package verifier: native JSON trust checks authenticated by Ed25519.
 * Dependencies: json-c and OpenSSL libcrypto (EVP; no handwritten crypto).
 */
#include <errno.h>
#include <math.h>
#include <locale.h>
#include <openssl/evp.h>
#include <openssl/pem.h>
#include <openssl/sha.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <json-c/json.h>

#define MAX_MANIFEST_BYTES (1024U * 1024U)
#define MIN_MUTATION_SCORE 0.80

static int read_file(const char *path, char **buffer, size_t *length) {
    FILE *file = fopen(path, "rb"); long size; char *data;
    if (!file) { fprintf(stderr, "cannot open %s: %s\n", path, strerror(errno)); return 0; }
    if (fseek(file, 0, SEEK_END) || (size = ftell(file)) < 0 ||
        (unsigned long)size > MAX_MANIFEST_BYTES || fseek(file, 0, SEEK_SET)) {
        fprintf(stderr, "invalid or oversized input: %s\n", path); fclose(file); return 0;
    }
    data = malloc((size_t)size + 1U);
    if (!data) { fclose(file); fprintf(stderr, "out of memory\n"); return 0; }
    if (fread(data, 1U, (size_t)size, file) != (size_t)size || ferror(file)) {
        fprintf(stderr, "cannot read %s\n", path); free(data); fclose(file); return 0;
    }
    data[size] = '\0'; fclose(file); *buffer = data; *length = (size_t)size; return 1;
}

static int key_compare(const void *left, const void *right) {
    const char *const *a = left, *const *b = right; return strcmp(*a, *b);
}

static int put_zeros(char **out, size_t *remaining, int n) {
    if (n < 0 || (size_t)n >= *remaining) return 0;
    memset(*out, '0', (size_t)n);
    *out += n;
    *remaining -= (size_t)n;
    **out = '\0';
    return 1;
}

/* Rebuild objects in lexicographic key order. NULL is a valid json-c value for JSON null. */
static int canonical_copy(struct json_object *value, struct json_object **out) {
    enum json_type type;
    /* json-c represents JSON null with a NULL object pointer. */
    if (value == NULL) { *out = NULL; return 1; }
    type = json_object_get_type(value);
    *out = NULL;
    if (type == json_type_object) {
        size_t count = json_object_object_length(value), i = 0U;
        const char **keys = calloc(count ? count : 1U, sizeof(*keys));
        struct json_object *copy = json_object_new_object(), *child;
        if (!keys || !copy) { free(keys); if (copy) json_object_put(copy); return 0; }
        json_object_object_foreach(value, key, item) { (void)item; keys[i++] = key; }
        qsort(keys, count, sizeof(*keys), key_compare);
        for (i = 0U; i < count; ++i) {
            struct json_object *nested = NULL;
            if (!json_object_object_get_ex(value, keys[i], &child) ||
                !canonical_copy(child, &nested) ||
                json_object_object_add(copy, keys[i], nested) != 0) {
                if (nested) json_object_put(nested);
                free(keys); json_object_put(copy); return 0;
            }
        }
        free(keys); *out = copy; return 1;
    }
    if (type == json_type_double) {
        char scientific[64], digits[32], canonical[128];
        double original = json_object_get_double(value);
        int precision, exponent = 0, digit_count = 0, decimal_point;
        const char *cursor; char *end = NULL;
        if (!isfinite(original)) return 0;
        if (original == 0.0) {
            const char *zero = signbit(original) ? "-0.0" : "0.0";
            *out = json_object_new_double_s(original, zero); return *out != NULL;
        }
        for (precision = 1; precision <= 17; ++precision) {
            double roundtrip;
            int written = snprintf(scientific, sizeof(scientific), "%.*e", precision - 1, original);
            if (written <= 0 || (size_t)written >= sizeof(scientific)) return 0;
            roundtrip = strtod(scientific, &end);
            if (!end || *end != '\0') return 0;
            if (roundtrip == original) break;
        }
        if (precision > 17) return 0;
        cursor = scientific;
        if (*cursor == '-' || *cursor == '+') ++cursor;
        for (; *cursor && *cursor != 'e' && *cursor != 'E'; ++cursor) {
            if (*cursor >= '0' && *cursor <= '9') {
                if (digit_count >= (int)sizeof(digits) - 1) return 0;
                digits[digit_count++] = *cursor;
            }
        }
        if (!digit_count || (*cursor != 'e' && *cursor != 'E')) return 0;
        exponent = (int)strtol(cursor + 1, &end, 10);
        if (!end || *end != '\0') return 0;
        while (digit_count > 1 && digits[digit_count - 1] == '0') --digit_count;
        digits[digit_count] = '\0';
        decimal_point = exponent + 1;
        {
            char *outp = canonical; size_t remaining = sizeof(canonical); int n;
            if (signbit(original)) { *outp++ = '-'; --remaining; }
            if (decimal_point <= -4 || decimal_point > 16) {
                *outp++ = digits[0]; --remaining;
                if (digit_count > 1) {
                    n = snprintf(outp, remaining, ".%.*s", digit_count - 1, digits + 1);
                    if (n < 0 || (size_t)n >= remaining) return 0;
                    outp += n; remaining -= (size_t)n;
                }
                n = snprintf(outp, remaining, "e%c%02d", exponent < 0 ? '-' : '+', exponent < 0 ? -exponent : exponent);
                if (n < 0 || (size_t)n >= remaining) return 0;
            } else if (decimal_point <= 0) {
                n = snprintf(outp, remaining, "0.");
                if (n < 0 || (size_t)n >= remaining) return 0;
                outp += n; remaining -= (size_t)n;
                if (!put_zeros(&outp, &remaining, -decimal_point)) return 0;
                n = snprintf(outp, remaining, "%s", digits);
                if (n < 0 || (size_t)n >= remaining) return 0;
            } else if (decimal_point >= digit_count) {
                n = snprintf(outp, remaining, "%s", digits);
                if (n < 0 || (size_t)n >= remaining) return 0;
                outp += n; remaining -= (size_t)n;
                if (!put_zeros(&outp, &remaining, decimal_point - digit_count)) return 0;
                n = snprintf(outp, remaining, ".0");
                if (n < 0 || (size_t)n >= remaining) return 0;
            } else {
                n = snprintf(outp, remaining, "%.*s.%s", decimal_point, digits, digits + decimal_point);
                if (n < 0 || (size_t)n >= remaining) return 0;
            }
        }
        *out = json_object_new_double_s(original, canonical); return *out != NULL;
    }
    if (type == json_type_array) {
        size_t i, count = json_object_array_length(value);
        struct json_object *copy = json_object_new_array();
        if (!copy) return 0;
        for (i = 0U; i < count; ++i) {
            struct json_object *nested = NULL;
            struct json_object *item = json_object_array_get_idx(value, i);
            if (!canonical_copy(item, &nested) || json_object_array_add(copy, nested) != 0) {
                if (nested) json_object_put(nested);
                json_object_put(copy); return 0;
            }
        }
        *out = copy; return 1;
    }
    *out = json_object_get(value); return 1;
}

static int decode_signature(const char *encoded, unsigned char signature[64]) {
    size_t length = strlen(encoded); int decoded;
    unsigned char temporary[66];
    if (length != 88U || encoded[86] != '=' || encoded[87] != '=') return 0;
    decoded = EVP_DecodeBlock(temporary, (const unsigned char *)encoded, (int)length);
    if (decoded != 66) return 0;
    memcpy(signature, temporary, 64U);
    return 1;
}


static void skip_json_ws(const char **p) {
    while (**p == ' ' || **p == '\n' || **p == '\r' || **p == '\t') ++(*p);
}
static int is_hex_digit(char c) {
    return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
}
static const char *json_string_end(const char *p) {
    const unsigned char *q = (const unsigned char *)p + 1;
    while (*q) {
        if (*q == '"') return (const char *)q + 1;
        if (*q < 0x20U) return NULL;
        if (*q == '\\') {
            ++q;
            if (*q == '"' || *q == '\\' || *q == '/' || *q == 'b' ||
                *q == 'f' || *q == 'n' || *q == 'r' || *q == 't') {
                ++q;
                continue;
            }
            if (*q == 'u') {
                int i;
                ++q;
                for (i = 0; i < 4; ++i, ++q) if (!is_hex_digit((char)*q)) return NULL;
                continue;
            }
            return NULL;
        }
        ++q;
    }
    return NULL;
}
static char *decode_json_key(const char *start, const char *end) {
    struct json_tokener *tokener = json_tokener_new();
    struct json_object *value;
    const char *decoded;
    char *copy;
    size_t length;
    if (!tokener) return NULL;
    value = json_tokener_parse_ex(tokener, start, (int)(end - start));
    if (json_tokener_get_error(tokener) != json_tokener_success ||
        !value || !json_object_is_type(value, json_type_string)) {
        if (value) json_object_put(value);
        json_tokener_free(tokener);
        return NULL;
    }
    decoded = json_object_get_string(value);
    length = strlen(decoded);
    copy = malloc(length + 1U);
    if (copy) memcpy(copy, decoded, length + 1U);
    json_object_put(value);
    json_tokener_free(tokener);
    return copy;
}
static void free_json_keys(char **keys, size_t count) {
    size_t index;
    for (index = 0U; index < count; ++index) free(keys[index]);
    free(keys);
}
static int scan_json_value(const char **p);
static int scan_json_object(const char **p) {
    char **keys = NULL;
    size_t count = 0U, capacity = 0U, index;
    ++(*p);
    skip_json_ws(p);
    if (**p == '}') { ++(*p); return 1; }
    for (;;) {
        const char *start, *end;
        char *key;
        if (**p != '"') goto invalid;
        start = *p;
        end = json_string_end(start);
        if (!end) goto invalid;
        key = decode_json_key(start, end);
        if (!key) goto invalid;
        for (index = 0U; index < count; ++index) {
            if (strcmp(keys[index], key) == 0) {
                free(key);
                free_json_keys(keys, count);
                fprintf(stderr, "TRUST REJECTED: duplicate keys in manifest\n");
                return 0;
            }
        }
        if (count == capacity) {
            size_t next_capacity = capacity ? capacity * 2U : 8U;
            char **grown = realloc(keys, next_capacity * sizeof(*keys));
            if (!grown) { free(key); goto invalid; }
            keys = grown;
            capacity = next_capacity;
        }
        keys[count++] = key;
        *p = end;
        skip_json_ws(p);
        if (**p != ':') goto invalid;
        ++(*p);
        skip_json_ws(p);
        if (!scan_json_value(p)) goto invalid;
        skip_json_ws(p);
        if (**p == '}') { ++(*p); break; }
        if (**p != ',') goto invalid;
        ++(*p);
        skip_json_ws(p);
    }
    free_json_keys(keys, count);
    return 1;
invalid:
    free_json_keys(keys, count);
    return 0;
}
static int scan_json_number(const char **p) {
    const char *q = *p;
    if (*q == '-') ++q;
    if (*q == '0') {
        ++q;
        if (*q >= '0' && *q <= '9') return 0;
    } else {
        if (*q < '1' || *q > '9') return 0;
        while (*q >= '0' && *q <= '9') ++q;
    }
    if (*q == '.') {
        ++q;
        if (*q < '0' || *q > '9') return 0;
        while (*q >= '0' && *q <= '9') ++q;
    }
    if (*q == 'e' || *q == 'E') {
        ++q;
        if (*q == '+' || *q == '-') ++q;
        if (*q < '0' || *q > '9') return 0;
        while (*q >= '0' && *q <= '9') ++q;
    }
    if (*q && *q != ',' && *q != ']' && *q != '}' &&
        *q != ' ' && *q != '\n' && *q != '\r' && *q != '\t') return 0;
    *p = q;
    return 1;
}
static int scan_json_value(const char **p) {
    skip_json_ws(p);
    if (**p == '{') return scan_json_object(p);
    if (**p == '[') {
        ++(*p);
        skip_json_ws(p);
        if (**p == ']') { ++(*p); return 1; }
        for (;;) {
            if (!scan_json_value(p)) return 0;
            skip_json_ws(p);
            if (**p == ']') { ++(*p); return 1; }
            if (**p != ',') return 0;
            ++(*p);
        }
    }
    if (**p == '"') {
        const char *end = json_string_end(*p);
        if (!end) return 0;
        *p = end;
        return 1;
    }
    if (**p == 't' && strncmp(*p, "true", 4) == 0) *p += 4;
    else if (**p == 'f' && strncmp(*p, "false", 5) == 0) *p += 5;
    else if (**p == 'n' && strncmp(*p, "null", 4) == 0) *p += 4;
    else if (**p == '-' || (**p >= '0' && **p <= '9')) {
        if (!scan_json_number(p)) return 0;
    } else return 0;
    return !(**p && **p != ',' && **p != ']' && **p != '}' &&
             **p != ' ' && **p != '\n' && **p != '\r' && **p != '\t');
}
static int reject_duplicate_keys(const char *json) {
    const char *p = json;
    int ok = scan_json_value(&p);
    skip_json_ws(&p);
    return ok && *p == '\0';
}
static int verify_source_hash(struct json_object *root, const char *source_path) {
    struct json_object *field = NULL;
    const char *expected;
    FILE *file;
    EVP_MD_CTX *context;
    unsigned char buffer[16384], digest[EVP_MAX_MD_SIZE];
    unsigned int digest_length = 0U;
    size_t count, index;
    char actual[65];
    if (!json_object_object_get_ex(root, "source_hash", &field) ||
        !json_object_is_type(field, json_type_string)) goto mismatch;
    expected = json_object_get_string(field);
    file = fopen(source_path, "rb");
    if (!file) goto mismatch;
    context = EVP_MD_CTX_new();
    if (!context || EVP_DigestInit_ex(context, EVP_sha256(), NULL) != 1) {
        if (context) EVP_MD_CTX_free(context);
        fclose(file);
        fprintf(stderr, "source hash computation failed\n");
        return 0;
    }
    while ((count = fread(buffer, 1U, sizeof(buffer), file)) > 0U) {
        if (EVP_DigestUpdate(context, buffer, count) != 1) {
            EVP_MD_CTX_free(context);
            fclose(file);
            fprintf(stderr, "source hash computation failed\n");
            return 0;
        }
    }
    if (ferror(file) || EVP_DigestFinal_ex(context, digest, &digest_length) != 1 ||
        digest_length != 32U) {
        EVP_MD_CTX_free(context);
        fclose(file);
        fprintf(stderr, "source hash computation failed\n");
        return 0;
    }
    EVP_MD_CTX_free(context);
    fclose(file);
    for (index = 0U; index < 32U; ++index) {
        snprintf(actual + index * 2U, 3U, "%02x", digest[index]);
    }
    actual[64] = '\0';
    if (strcmp(actual, expected) != 0) goto mismatch;
    return 1;
mismatch:
    fprintf(stderr, "TRUST REJECTED: source_hash mismatch\n");
    return 0;
}

static int verify_ed25519(struct json_object *root, const char *key_path) {
    struct json_object *envelope = NULL, *algorithm = NULL, *key_id = NULL, *signature_value = NULL;
    struct json_object *payload = NULL;
    FILE *key_file = NULL; EVP_PKEY *key = NULL; EVP_MD_CTX *context = NULL;
    unsigned char public_key[32], digest[SHA256_DIGEST_LENGTH], signature[64];
    size_t public_length = sizeof(public_key);
    const char *algorithm_text, *key_id_text, *signature_text, *canonical;
    int result = 0;
    if (!json_object_object_get_ex(root, "signature", &envelope) ||
        !json_object_is_type(envelope, json_type_object) ||
        !json_object_object_get_ex(envelope, "algorithm", &algorithm) ||
        !json_object_object_get_ex(envelope, "key_id", &key_id) ||
        !json_object_object_get_ex(envelope, "value", &signature_value) ||
        !json_object_is_type(algorithm, json_type_string) ||
        !json_object_is_type(key_id, json_type_string) ||
        !json_object_is_type(signature_value, json_type_string)) goto rejected;
    algorithm_text = json_object_get_string(algorithm);
    key_id_text = json_object_get_string(key_id);
    signature_text = json_object_get_string(signature_value);
    if (strcmp(algorithm_text, "Ed25519") != 0 || !decode_signature(signature_text, signature)) goto rejected;

    key_file = fopen(key_path, "rb");
    if (!key_file) { fprintf(stderr, "cannot open public key %s: %s\n", key_path, strerror(errno)); goto rejected; }
    key = PEM_read_PUBKEY(key_file, NULL, NULL, NULL);
    fclose(key_file); key_file = NULL;
    if (!key || EVP_PKEY_base_id(key) != EVP_PKEY_ED25519 ||
        EVP_PKEY_get_raw_public_key(key, public_key, &public_length) != 1 || public_length != 32U) goto rejected;
    SHA256(public_key, sizeof(public_key), digest);
    {
        char expected[SHA256_DIGEST_LENGTH * 2U + 1U]; size_t i;
        for (i = 0U; i < SHA256_DIGEST_LENGTH; ++i) snprintf(expected + i * 2U, 3U, "%02x", digest[i]);
        if (strcmp(expected, key_id_text) != 0) {
            fprintf(stderr, "TRUST REJECTED: public key id mismatch\n");
            goto rejected;
        }
    }

    payload = json_object_new_object();
    if (!payload) goto rejected;
    json_object_object_foreach(root, member, member_value) {
        if (strcmp(member, "signature") != 0) {
            struct json_object *copy = json_object_get(member_value);
            if (json_object_object_add(payload, member, copy) != 0) { json_object_put(copy); goto rejected; }
        }
    }
    {
        struct json_object *ordered = NULL;
        if (!canonical_copy(payload, &ordered)) goto rejected;
        canonical = json_object_to_json_string_ext(ordered, JSON_C_TO_STRING_PLAIN | JSON_C_TO_STRING_NOSLASHESCAPE);
        context = EVP_MD_CTX_new();
        if (canonical && context &&
            EVP_DigestVerifyInit(context, NULL, NULL, NULL, key) == 1 &&
            EVP_DigestVerify(context, signature, sizeof(signature),
                             (const unsigned char *)canonical, strlen(canonical)) == 1) result = 1;
        json_object_put(ordered);
    }
    if (!result) {
        fprintf(stderr, "TRUST REJECTED: Ed25519 signature mismatch\n");
        goto rejected;
    }
    json_object_put(payload); EVP_MD_CTX_free(context); EVP_PKEY_free(key); return 1;

rejected:
    fprintf(stderr, "TRUST REJECTED: invalid signature\n");
    if (key_file) fclose(key_file);
    if (payload) json_object_put(payload);
    if (context) EVP_MD_CTX_free(context);
    if (key) EVP_PKEY_free(key);
    return 0;
}

static struct json_object *required_member(struct json_object *object, const char *key, enum json_type expected) {
    struct json_object *value = NULL;
    if (!json_object_is_type(object, json_type_object) ||
        !json_object_object_get_ex(object, key, &value) || !json_object_is_type(value, expected)) {
        fprintf(stderr, "manifest field '%s' is missing or has wrong type\n", key); return NULL;
    }
    return value;
}

static int verify_manifest(struct json_object *root) {
    struct json_object *score_value, *summary, *realms; double score; size_t index;
    if (!json_object_is_type(root, json_type_object)) { fprintf(stderr, "manifest root must be an object\n"); return 1; }
    score_value = required_member(root, "mutation_score", json_type_double);
    if (!score_value && (!json_object_object_get_ex(root, "mutation_score", &score_value) ||
        (!json_object_is_type(score_value, json_type_int) && !json_object_is_type(score_value, json_type_double)))) {
        fprintf(stderr, "mutation_score must be numeric\n"); return 1;
    }
    score = json_object_get_double(score_value);
    if (!isfinite(score) || score < 0.0 || score > 1.0) { fprintf(stderr, "mutation_score must be finite and in [0,1]\n"); return 1; }
    if (score < MIN_MUTATION_SCORE) { fprintf(stderr, "TRUST REJECTED: mutation_score %.6f is below %.2f\n", score, MIN_MUTATION_SCORE); return 1; }
    summary = required_member(root, "obligations_summary", json_type_object);
    if (!summary) return 1;
    realms = required_member(summary, "realms", json_type_array);
    if (!realms) return 1;
    for (index = 0U; index < json_object_array_length(realms); ++index) {
        struct json_object *record = json_object_array_get_idx(realms, index);
        struct json_object *realm = required_member(record, "realm", json_type_string);
        struct json_object *counts = required_member(record, "by_verdict", json_type_object);
        struct json_object *unknown, *breach; const char *name;
        if (!realm || !counts) return 1;
        name = json_object_get_string(realm);
        unknown = required_member(counts, "UNKNOWN", json_type_int);
        breach = required_member(counts, "BREACH", json_type_int);
        if (!name || !name[0] || !unknown || !breach ||
            json_object_get_int64(unknown) < 0 || json_object_get_int64(breach) < 0) return 1;
        if (json_object_get_int64(unknown) > 0) { fprintf(stderr, "TRUST REJECTED: UNKNOWN obligation in realm '%s'\n", name); return 1; }
        if (json_object_get_int64(breach) > 0) { fprintf(stderr, "TRUST REJECTED: BREACH obligation in realm '%s'\n", name); return 1; }
    }
    puts("TRUST ACCEPTED: Ed25519 signature and native trust budget passed"); return 0;
}

static int canonicalize_manifest(const char *path) {
    char *input = NULL;
    size_t length = 0U, parsed;
    struct json_tokener *tokener;
    struct json_object *root = NULL, *payload = NULL, *ordered = NULL;
    enum json_tokener_error error;
    const char *serialized;
    int result = 1;
    if (!read_file(path, &input, &length)) return 2;
    tokener = json_tokener_new();
    if (!tokener) { free(input); return 2; }
    json_tokener_set_flags(tokener, JSON_TOKENER_VALIDATE_UTF8);
    /* json-c needs the terminating NUL to complete top-level scalar tokens. */
    root = json_tokener_parse_ex(tokener, input, (int)(length + 1U));
    error = json_tokener_get_error(tokener);
    parsed = json_tokener_get_parse_end(tokener);
    while (parsed < length && (input[parsed] == ' ' || input[parsed] == '\n' ||
           input[parsed] == '\r' || input[parsed] == '\t')) ++parsed;
    if (error != json_tokener_success || parsed != length) {
        size_t offset = parsed < length ? parsed : length;
        size_t begin = offset > 12U ? offset - 12U : 0U;
        size_t end = offset + 12U < length ? offset + 12U : length;
        size_t pos;
        fprintf(stderr, "canonicalize: strict JSON parse failed: %s at byte %zu; context=",
                json_tokener_error_desc(error), offset);
        for (pos = begin; pos < end; ++pos) fprintf(stderr, "%02x", (unsigned char)input[pos]);
        fputc('\n', stderr);
        goto done;
    }
    if (!reject_duplicate_keys(input)) {
        fprintf(stderr, "canonicalize: scanner rejected JSON or found duplicate keys\n");
        goto done;
    }
    if (root != NULL && json_object_is_type(root, json_type_object)) {
        /* Signature is an envelope, not part of the canonical signed payload. */
        payload = json_object_new_object();
        if (!payload) { fprintf(stderr, "canonicalize: payload allocation failed\\n"); goto done; }
        json_object_object_foreach(root, key, value) {
            if (strcmp(key, "signature") != 0) {
                struct json_object *copy = json_object_get(value);
                if (json_object_object_add(payload, key, copy) != 0) {
                    json_object_put(copy);
                    goto done;
                }
            }
        }
        if (!canonical_copy(payload, &ordered)) { fprintf(stderr, "canonicalize: canonical copy failed\\n"); goto done; }
    } else if (!canonical_copy(root, &ordered)) {
        fprintf(stderr, "canonicalize: canonical copy failed\\n");
        goto done;
    }
    serialized = json_object_to_json_string_ext(
        ordered, JSON_C_TO_STRING_PLAIN | JSON_C_TO_STRING_NOSLASHESCAPE);
    if (!serialized) { fprintf(stderr, "canonicalize: serialization failed\n"); goto done; }
    if (fwrite(serialized, 1U, strlen(serialized), stdout) != strlen(serialized))
        goto done;
    result = 0;
done:
    if (ordered) json_object_put(ordered);
    if (payload) json_object_put(payload);
    if (root) json_object_put(root);
    json_tokener_free(tokener);
    free(input);
    return result;
}

int shera_pkg_verify_main(int argc, char **argv) {
    if (!setlocale(LC_NUMERIC, "C")) { fprintf(stderr, "cannot set C numeric locale\n"); return 2; }
    if (argc == 3 && strcmp(argv[1], "--canonicalize") == 0)
        return canonicalize_manifest(argv[2]);
    char *manifest = NULL; size_t length = 0U; struct json_tokener *tokener;
    struct json_object *root; enum json_tokener_error error; size_t parsed; int result;
    if (argc != 3 && argc != 4) { fprintf(stderr, "usage: %s Shera.pkg.json public_key.pem [source_file]\n", argv[0]); return 2; }
    if (!read_file(argv[1], &manifest, &length)) return 2;
    tokener = json_tokener_new();
    if (!tokener) { free(manifest); return 2; }
    json_tokener_set_flags(tokener, JSON_TOKENER_VALIDATE_UTF8);
    root = json_tokener_parse_ex(tokener, manifest, (int)length);
    error = json_tokener_get_error(tokener); parsed = json_tokener_get_parse_end(tokener);
    while (parsed < length && (manifest[parsed] == ' ' || manifest[parsed] == '\n' || manifest[parsed] == '\r' || manifest[parsed] == '\t')) ++parsed;
    if (error != json_tokener_success || !root || parsed != length) {
        fprintf(stderr, "invalid JSON manifest: %s\n", json_tokener_error_desc(error));
        if (root) json_object_put(root);
        json_tokener_free(tokener);
        free(manifest);
        return 1;
    }
    if (!reject_duplicate_keys(manifest)) { json_object_put(root); json_tokener_free(tokener); free(manifest); return 1; }
    /* Authenticate before reading or trusting any policy-bearing manifest field. */
    if (!verify_ed25519(root, argv[2])) result = 1;
    else if (argc == 4 && !verify_source_hash(root, argv[3])) result = 1;
    else result = verify_manifest(root);
    json_object_put(root); json_tokener_free(tokener); free(manifest); return result;
}
