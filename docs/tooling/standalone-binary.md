# Standalone native toolchain binary

## Artifact identity

The B7 toolchain executable is `dist/shera`. It is a separate deliverable from program artifacts produced by `shera build-native`.

B7 CI evidence (Linux x86-64, Runner #922):

- Size: **6,751,568 bytes**.
- `file`:
```text
/home/runner/work/Shera/Shera/dist/shera: ELF 64-bit LSB executable, x86-64, version 1 (GNU/Linux), statically linked, BuildID[sha1]=c114283944cb00dce7bbc6aae429d4bf8576d228, for GNU/Linux 3.2.0, stripped
```
- `ldd`:
```text
not a dynamic executable
```

The executable is statically linked. This property applies only to the B7 toolchain binary; it does not imply that native program executables are static.

## Commands

```sh
./dist/shera version
./dist/shera pkg verify Shera.pkg.json public-key.pem [source.sx]
./dist/shera pkg canonicalize Shera.pkg.json
./dist/shera test tests/fixtures/canonical_json/standalone-acceptance-suite.json
```

`pkg verify` authenticates the Ed25519 signature and enforces the native trust budget. The optional source path is checked against `source_hash`. `pkg canonicalize` writes canonical JSON bytes. `test` executes the native manifest-driven acceptance cases. These are the native binary's supported commands, not a claim that the complete Shera CLI is self-hosted.

## BUILD dependencies

`native/build.sh` requires:

- A C compiler and linker capable of producing a static Linux executable.
- The system OpenSSL development package providing **system `libcrypto.a`** and headers.
- The `openssl` command reporting the pinned version **3.5.5**.
- `strip`.
- System development archives for jitterentropy, zlib, zstd, `libdl`, pthread, and libm.
- The repository-vendored json-c C sources and headers under `third_party/json-c`.

The build script resolves `libcrypto.a` through `$CC -print-file-name=libcrypto.a` and links it statically. OpenSSL source is **not vendored**: `third_party/openssl/` contains only `LICENSE.txt`. The repository does not contain a vendored OpenSSL 3.0.13 source tree. The crypto source is supplied by the build host's OpenSSL 3.5.5 development package.

## RUNTIME dependencies

The B7 Linux artifact has no dynamic runtime library dependencies according to `ldd` (`not a dynamic executable`). The static executable includes the selected static libraries at link time. Normal operating-system facilities and kernel ABI remain platform requirements; static linking does not make the binary portable across arbitrary Linux distributions, architectures, or kernel environments.

## Portability boundary

The build is intentionally pinned to **OpenSSL 3.5.5**. `native/build.sh` rejects other OpenSSL versions. A different host OpenSSL version is not silently accepted: changing the pin requires a separate compatibility and reproducibility review. json-c is vendored; OpenSSL is not.

The standalone toolchain executable remains a Linux x86-64 artifact in this evidence set. Cross-platform portability is not claimed.