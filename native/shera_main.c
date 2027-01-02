#include <stdio.h>
#include <string.h>

int shera_pkg_verify_main(int argc, char **argv);
int shera_acceptance_runner_main(int argc, char **argv);

static int usage(void) {
    fprintf(stderr,
        "usage: shera {pkg verify <manifest> <pubkey> [source] | "
        "pkg canonicalize <manifest> | test <suite.json> | version}\n");
    return 2;
}

int main(int argc, char **argv) {
    if (argc == 2 && strcmp(argv[1], "version") == 0) {
        puts("Shera 0.3.1 (standalone static native)");
        return 0;
    }
    if (argc >= 3 && strcmp(argv[1], "pkg") == 0) {
        if (strcmp(argv[2], "verify") == 0) {
            char *mapped[5];
            if (argc != 5 && argc != 6) return usage();
            mapped[0] = argv[0];
            mapped[1] = argv[3];
            mapped[2] = argv[4];
            mapped[3] = argc == 6 ? argv[5] : NULL;
            mapped[4] = NULL;
            return shera_pkg_verify_main(argc - 2, mapped);
        }
        if (strcmp(argv[2], "canonicalize") == 0) {
            char *mapped[3];
            if (argc != 4) return usage();
            mapped[0] = argv[0];
            mapped[1] = "--canonicalize";
            mapped[2] = argv[3];
            return shera_pkg_verify_main(3, mapped);
        }
    }
    if (argc == 3 && strcmp(argv[1], "test") == 0) {
        char *mapped[2] = {argv[0], argv[2]};
        return shera_acceptance_runner_main(2, mapped);
    }
    return usage();
}
