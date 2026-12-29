#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

/*
 * Minimal FFI implementation used by the F4 acceptance example.
 * The optional marker is test instrumentation: it records an actual C call
 * so the acceptance test can prove an ask failure happens before this function.
 */
int32_t ffi_external_hash(int32_t data) {
    const char *marker = getenv("SHERA_FFI_CALL_MARKER");
    if (marker != NULL && marker[0] != '\0') {
        FILE *stream = fopen(marker, "a");
        if (stream != NULL) {
            fputs("called\n", stream);
            fclose(stream);
        }
    }
    return data % 97;
}
