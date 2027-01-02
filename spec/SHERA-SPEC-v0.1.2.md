# SHERA-SPEC-v0.1.2.md

**Nama Proyek**: Shera  
**Ekstensi File**: `.sx`  
**Versi Spesifikasi**: 0.1.2  
**Status**: Kontrak Implementasi Kanonik v0.1.2; menggantikan v0.1.1 untuk perubahan desain baru  
**Tanggal**: 28 Desember 2026  
**Pemilik Visi**: karyaberkah2025  
**Sifat Dokumen**: Mengikat. Setiap implementator (manusia atau AI) WAJIB tunduk pada dokumen ini.

---

## 0. ATURAN BACA UNTUK IMPLEMENTATOR (MANUSIA / AI)

1. Dokumen ini adalah **satu-satunya sumber kebenaran**. Jika kode bertentangan dengan dokumen ini, kode yang salah.
2. Bagian bertanda **[TERBUKTI]** sudah diuji nyata di sandbox. Bagian **[DESAIN]** belum dibangun. Bagian **[HIPOTESIS]** adalah taruhan yang wajib diukur, bukan diklaim.
3. **DILARANG** mengubah cakupan (scope) secara diam-diam. Perubahan apa pun wajib tercatat di `CHANGELOG-SPEC.md` dengan alasan.
4. **DILARANG** menulis angka kinerja di README tanpa hasil benchmark nyata dari repo. Semua angka target di dokumen ini berstatus TARGET.
5. **DILARANG** mengklaim fitur "belum pernah ada di dunia". Lihat Bab 3 (Prior Art Ledger).
6. Setiap contoh kode dalam dokumen ini WAJIB lolos parser/checker/verifier yang dibangun (golden tests, Bab 18).

---

## 1. IDENTITAS, TUJUAN, DAN BUKAN-TUJUAN

### 1.1 Definisi
Shera adalah **bahasa pemrograman baru** yang dirancang agar mudah dipahami dan dipelajari oleh **manusia maupun AI**, dengan empat syarat utama: **mudah, cepat, sangat aman, dan ringan**. Bahasa ini memiliki sintaks, tipe, kontrol alur, modul, dan model eksekusinya sendiri. Kontrak (`pact`) dan pemeriksaan deterministik adalah bagian dari mekanisme keselamatan Shera, bukan definisi tunggal atau batas tujuan bahasa. Setiap tindakan (`act`) dapat menyatakan kontraknya; toolchain memeriksa kontrak sesuai kemampuan verifier dan tidak boleh mengklaim bukti yang belum tersedia.

### 1.2 Empat Syarat Mutlak (dari pemilik visi)

Keamanan Shera mencakup deteksi bug otomatis bertingkat, penjelasan berbasis bukti, usulan perbaikan, dan verifikasi ulang. Semantik dan batas ABDR ditetapkan pada Bab 30; keberadaan desain tidak berarti seluruh tahap sudah diimplementasikan.
| Syarat | Definisi Operasional | Cara Diukur |
|---|---|---|
| **Mudah** | Dipahami dan dipelajari manusia maupun AI dengan aturan yang konsisten | Uji keterbacaan, tugas belajar manusia, dokumentasi, dan keberhasilan AI sebagai bukti tambahan (M2 opsional) |
| **Cepat** | Kompilasi inkremental cepat; runtime tanpa beban bukti | Rasio kerja ulang (M3), benchmark runtime |
| **Sangat Aman** | Kelas bug tertentu tertutup bukti; sisa kepercayaan tercatat; diagnosis dan perbaikan dapat diverifikasi | Bug tertangkap (M4), nol lubang diam-diam (M5), repair tervalidasi (M6) |
| **Ringan** | Beban verifikasi di compiler, bukan runtime; biner tanpa GC | Ukuran biner, alokasi per operasi |

### 1.3 Ruang Lingkup Implementasi v0.1 (bukan batas visi bahasa)
Implementasi awal memprioritaskan aturan validasi, matematika uang/harga, kebijakan akses, state-machine protokol, dan integritas save-state karena domain tersebut memberi kasus uji yang jelas untuk kontrak dan keselamatan. Prioritas implementasi ini **tidak** mendefinisikan Shera sebagai DSL khusus logika kritis dan **tidak** membatasi arah Shera sebagai bahasa pemrograman baru. Perluasan kemampuan bahasa tetap mengikuti versi spesifikasi dan acceptance tests yang eksplisit.

### 1.4 Jalur Pertumbuhan (bukan janji tanggal)
| Tahap | Sasaran | Prasyarat |
|---|---|---|
| v0.1 | Core bahasa berjalan: parser → checker → DSA → interpreter + alat audit. | Dokumen ini |
| v0.2 | Kuantifier, generics, borrowing/peminjaman untuk bond, dan proof bounds yang lebih luas. | Gate v0.1 hijau |
| v0.3 | Backend LLVM/native dan WASM untuk menghasilkan artefak executable pada target yang dinyatakan. | v0.2 stabil, semantik runtime terdefinisi, compiler/backend dan differential/integration tests |
| v0.4 | Optimasi runtime dan memori, concurrency dengan model data-race yang teruji, serta benchmark workload nyata. | v0.3 + stdlib dan benchmark reproducible |
| v1.0 | Self-hosting bertahap dan sistem operasi/kernel yang dibangun dengan Shera. | Horizon panjang; wajib ada bootable artifact dan system-level acceptance sebelum klaim kemampuan |

### 1.5 BUKAN-TUJUAN v0.1 (wajib ditulis di README)
- Bukan backend terverifikasi end-to-end.
- v0.1 belum mengklaim menggantikan Python/JavaScript/Rust; perbandingan kemampuan dan performa harus dibuktikan lewat benchmark yang setara.
- Bukan framework web atau engine game.
- Bukan tipe Float (sengaja ditunda: kompleksitas SMT floating-point).
- Bukan kuantifier `forall`/`exists` (ditunda ke v0.2).
- Bukan energy bounds (ditunda, riset).
- Bukan self-hosting.
- Bukan jaminan "lebih aman/cepat dari Rust" — belum ada bukti.

---


## 2. FILOSOFI: LIMA PRINSIP

1. **PACT-FIRST** — Setiap `act` adalah perjanjian. Pelanggaran = tolak kompilasi (pada tier yang sesuai).
2. **DETERMINISTIC** — Keputusan benar/salah berasal dari pembuktian matematis, bukan probabilitas AI.
3. **TRUST-ACCOUNTED** — Setiap titik kepercayaan (`assumed`, `foreign`, `budget`, artefak belum terverifikasi) dicatat dan bisa menggagalkan build.
4. **DUAL-VIEW** — Teks adalah sumber tunggal; graf semantik (SGR) adalah artefak turunan untuk konsumsi mesin/AI.
5. **BOUNDED-EXECUTION** — Batas resource dinyatakan eksplisit, dan **dibedakan tegas** antara yang dibuktikan statis dan yang dipantau runtime.

---

## 3. PRIOR ART & NOVELTY LEDGER (WAJIB, ANTI-KLAIM-PALSU)

| Komponen Shera | Prior Art (sudah ada) | Status Shera |
|---|---|---|
| `ask`/`vow` (pre/post-condition) | Hoare Logic (1969); Eiffel; SPARK Ada; Dafny; F* | **ADAPTASI** + kosakata baru |
| `bond` (linear/affine) | Linear Logic (Girard 1987); Clean; Rust ownership | **ADAPTASI** |
| `touch` (effect system) | Koka; Haskell; efek algebraic | **ADAPTASI** |
| DSA (SMT solving) | Z3; CVC5; Boogie; Why3 | **ADAPTASI** |
| Essence Hash | **Unison** content-addressed code (hash AST) | **ADAPTASI + EKSTENSI** (kanonisasi + kunci proof-cache) |
| Proof cache inkremental | **Dafny** fine-grained caching (Leino & Wüstholz 2015); verifySnapshots | **ADAPTASI + EKSTENSI** (kunci essence + tier-aware) |
| Tier verifikasi bertingkat | Gradual typing/verification (riset) | **ADAPTASI + SINTESIS** (kebijakan lowering + tag biner) |
| Proof-carrying binary | Proof-Carrying Code (Necula & Lee 1996) | **ADAPTASI** |
| Hitung permukaan tidak-aman | **cargo-geiger** (hitung `unsafe`) | **ADAPTASI + EKSTENSI** |
| Mutation testing | PIT; mutmut; cargo-mutants | **ADAPTASI** |
| **Mutation score terhadap KONTRAK + loop penguatan vow** | Tidak ditemukan sebagai loop compiler native pada bahasa mainstream | **SINTESIS INTEGRASI (unggulan utama)** |
| **Trust Ledger terpadu + gerbang CI** | cargo-geiger hanya `unsafe`; tidak ada ledger terpadu assumed/foreign/budget/tier | **SINTESIS INTEGRASI** |
| **SGR ber-hash untuk round-trip AI** | AST/LSP ada di mana-mana | **SINTESIS INTEGRASI (hipotesis; perlu evaluasi konsumsi SGR oleh tool/AI, M2 hanya bukti tambahan)** |
| Kosakata (`realm/bring/form/shape/act/hold/give/flow/pact/ask/vow/bond/touch/seal`) | Tidak ditemukan kombinasi ini pada bahasa mana pun | **SINTESIS BARU** |

**Pernyataan orisinalitas yang SAH**: "Shera adalah sintesis orisinal pada tataran arsitektur, kosakata, dan kebijakan integrasi. Primitif matematisnya bukan temuan baru."  
**Pernyataan yang DILARANG**: "Semua ini belum pernah dibuat siapa pun."

### 3.1 Posisi terhadap Rattle (Anthropic)
Rattle adalah bahasa **eksperimental / research preview**, bersintaks Rust, dependently-typed, dengan **backend terverifikasi**. Shera **tidak mengejarnya** di dimensi itu pada v0.1. Shera menyerang lapisan yang berbeda: **kualitas spesifikasi, transparansi kepercayaan, kecepatan iterasi**.

---

## 4. SCOREBOARD KUALITAS — M2 BUKAN HAKIM TUNGGAL

| ID | Metrik | Cara ukur | Peran terhadap kesiapan produk |
|---|---|---|---|
| **M1** | Contract Mutation Score (mutan non-ekuivalen terbunuh oleh pact) | Harness mutasi pada suite golden | Bukti kualitas kontrak; target v0.1 ≥ 80% |
| **M2** | **AI Capability Benchmark**: kemampuan model memahami dan menulis kode/kontrak Shera | Task pack, prompt, versi model, hasil parse/typecheck/DSA/mutation, dan baseline yang dikontrol | **Opsional dan advisory. Bukan kill-gate, bukan release blocker, dan bukan ukuran tunggal kualitas bahasa.** |
| **M3** | Rasio kerja ulang verifikasi inkremental | Perubahan sumber terkontrol dan cache verifier nyata | Bukti efisiensi inkremental; target v0.1 < 5% saat 1% kode berubah |
| **M4** | Bug batas tertanam yang tertangkap | Regression corpus dengan expected BREACH | Bukti deteksi pada kelas bug yang diuji; target v0.1 100% |
| **M5** | Lubang kepercayaan tak tercatat | Rekonsiliasi sumber dengan trust ledger | Target v0.1 **0** (by construction) |
| **M6** | Repair Validation Rate | Korpus bug tertanam; patch kandidat; seluruh regression, pact, mutation, dan negative controls | Target desain ABDR; belum diukur dan tidak menjadi release gate sebelum harness tersedia |

M2 menjawab pertanyaan terbatas: seberapa baik model yang diuji mengerjakan task Shera pada protokol tertentu. M2 **tidak** membuktikan compiler benar, runtime aman, bahasa mudah dipelajari manusia, cepat, ringan, atau layak produksi. Status M2 NOT_RUN, MEASURED, atau FAIL tidak boleh mengubah core product gate. Hasil historis tetap disimpan apa adanya; pengumpulan respons model baru hanya dilakukan bila pemilik proyek secara eksplisit memintanya.

**Aturan**: metrik yang dipakai untuk klaim wajib punya harness di bench/. Angka tanpa harness = dilarang masuk README.

## 5. STRUKTUR LEKSIKAL

Ketentuan pada bagian ini adalah kontrak leksikal kanonik bagi seluruh implementasi Shera. Lexer Python dan lexer native wajib menghasilkan stream token yang sama: `(kind, value, line, column)`. Posisi baris dan kolom dimulai dari 1.

- **Encoding:** seluruh berkas sumber wajib UTF-8 yang valid. Input UTF-8 malformed, overlong encoding, surrogate, dan code point di atas U+10FFFF ditolak sebelum tokenisasi dengan kategori kesalahan `invalid UTF-8 input`. **ASCII-first** berarti seluruh konstruk inti ditulis dengan ASCII; teks dan komentar boleh memuat Unicode yang valid.
- **Identifier:** pola tepat `[A-Za-z_][A-Za-z0-9_]*`, case-sensitive. Huruf dan digit non-ASCII bukan bagian identifier dan tidak boleh diterima sebagai identifier.
- **Number:** literal bilangan desimal memakai digit ASCII `[0-9]+` saja. Digit Unicode/non-ASCII ditolak sebagai karakter yang tidak sah.
- **Text:** literal teks dibuka dan ditutup dengan tanda kutip ganda (`"`). Nilai token `TEXT` adalah **nilai terdekode**, bukan ejaan sumber: escape diubah menjadi karakter hasilnya. Hanya escape berikut yang sah: `\\n` (LF), `\\r` (CR), `\\t` (TAB), `\\"` (kutip ganda), dan `\\\\` (backslash). Escape lain ditolak. LF atau CR mentah di dalam literal teks ditolak; newline hanya boleh direpresentasikan melalui escape yang sah.
- **Komentar:** `///` dan `##` adalah komentar dokumentasi satu baris; `--` adalah komentar satu baris; `--[[ ... ]]` adalah komentar blok. Keempat bentuk sah dan dibuang oleh lexer (tidak menghasilkan token).
- **Posisi:** `line` dan `column` adalah posisi awal token, 1-based. Kolom menghitung **Unicode code point**, bukan byte UTF-8. Setiap code point menambah kolom satu; LF menambah baris dan mengatur kolom kembali ke 1. Byte UTF-8 dalam satu code point tidak menambah kolom lebih dari satu.
- **Literal lain:** boolean adalah `true` dan `false`; tanda minus adalah operator unary, bukan bagian dari token `NUMBER`.
- **Pemisah pernyataan:** baris baru atau `;` (opsional). Blok memakai `{ }`.

### 5.1 Kata Kunci Final v0.1
| Keyword | Fungsi | Alasan Pemilihan |
|---|---|---|
| `realm` | Deklarasi modul | Wilayah logika berdaulat, bukan sekadar wadah file |
| `bring` | Impor eksplisit | Tindakan aktif membawa kapabilitas |
| `form` | Struktur data | Bentuk/cetakan data, tanpa baggage OOP |
| `shape` | Varian data | Wujud yang mungkin dari sebuah nilai |
| `act` | Fungsi | Tindakan bertanggung jawab, bukan pemetaan suci |
| `hold` | Ikat nilai | Memegang tanggung jawab atas nilai |
| `give` | Kembalikan nilai | Menyerahkan hasil kepada pemanggil |
| `flow` | Kontrol alir (4 bentuk) | Mengalirkan eksekusi ke jalur benar |
| `then`/`else` | Cabang ekspresi kondisional | — |
| `pact` | Blok kontrak | Perjanjian mengikat |
| `ask` | Pre-condition | Syarat yang harus dipenuhi pemanggil |
| `vow` | Post-condition | Sumpah yang harus ditepati act |
| `bond` | Tipe linear (v0.1: cek mekanis) | Ikatan resource yang wajib diselesaikan |
| `touch` | Deklarasi efek | Act menyentuh dunia |
| `seal` | Konstanta | Nilai tersegel |
| `proof` | Blok bukti manual / batas statis | — |
| `budget` | Batas runtime | — |
| `bounds` | Klausa batas | — |
| `assumed` | Aksioma eksplisit (masuk ledger) | — |
| `foreign` | Kode eksternal (masuk ledger) | — |
| `assert` | Assertion dalam blok proof | — |
| `implies` | Implikasi logika dalam pact | — |

### 5.2 Simbol (keputusan sadar setelah audit)
| Simbol | Fungsi |
|---|---|
| `~` | Anotasi tipe (bukan `:`) |
| `[...]` | Parameter deklarasi, argumen panggilan, indeks, literal list |
| `{...}` | Blok, form literal, bounds |
| `(...)` | **HANYA pengelompokan ekspresi** |
| `\|` | Cabang match / binder iterasi |
| `->` | Hasil cabang match |
| `==` `!=` `<` `<=` `>` `>=` | Perbandingan |
| `&&` `\|\|` `!` | Logika |
| `+ - * / %` | Aritmetika |
| `=` | Inisialisasi `hold`, assignment ke local mutable, dan operator bounds |
| `.` | Akses anggota / realm bertingkat |

**Koreksi jujur atas klaim sebelumnya**: klaim "Shera sama sekali tidak memakai `()`" **ditarik**. Menghapus `()` sepenuhnya memaksa notasi asing yang justru mempersulit pembelajaran. `()` dipertahankan **hanya** untuk pengelompokan; deklarasi parameter tetap `[...]`.

---

## 6. GRAMMAR EBNF v0.1.1 (machine-readable, wajib diimplementasikan apa adanya)

```ebnf
program        ::= realm_decl bring_decl* top_decl* ;
realm_decl     ::= "realm" dotted_name ;
bring_decl     ::= "bring" dotted_name [ "." "{" ident ("," ident)* "}" ] ;
dotted_name    ::= ident ("." path_ident)* ;
path_ident     ::= ident | "result" | "bond" ;

top_decl       ::= form_decl | shape_decl | bond_decl | seal_decl | act_decl ;
bond_decl      ::= "bond" ident "{" [ field ("," field)* [","] ] "}" ;
form_decl      ::= "form" ident "{" [ field ("," field)* [","] ] "}" ;
field          ::= ident "~" type ;
shape_decl     ::= "shape" ident "{" [ variant ("," variant)* [","] ] "}" ;
variant        ::= ident [ "[" field ("," field)* "]" ] ;
seal_decl      ::= "seal" ident "~" type "=" expr ;

act_decl       ::= "act" ident "[" [ params ] "]" "give" type act_meta* block ;
params         ::= param ("," param)* ;
param          ::= ident "~" type ;
act_meta       ::= pact_block | touch_clause | proof_bounds | budget_bounds | foreign_mark ;
pact_block     ::= "pact" contract_line+ ;
contract_line  ::= ("ask" | "vow") expr ;
touch_clause   ::= "touch" "[" [ effect ("," effect)* ] "]" ;
effect         ::= ident [ "<" type ">" ] ;
proof_bounds   ::= "proof" "bounds" "{" bound ("," bound)* "}" ;
budget_bounds ::= "budget" "bounds" "{" bound ("," bound)* "}" ;
bound          ::= ident bound_op expr ;
bound_op       ::= "=" | "<=" | ">=" | "<" | ">" ;
foreign_mark   ::= "foreign" text_literal ;
assumed_stmt   ::= "assumed" text_literal ;

block          ::= "{" stmt* "}" ;
stmt           ::= hold_stmt | assign_stmt | give_stmt | flow_stmt | proof_stmt | assumed_stmt | expr_stmt ;
assign_stmt    ::= ident "=" expr ;
hold_stmt      ::= "hold" ident [ "~" type ] "=" expr ;
give_stmt      ::= "give" expr ;
expr_stmt      ::= expr ;
proof_stmt     ::= "proof" "{" ("assert" expr)* "}" ;

flow_stmt      ::= loop_flow | iter_flow | match_flow ;
loop_flow      ::= "flow" expr block ;
iter_flow      ::= "flow" expr "|" ident "|" block ;
match_flow     ::= "flow" expr match_arm+ ;
match_arm      ::= "|" pattern "->" (expr | block) ;
pattern        ::= "_" | literal | ident | ident "[" pattern ("," pattern)* "]" ;

expr           ::= implies_expr ;
implies_expr   ::= or_expr [ "implies" implies_expr ] ;
or_expr        ::= and_expr ("||" and_expr)* ;
and_expr       ::= cmp_expr ("&&" cmp_expr)* ;
cmp_expr       ::= add_expr [ cmp_op add_expr ] ;
cmp_op         ::= "==" | "!=" | "<" | "<=" | ">" | ">=" ;
add_expr       ::= mul_expr (("+" | "-") mul_expr)* ;
mul_expr       ::= unary (("*" | "/" | "%") unary)* ;
unary          ::= ("-" | "!") unary | postfix ;
postfix        ::= primary ( "." ident | "[" [ args ] "]" )* ;
args           ::= expr ("," expr)* ;
primary        ::= number | text_literal | "true" | "false" | "result" | "old" "(" ident ")"
                 | ident | flow_expr | list_lit | form_lit | "(" expr ")" ;
flow_expr      ::= "flow" expr "then" expr "else" expr ;
list_lit       ::= "[" [ expr ("," expr)* ] "]" ;
form_lit       ::= ident "{" [ field_init ("," field_init)* [","] ] "}" ;
field_init     ::= ident "=" expr ;

type           ::= "Bool" | "Int" | "Int8" | "Int16" | "Int32" | "Int64" | "Text"
                 | "List" "<" type ">" | "Option" "<" type ">"
                 | "Result" "<" type "," type ">" | ident ;
```

**Ambiguitas terselesaikan**: `[` di posisi primary = literal list; `[` setelah ekspresi (postfix) = panggilan/indeks. `flow` di posisi primary dengan `then` = ekspresi kondisional; `flow` di posisi stmt tanpa `then` = loop/iter/match.

---

## 7. SISTEM REALM & BRING

```shera
realm money.pricing

bring std.result
bring std.math.{abs, min, max}
```

- Satu file = satu realm. Nama realm wajib cocok dengan path direktori.
- `bring` bersifat eksplisit; **tidak ada wildcard**.
- Realm adalah **batas isolasi verifikasi**: verifikasi antar-realm hanya melalui `pact` publik (ini yang memungkinkan paralelisasi dan caching).

---

## 8. SISTEM TIPE v0.1

| Tipe | Semantik | Catatan Verifikasi |
|---|---|---|
| `Bool` | true/false | — |
| `Int` | Integer matematis **tak terbatas** | Untuk verifikasi; bukan tipe mesin |
| `Int8/16/32/64` | Integer mesin **wrapping two's complement**, perbandingan **signed** | Sumber bug overflow yang wajib tertangkap |
| `Text` | String UTF-8 | Operasi v0.1: panjang, konkatenasi, perbandingan |
| `List<T>` | Urutan contiguous | Indeks wajib terbukti dalam batas |
| `Option<T>` | Ada/Tiada | Tanpa null |
| `Result<T,E>` | Sukses/Gagal | Penanganan wajib eksplisit |
| `form`/`shape` buatan pengguna | Record / varian | — |

**Tidak ada Float di v0.1** (alasan jujur: kompleksitas dan ketidakpastian SMT floating-point).

### 8.1 `form`
```shera
form Account {
    id ~ Text,
    balance ~ Int,
}
```

### 8.2 `shape`
```shera
shape Outcome {
    Paid,
    Rejected[reason ~ Text],
    Pending[until ~ Int],
}
```

### 8.3 `bond` (v0.1.1: pemeriksaan linear mekanis)


`bond` adalah deklarasi tipe resource, bukan alias `form`. Nilai bertipe bond bersifat linear: setiap nilai yang dibuat atau diterima harus dikonsumsi tepat satu kali pada setiap jalur keluar. Konsumsi terjadi ketika nilai dipindahkan sebagai argumen ke act atau dikembalikan dengan `give`; membaca field, membuat alias, menyalin ke local lain, atau menggunakan nilai yang sama lebih dari sekali tidak mengonsumsi resource. Binding bond tidak boleh ditinggalkan hidup pada akhir act/blok pemiliknya. Implementasi v0.1.1 wajib menolak duplikasi, penggunaan setelah dipindahkan, dan jalur yang tidak mengonsumsi nilai. Transfer antar-act hanya melalui argumen/return bertipe bond; borrowing ditunda ke v0.2.

```shera
bond FileHandle {
    path ~ Text,
    descriptor ~ Int,
}
```
Aturan v0.1.1: nilai `bond` **tidak boleh diduplikasi** dan **wajib dikonsumsi tepat sekali** pada semua jalur. Pelanggaran = error kompilasi di **semua tier** (ini cek mekanis, bukan pembuktian SMT). Transfer kepemilikan antar-act melalui argumen dan return bertipe `bond` termasuk cakupan v0.1.1. Borrowing/peminjaman tanpa transfer kepemilikan ditunda ke v0.2.

Validasi tipe v0.1.1: setiap nama tipe wajib merujuk pada tipe primitive, built-in generic, atau deklarasi `form`/`bond`/`shape` yang ada. Generic built-in memiliki arity tetap: `List<T>`, `Option<T>`, `Result<T,E>`. Generic user-defined types belum didukung; nama tipe yang tidak terdefinisi wajib ditolak checker.

Batas implementasi aman v0.1.1: `bond` hanya boleh muncul sebagai binding bertipe bond secara langsung pada parameter, return, atau local `hold`. Menyembunyikan bond di dalam field `form`, payload `shape`, `bond` lain, atau generic/container seperti `List<Handle>` / `Option<Handle>` belum didukung dan wajib ditolak checker. Ini mencegah resource linear lolos dari analisis ownership yang saat ini melacak binding bond langsung; dukungan aggregate ownership memerlukan revisi semantik dan acceptance test khusus.



### 8.3.1 Capability bonds — host authority and read-use

A capability bond is a bond type explicitly registered in the active host policy manifest. Its registration binds the bond type to one effect, an allow-list of operations, and a filesystem or resource scope. An unregistered bond remains an ordinary linear bond under §8.3; naming a type as a capability in source code has no authority.

**Host-mint rule.** A registered capability value is minted only by the host bootstrap. The host injects it into the declared capability parameter of the entry act (main) before user code executes. Source code MUST NOT construct a registered capability bond with a literal, nor may it obtain one from an ordinary act return, a foreign return, a field, or a user-controlled argument. The checker rejects every source-level literal construction of a registered capability bond with E-CAP-002. Capability parameters are valid only at the host entry boundary or as parameters of downstream acts reached through explicit calls.

**Read-use rule.** Passing a registered capability bond directly to a parameter of the same registered capability type is a non-moving read-use operation. The owner may pass the same binding to multiple authorized calls, including repeated calls in one act. This exception does not permit aliasing: binding the capability to another local, assigning it, storing it in a field/container, returning it, or passing it to a parameter that is not registered for the same capability type is rejected. The capability binding remains owned by its entry/host scope. Every bond type not registered in the policy manifest retains the strict consume-once transfer rules in §8.3, unchanged.

**Effect and operation binding.** The host policy manifest maps each registered capability bond to exactly one touch effect, an explicit operation allow-list, and a scope descriptor. An act that declares a registered capability effect and performs an operation covered by that effect MUST receive the corresponding capability bond as a direct parameter; otherwise the checker emits E-CAP-001. A capability does not authorize operations outside its allow-list or resources outside its scope.

**Runtime enforcement.** The host broker validates each operation against the capability's registered effect, operation, and canonicalized scope. Filesystem scope checks resolve the requested target and reject path traversal and symlink escapes outside the authorized root. Runtime scope violations raise a runtime guard and use exit code 6. Capability objects are opaque host values; their representation is not forgeable through Shera literals or JSON arguments.

**Foreign declarations.** Foreign acts continue to use the exact foreign "host_binding" declaration form accepted by the compiler and carry their declared touch effects and boundary pacts. A foreign act that consumes a capability must declare a parameter of the registered capability bond type. No alternate foreign syntax is introduced.

The capability manifest is policy data, not a language grammar extension. No EBNF production or token changes are authorized by this section.

### 8.4 `seal`
```shera
seal MAX_INT32 ~ Int = 2147483647
```

---

## 9. SISTEM ACT

```shera
act nama [param ~ Tipe, ...] give TipeBalik
    pact
        ask syarat
        vow janji
    touch [Efek]
    proof bounds { ... }
    budget bounds { ... }
{
    hold x = expr
    give expr
}
```

Aturan:
1. Setiap act **wajib** punya tepat satu nilai balik pada semua jalur (dicek statis).
2. `hold` mengikat nilai; inferensi tipe diizinkan, anotasi `~` opsional.
3. Act **publik** (diekspor realm) **wajib** declares `touch`. Act privat: efek diinferensikan.
4. Rekursi diizinkan; pada Tier 3 wajib ada batas langkah (`proof bounds { steps <= ... }`).

**Batas v0.1.1:** EBNF belum menyediakan deklarasi visibility/export. Karena itu compiler v0.1.1 belum dapat membedakan act publik dan privat, menegakkan kewajiban `touch` berdasarkan status ekspor, atau mengklaim pemeriksaan efek publik lengkap. Aturan publik/privat pada bagian ini adalah desain yang belum dapat diekspresikan atau diverifikasi oleh sintaks v0.1.1; penyelesaiannya memerlukan revisi grammar dan acceptance test tersendiri.

---

### Disambiguasi flow statement (G1.4)

Pada posisi statement, `flow` diikuti ekspresi kondisi dan block. Parser harus mengenali kurung kurawal pertama yang membuka block sebagai delimiter statement, bukan memaksa identifier terakhir dalam kondisi menjadi form literal. Form literal tetap sah pada posisi ekspresi biasa. Bentuk `flow expr then expr else expr` tetap merupakan flow expression.

## 10. SISTEM PACT

```shera
act safe_div [a ~ Int, b ~ Int] give Int
    pact
        ask b != 0
        ask a % b == 0
        vow result * b == a
{
    give a / b
}
```

### 10.1 Nama khusus dalam pact
| Nama | Arti | Berlaku di |
|---|---|---|
| `result` | Nilai balik act | `vow` saja |
| `old(x)` | Nilai parameter sebelum eksekusi | `vow` saja |
| `self` | Nilai yang sedang dibatasi | pact pada tipe (v0.2) |

### 10.2 Operator pact
`&&`, `||`, `!`, `implies`, perbandingan, aritmetika. **Kuantifier `forall`/`exists` tidak ada di v0.1.**

### 10.3 Aturan mutu pact (wajib ditegakkan alat)
- `vow true` atau `Err(_) => true` dianggap **pact lemah** → diberi peringatan `WEAK_PACT`.
- Kekuatan pact diukur oleh **Contract Mutation Score** (Bab 14), bukan oleh perasaan.

---

## 11. KONTROL ALIR `flow` (EMPAT BENTUK BAKU)

```shera
-- 1. Ekspresi kondisional
hold m = flow a > b then a else b

-- 2. Loop bersyarat (while)
flow i < n {
    hold v = data[i]
    i = i + 1
}

-- 3. Iterasi koleksi
flow items |item| {
    total = total + item
}

`flow outcome` in statement position evaluates the selected expression arm and discards its value. To use a match result, write the selected value into an outer mutable `hold` from a block arm, then `give` that binding after the match. Every closed `shape` variant must be covered, or a wildcard arm must be supplied.

```shera
act describe [outcome ~ Outcome] give Text
{
    hold label = "tak dikenal"
    flow outcome
        | Paid -> {
            label = "lunas"
        }
        | Rejected[reason] -> {
            label = reason
        }
        | Pending[until] -> {
            label = "menunggu"
        }
    give label
}
```
```

**Larangan**: `flow` tidak boleh dipakai untuk menyatakan efek. Efek memakai `touch`. (Ini perbaikan atas beban ganda `flow` pada draf sebelumnya.)

---

### 11.x Pencocokan pola untuk `shape` (v0.1.1)

`shape` adalah himpunan varian tertutup. Varian tanpa payload dapat dipakai sebagai nilai dengan nama langsung, misalnya `Paid`; varian ber-payload dibentuk secara positional sesuai urutan deklarasi field, misalnya `Rejected["alasan"]`.

Nama constructor varian wajib unik secara global dalam satu program v0.1.1; nama tersebut juga tidak boleh berbenturan dengan nama `act`. Pada `flow` pattern match, nama varian yang dideklarasikan pada tipe `shape` scrutinee berarti pencocokan tag, bukan binding variabel. Pola `Rejected[reason]` mencocokkan tag `Rejected` dan mengikat payload field pertama ke `reason`; pola bertingkat menerapkan aturan yang sama secara rekursif. Identifier pola yang bukan nama varian pada `shape` tersebut adalah binding terhadap seluruh nilai scrutinee. `_` mencocokkan nilai apa pun.

Nama constructor varian juga merupakan identifier global dalam program v0.1.1: tidak boleh berbenturan dengan nama type declaration, `act`, `seal`, parameter, local `hold`, atau pattern binding. Checker wajib menolak benturan tersebut agar lookup identifier nullary tidak bergantung pada urutan prioritas namespace.

Binding pola bersifat immutable dan hanya hidup dalam arm terkait. Checker wajib menolak nama varian yang tidak dikenal, jumlah payload yang salah, tipe literal yang tidak cocok, binding yang menimpa nama dalam scope, arm varian duplikat, dan match `shape` yang tidak mencakup seluruh varian atau wildcard. Assignment ke binding luar yang mutable tetap berlaku setelah arm selesai; binding lokal arm tidak bocor ke scope luar. Interpreter wajib gagal dengan runtime guard jika tidak ada arm yang cocok.

### 11.1 Semantik verifikasi pola shape (Paket B)

Untuk closed shape yang didukung verifier, setiap tag varian menjadi cabang case-split yang terpisah. PROVEN hanya boleh diberikan jika seluruh varian tercakup dan kewajiban pada setiap jalur feasible terbukti. Payload binding hanya berlaku di arm terkait. Counterexample pada satu arm menghasilkan BREACH. Nested match, bentuk kontrol yang tidak didukung, atau payload yang tidak dapat dimodelkan harus fail-closed sebagai UNKNOWN (atau ditolak checker); kelengkapan sintaks arm saja bukan bukti kebenaran.
### 11.x Assignment dan mutabilitas local (v0.1.1)

Assignment hanya memperbarui binding yang sebelumnya dideklarasikan dengan `hold` pada scope yang masih hidup. Assignment tidak mendeklarasikan nama baru. Parameter act, konstanta `seal`, nama import, dan binding pattern bersifat immutable. Assignment ke nama yang tidak dikenal atau immutable adalah type error. Tipe ekspresi kanan harus kompatibel dengan tipe binding kiri; assignment tidak mengubah tipe binding. Interpreter harus memperbarui binding yang sama, bukan membuat binding baru.

## 12. EFEK `touch`

Efek v0.1: `IO`, `Net`, `Alloc`, `State<T>`, `Fail<E>`.

```shera
act load_config [path ~ Text] give Result<Text, Text>
    touch [IO, Fail<Text>]
{
    give std.io.read[path]
}
```

Aturan: pemanggil wajib menangani `Fail<E>` (tidak boleh diabaikan). `State<T>` wajib dinyatakan pada act yang mengubah state. Pelanggaran = error kompilasi Tier ≥ 2.

---

## 13. BATAS GANDA (PEMISAHAN TEGAS, TIDAK BOLEH TERTUKAR)

| Klausa | Sifat | Enforcement | Contoh |
|---|---|---|---|
| `proof bounds { }` | **Klaim matematis** | Wajib dibuktikan statis (Tier 3) | `proof bounds { alloc = 0, steps <= n }` |
| `budget bounds { }` | **Klaim runtime** | Dipantau saat eksekusi; masuk ledger | `budget bounds { millis = 16 }` |

**Kunci v0.1**: `proof bounds` mendukung `alloc = 0` dan `steps <= <expr atas parameter>`. Notasi O() otomatis = v0.2.  
**DILARANG** menyebut `budget bounds` sebagai "terbukti". Alat wajib mencetak label `RUNTIME-MONITORED` untuknya.

---

## 14. CONTRACT MUTATION SCORE + LOOP PENGUATAN (UNGGULAN UTAMA SHERA) **[TERBUKTI]**

### 14.1 Tujuan
Mengukur **kekuatan spesifikasi**, bukan kekuatan test-suite. Menjawab kelemahan terbesar verifikasi era AI: spesifikasi yang ditulis AI terlalu lemah.

### 14.2 Operator mutasi v0.1
| Kelas | Mutasi |
|---|---|
| Operator aritmetika | `+` ↔ `-` |
| Operator relasional | `>` ↔ `>=`, `<` ↔ `<=`, `==` ↔ `!=` |
| Konstanta | `n` → `n+1`, `n` → `n-1` |
| Cabang | tukar `then`/`else` pada `flow_expr` |

Satu titik mutasi per mutan (single-point). Deduplikasi mutan memakai **Essence Hash**.

### 14.3 Klasifikasi hasil
| Status | Arti | Tindakan |
|---|---|---|
| `KILLED` | Pact menolak mutan; ada counter-example | Baik |
| `SURVIVED_EQUIVALENT` | Perilaku identik (mis. `>`→`>=` pada max) | Diabaikan dari skor |
| `SURVIVED_SPEC_GAP` | Perilaku beda tapi pact lolos | **Alat wajib menyarankan `vow` tambahan** |
| `UNKNOWN` | Verifier tidak memutuskan | Masuk ledger, bukan dianggap lulus |

### 14.4 Skor
```
ContractMutationScore = KILLED / (KILLED + SURVIVED_SPEC_GAP)
```

### 14.5 Loop penguatan (wajib diimplementasikan)
```
shera mutate --suggest
```
Keluaran: daftar mutan lolos + usulan `vow` konkret. Contoh nyata dari uji sandbox:

| Fungsi | Skor sebelum | Skor sesudah vow tambahan |
|---|---|---|
| `clamp10` | 6/12 | 7/12 |
| `diskon` | 2/7 | 5/7 |

Contoh usulan: untuk `diskon`, tambah `vow x <= 1000 || result == x - 100`.

---

## 15. TIER VERIFIKASI & ATURAN LOWERING **[DESAIN, sebagian TERBUKTI]**

**Satu kode, tiga lensa.** Pengembang menulis kode **sekali**; tier adalah flag compiler, bukan versi kode.

| Aspek | Tier 1 (FAST) | Tier 2 (STANDARD) | Tier 3 (EXHAUSTIVE) |
|---|---|---|---|
| Sintaks & tipe | ✅ | ✅ | ✅ |
| `bond` mekanis | ✅ | ✅ | ✅ |
| Pact (`ask`/`vow`) | Guard runtime | Buktikan + hapus guard terbukti | Buktikan semua + sertifikat |
| Batas indeks & overflow | Guard runtime | Buktikan yang mampu | Wajib semua |
| `touch` | Dicatat | Diperiksa | Diperiksa + lintas-act |
| `proof bounds` | Diabaikan (dicatat) | Sebagian | Wajib |
| `budget bounds` | Runtime | Runtime | Runtime |
| Hasil `UNKNOWN` | Guard tetap | Peringatan + guard tetap | **TOLAK**, atau `assumed` eksplisit |
| Label biner | `unverified` | `verified-partial` | `verified` |
| Boleh masuk produksi | **TIDAK** | Sesuai kebijakan ledger | Ya |

### 15.1 Aturan lowering (wajib)
1. Setiap kewajiban yang belum terbukti → **sisipkan guard runtime fail-fast**. Tidak pernah menghasilkan undefined behavior.
2. Kewajiban yang terbukti → **hapus guard** (zero-cost).
3. Biner Tier 1 wajib membawa metadata `unverified` dan **ditolak oleh loader mode produksi**.

Contoh nyata dari sandbox: `inc` dengan `vow result > x` pada `Int8` gagal (cx `x=127 → -128`). Tier 1 menyisipkan guard; Tier 2/3 menolak kompilasi. Setelah `ask x < 127` ditambahkan, guard dihapus.

### 15.2 Auto-Tier dan batas pembuktian loop (Paket A/C)

Pada kebijakan auto, setiap kewajiban vow dimulai di Tier 2. Hanya UNKNOWN yang disebabkan keterbatasan usaha solver dan dapat diselesaikan oleh strategi Tier 3 yang boleh dieskalasikan. BREACH tidak dieskalasikan; timeout, fragment tidak didukung, proof-bounds yang tidak terbukti, dan kondisi yang tidak dapat dimodelkan tetap UNKNOWN. Guard hanya boleh dihapus untuk kewajiban PROVEN. Verdict act menjadi BREACH bila ada kewajiban BREACH, PROVEN bila seluruh kewajiban yang dihimpun PROVEN, selain itu UNKNOWN.

Verifikasi loop berbasis invariant memeriksa initiation (precondition mengimplikasikan invariant), preservation (invariant dan guard mengimplikasikan invariant setelah iterasi), dan exit/postcondition (invariant dan negasi guard mengimplikasikan postcondition). Ini adalah partial correctness: tidak membuktikan terminasi. Bila invariant tidak tersedia atau tidak terbukti, hasilnya UNKNOWN. Fallback bounded unrolling hanya untuk trip count statis yang diketahui dan paling banyak delapan iterasi; manifest menandai BOUNDED=N. Label BOUNDED bukan bukti untuk iterasi tak terbatas dan bukan bukti terminasi.
---

## 16. DSA (DETERMINISTIC SEMANTIC ANALYZER)

### 16.1 Alur
```
AST → normalisasi → SMT-LIB2 → solver → verdict
```
Verifikasi bersifat **modular**: saat memverifikasi act A yang memanggil B, compiler **hanya memakai pact B**, tidak membuka tubuh B. Ini menjaga kompleksitas tetap per-act.

### 16.2 Pemetaan tipe
| Shera | SMT |
|---|---|
| `Bool` | Bool |
| `Int` | Int |
| `IntN` | BitVec(N), perbandingan **signed** |
| `List<T>` | Array + panjang (v0.1: panjang + indeks terjaga) |
| `form` | Record/tuple |
| `shape` | Datatype |

### 16.3 Aritmetika
- `Int`: aritmetika tak terbatas.
- `IntN`: wrapping modular.
- `/` dan `%` didefinisikan **truncation toward zero**, dengan `a == (a/b)*b + a%b`, `b != 0`. Encoding SMT wajib memakai `ite` atas tanda agar tidak bergantung pada semantik div solver.

### 16.4 Verdict & Breach Report (JSON)
```json
{
  "verdict": "PROVEN | BREACH | UNKNOWN",
  "act": "safe_div",
  "realm": "money.pricing",
  "tier": 2,
  "obligation": "vow result * b == a",
  "counter_example": { "a": 7, "b": 2, "result": 3 },
  "explanation": "7/2 = 3 (truncation), 3*2 = 6 != 7",
  "suggestion": "tambahkan ask a % b == 0",
  "essence": "…",
  "solver": "z3-4.x",
  "elapsed_ms": 12
}
```
`UNKNOWN` **tidak boleh** diperlakukan sebagai `PROVEN`.

### 16.5 Backend solver
Backend solver aktual adalah Z3 4.x melalui C API. CVC5 fallback dan verifier internal ringan untuk fragmen sederhana masih merupakan rancangan, belum diimplementasikan. Jika Z3 tidak tersedia atau kewajiban berada di luar fragmen yang dienkode, verifier harus fail-closed ke `UNKNOWN`. Tier 3 adalah tier verifikasi highest-effort dengan anggaran solver 30.000 ms: `PROVEN` diterima untuk obligation dalam fragment DSA yang didukung, counterexample menghasilkan `BREACH`, dan timeout/input tidak didukung/hasil tak dapat diputuskan menghasilkan `UNKNOWN` serta menolak build/run/verified artifact. Independent proof-certificate checker bukan prasyarat Tier 3 v0.1/v0.2; hal tersebut merupakan riset masa depan v1.0+. Ini bounded solver verification, bukan klaim kepastian matematis absolut.

### 16.6 Closed-shape proof boundary

DSA melakukan exhaustive case-split atas tag varian closed-shape hanya pada fragment yang secara eksplisit didukung. Setiap arm feasible harus memenuhi seluruh obligation. Satu pelanggaran menghasilkan BREACH beserta counterexample arm; seluruh arm yang tercakup dan terbukti dapat menghasilkan PROVEN. Nested match dan bentuk match/control-flow/payload yang tidak didukung menghasilkan UNKNOWN secara fail-closed. Interpreter yang mampu menjalankan pola nested tidak berarti DSA juga telah membuktikannya.

### 16.7 Human-readable CLI diagnostics

`shera verify --format=json` mempertahankan JSON sebagai format default untuk otomasi. `shera verify --format=text` menampilkan ringkasan per act: PROVEN berarti kewajiban yang dilaporkan terbukti; BREACH menyertakan counterexample dan vow bila tersedia; UNKNOWN berarti belum dapat dibuktikan dalam fragment yang didukung. Formatter tidak mengubah verdict, witness, atau semantik DSA. Strict build rejection JSON menyertakan ringkasan manusia dan path ledger diagnostik.
---

## 17. ESSENCE HASH, SGR, DAN PROOF CACHE

### 17.1 Essence Hash **[TERBUKTI + BATAS TERBUKTI]**
- Fungsi: SHA3-256 atas JSON kanonik dari AST ternormalisasi.
- Normalisasi v0.1: **alpha-renaming** (identifier → indeks kemunculan pertama), **pengurutan operan** untuk operator komutatif (`+`, `*`, `==`, `!=`, `&&`, `||`).
- Ikut di-hash: tipe parameter, `ask`, `vow`, tubuh, efek.
- Tidak ikut: nama act, komentar, format, urutan deklarasi.

**Batas jujur (wajib ditulis di docs)**: ini **kanonisasi struktural**, **bukan** ekuivalensi semantik. Terbukti di sandbox: `a>b then a else b` vs `b<a then a else b` menghasilkan hash **BERBEDA** meski semantiknya sama. Ekuivalensi semantik umum tidak dapat diputuskan.

### 17.2 SGR (Semantic Graph Representation)
- **Bukan** disimpan di dalam `.sx`. `.sx` adalah teks murni.
- SGR = artefak cache turunan: `.shera/cache/<essence>.sgr.json`.
- Skema:
```json
{
  "sgr_version": "0.1",
  "kind": "act",
  "realm": "money.pricing",
  "name": "diskon",
  "params": [{"name":"x","type":"Int16"}],
  "pact": {"ask":["x >= 0"], "vow":["result >= 0 && result <= x"]},
  "touch": [],
  "bounds": {"proof": {}, "budget": {}},
  "body": [{"op":"give","expr":{"ite":{"cond":{">" : ["x",1000]},"then":{"-" : ["x",100]},"else":"x"}}}],
  "essence": "…",
  "tier_verified": 2,
  "trust": {"assumed": [], "foreign": []}
}
```
- Konsumsi AI: `shera sgr <file>` atau via LSP. **Ini wujud konkret klaim "ramah AI"** — bukan fitur gaib.

### 17.3 Proof Cache
Kunci cache = `hash(essence + tier + versi_solver + versi_spec + opsi_verifikasi)`.  
Jika kunci sama → **lewati verifikasi**, pakai verdict tersimpan. Jika berubah → verifikasi ulang hanya act itu.

**Bukti sandbox**: 200 act, ubah 6 → **6 panggilan verifier, 194 cache-hit** (rasio kerja ulang 3%, skala mainan).

---

## 18. TRUST LEDGER & `shera audit` **[TERBUKTI]**

### 18.1 Sumber entri
| Jenis | Pemicu |
|---|---|
| `assumed` | Pernyataan `assumed "..."` atau verdict UNKNOWN yang diterima eksplisit |
| `foreign` | Act bertanda `foreign "lib"` |
| `budget` | Setiap `budget bounds` |
| `unverified` | Setiap artefak Tier 1 |
| `weak_pact` | Pact trivial terdeteksi |

### 18.2 Skema ledger (`.shera/ledger.json`)
```json
{
  "project": "shera",
  "spec_version": "0.1.1",
  "entries": [
    {"kind":"assumed","realm":"math.axiom","statement":"Int unbounded","reviewed_by":"owner"},
    {"kind":"foreign","target":"libz.compress","boundary_guards":true},
    {"kind":"budget","act":"game_tick","limit_ms":16,"enforcement":"runtime"},
    {"kind":"unverified","artifact":"build/dev/app","tier":1}
  ]
}
```

### 18.3 Gerbang CI (wajib)
```
shera audit --policy production
```
Kebijakan produksi default:
1. `assumed` di realm kritis (`kernel`, `crypto`, `money`) → **FAIL**.
2. `foreign` tanpa `boundary_guards` → **FAIL**.
3. Artefak `unverified` → **FAIL**.
4. `UNKNOWN` tanpa `assumed` → **FAIL**.

**Bukti sandbox**: ledger sehat → `PASS`; ledger buruk → `FAIL ['assumed di realm kritis','foreign tanpa guard']`.

### 18.4 Proof-Carrying Trust Ledger (Paket D)

Ledger audit mengikat hasil verifikasi per-act dan per-obligation, tier, mutation score, DSA semantics version, serta inventaris assumed dan foreign. Pasangan JSON lowering artifact dan ledger diikat melalui hash payload kanonik SHA-256; ledger mempertahankan checksum SHA3-256. Strict loader memeriksa binding, policy, versi compiler, dan identitas source sebelum interpreter menjalankan source yang tercatat.

JSON lowering disebut VIR (Verifiable Intermediate Representation) dan menjadi format audit utama v0.1.x: representasi transparan untuk memeriksa hasil lowering dan metadata trust. VIR saat ini bukan native executable atau bytecode; strict run tetap menjalankan source melalui interpreter setelah pemeriksaan trust.

Weak-Spec Gate: pada realm kritis yang dipilih policy, mutation score harus tersedia dan mencapai threshold policy (default 0.8). Verdict DSA PROVEN tidak mengompensasi kontrak yang lemah. Score hilang atau di bawah threshold menyebabkan strict build/run ditolak.

Granular Policy: policy strict dapat menolak UNKNOWN, assumed pada realm kritis, dan foreign tanpa boundary_guards: true. Realm kritis, threshold, dan flag penolakan berasal dari policy yang divalidasi.

### 18.5 Konsistensi source–artifact

Ledger mencatat source_files_hash, artifact_hash, dan compiler_version. source_files_hash adalah SHA-256 atas representasi kanonik map berisi path relatif setiap file .sx yang ikut build beserta SHA-256 kontennya; path diurutkan secara leksikografis sebelum hashing. Loader menghitung ulang hash konten semua file yang terdaftar, membentuk ulang hash agregat, lalu membandingkannya dengan ledger dan artefak. Perubahan, penghapusan, atau ketidakcocokan salah satu file menyebabkan strict loader menolak eksekusi. artifact_hash adalah hash payload artefak kanonik yang diikat oleh pasangan artifact/ledger; compiler_version mencatat versi compiler yang menghasilkan metadata build.

Mekanisme ini mendeteksi inkonsistensi antara sumber daya dan artefak yang tercatat. Ini bukan tanda tangan digital (PKI) dan tidak membuktikan identitas pembuat. Mekanisme ini mencegah pemakaian artefak/ledger lama terhadap source yang berubah tanpa memperbarui komitmen ledger. Ia tidak mencegah pihak yang dapat mengganti source, artefak, ledger, dan seluruh hash sekaligus untuk membuat pasangan baru yang konsisten; ia juga tidak membuktikan reproducible build.
---

### 18.6 Forensic Rejection Ledger

Ketika build mencapai evaluasi strict policy dan policy menolak kandidat build, Shera mempertahankan ledger audit diagnostik di `.shera/ledger.json`. Record `build_outcome` memuat status `POLICY_REJECTED`, nama policy, alasan penolakan, digest kandidat artefak untuk korelasi forensik, serta `artifact_emitted: false` dan `execution_permitted: false`. Checksum SHA3-256 dihitung ulang setelah record ditambahkan.

Rejection Ledger bukan pasangan artifact/ledger yang disegel, bukan artefak eksekusi, dan tidak memberi izin menjalankan source. Build yang ditolak tidak menghasilkan artifact atau manifest baru. Artifact lama yang mungkin masih ada tidak cocok dengan ledger penolakan baru; strict loader harus menolak pasangan yang tidak cocok. Penolakan DSA yang berhenti sebelum evaluasi policy tidak diklaim menghasilkan ledger ini.

## 19. BACKEND v0.1: INTERPRETER (JUJUR)

v0.1 memakai **tree-walking interpreter**. Alasan: memvalidasi semantik dan pact lebih cepat daripada membangun backend LLVM. LLVM = v0.3. Klaim "secepat C" **tidak boleh** muncul di v0.1.

---

## 20. CLI SHERA v0.1

| Perintah | Fungsi | Exit code |
|---|---|---|
| `shera parse <file>` | Cetak AST/SGR | 0 ok, 2 syntax |
| `shera check <file>` | Tipe + bond mekanis | 0 ok, 3 type |
| `shera verify --tier=N [--format=json|text] <file>` | DSA; JSON default atau ringkasan manusia | 0 proven, 4 breach, 5 unknown |
| `shera build --tier=N` | Lowering + artefak | 0 ok |
| `shera run --tier=N <file>` | Interpreter + tier policy | 0 ok, 4 breach, 5 unknown, 6 runtime guard |
| `shera mutate --suggest` | Skor + usulan vow | 0 ok, 7 skor di bawah ambang |
| `shera audit --policy=P` | Ledger gate | 0 pass, 8 fail |
| `shera sgr <file>` | Cetak SGR JSON | 0 |
| `shera bench` | Jalankan harness metrik core + benchmark AI opsional (M2) | 0 |

---

## 21. STRUKTUR REPOSITORI (WAJIB DIBUAT PERSIS)

```
shera/
├── README.md                     -- jujur, tanpa angka tanpa benchmark
├── HONESTY.md                    -- status: terbukti / desain / hipotesis
├── CHANGELOG-SPEC.md
├── spec/
│   └── SHERA-SPEC-v0.1.1.md     -- dokumen ini
├── grammar/
│   └── shera.ebnf                -- salinan Bab 6
├── src/
│   ├── lexer/
│   ├── parser/
│   ├── ast/
│   ├── checker/                  -- tipe + bond mekanis + efek
│   ├── dsa/                      -- AST→SMT, solver bridge, breach report
│   ├── mutate/                   -- generator mutan + klasifikasi + saran vow
│   ├── ledger/                   -- trust ledger + policy gate
│   ├── cache/                    -- essence + proof cache
│   ├── sgr/                      -- emit SGR JSON
│   ├── lower/                    -- penyisipan/penghapusan guard
│   ├── interp/                   -- interpreter v0.1
│   └── cli/
├── stdlib/                       -- minimal: result, option, list, math, io
├── examples/
│   ├── hello.sx
│   ├── max.sx
│   ├── safe_div.sx
│   ├── clamp.sx
│   ├── diskon.sx
│   └── inc_overflow.sx
├── tests/
│   ├── golden/                   -- Bab 22
│   ├── parser/
│   ├── checker/
│   ├── dsa/
│   └── ledger/
├── bench/
│   ├── sheraBench/               -- tugas LLM + golden pact (M2)
│   ├── mutation/                 -- M1
│   ├── incremental/              -- M3
│   └── planted_bugs/             -- M4
└── .github/workflows/ci.yml      -- parse→check→verify→mutate→audit→bench
```

**Bahasa implementasi compiler**: bebas (ini alat, bukan bagian dari Shera). Syarat: punya binding SMT solver yang stabil. Pilihan wajib didokumentasikan di `IMPLEMENTATION.md`, **bukan** di dokumen ini. Contoh kode Shera di seluruh repo **wajib** memakai sintaks Shera.

---

## 22. GOLDEN TESTS (WAJIB, TIDAK BOLEH DIKURANGI)

| File | Isi | Tier | Hasil Diharapkan |
|---|---|---|---|
| `max_ok.sx` | `flow a > b then a else b`, `vow result >= a && result >= b` | 2 | `PROVEN` |
| `max_bug.sx` | cabang ditukar | 2 | `BREACH`, cx contoh `a=-2,b=-3,result=-3` |
| `max_renamed.sx` | `max_ok` dengan nama variabel lain | 2 | Essence **SAMA** dengan `max_ok` |
| `inc_overflow.sx` | `Int8`, `vow result > x`, tubuh `x+1` | 2 | `BREACH`, cx `x=127,result=-128` |
| `inc_safe.sx` | + `ask x < 127` | 2 | `PROVEN`, guard dihapus |
| `safe_div.sx` | `ask b != 0`, `vow result*b == a` | 2 | `BREACH`, cx `a=7,b=2` |
| `safe_div_fixed.sx` | + `ask a % b == 0` | 2 | `PROVEN` |
| `clamp_weak.sx` | vow hanya batas 0..10 | mutate | Skor ~50%, ada `SURVIVED_SPEC_GAP` |
| `clamp_strong.sx` | + `vow x >= 0 \|\| result == 0` | mutate | Skor naik |
| `diskon_weak.sx` | vow hanya `0<=result<=x` | mutate | Skor ~29% |
| `diskon_strong.sx` | + `vow x <= 1000 \|\| result == x-100` | mutate | Skor naik |
| `bond_leak.sx` | bond tidak dikonsumsi | 1 | Error kompilasi |
| `unknown_case.sx` | kewajiban di luar fragmen | 3 | `UNKNOWN` → tolak / `assumed` tercatat |
| `ledger_bad.sx` | assumed di realm `money` | audit | `FAIL` |

**Aturan**: verifier itu sendiri wajib diuji. Bug pada verifier pernah terjadi nyata di sandbox (arah relasi terbalik; kondisi cabang tidak ditegakkan). Golden tests adalah pertahanan terhadap itu.

---

## 23. URUTAN ENGINEERING DAN GATE

| Tahap | Pekerjaan | Bukti yang wajib ada | Gate |
|---|---|---|---|
| **1 — Core language** | Lexer, parser EBNF, AST, checker tipe, bond ownership | Golden positive/negative; parser dan checker sesuai spec | **G1** |
| **2 — Mathematical safety** | DSA + solver bridge, counterexample, fail-closed UNKNOWN, lowering | Positive/negative/unsupported fixtures; bug tertanam tertangkap | **G2** |
| **3 — Trust and incremental engineering** | Essence hash, proof cache, mutation, trust ledger, audit | M1, M3, M5 dari harness reproducible; RED/PASS tersimpan | **G3** |
| **4 — Executable core** | Interpreter, SGR, CLI, standard-library semantics, CI | Full suite dan real runtime acceptance; build tidak mengklaim artefak executable palsu | **G4-Core** |
| **5 — Native/WASM compiler backend** | Executable backend for declared native and/or WASM targets | Reproducible executable artifact, differential correctness against interpreter, clean build, runtime and memory benchmarks | **G5-Native** |
| **6 — OS/kernel capability [DESAIN]** | Kernel and system software written in Shera: boot path, memory/process model, scheduling, interrupts, device interfaces, filesystem, and system services | Reproducible bootable image on a declared emulator/target; subsystem integration tests; explicit host/firmware boundary | **G6-OS (DESAIN)** |

**M2 / AI Capability Benchmark adalah eksperimen tambahan**, bukan G4-Core, G5-Native, atau G6-OS. M2 boleh tidak dijalankan; hasilnya tidak menahan pengembangan bahasa maupun target OS.

**Jika G1–G4-Core merah**: berhenti menambah scope dan perbaiki akar masalah dengan negative controls. G5-Native tidak boleh PASS hanya berdasarkan manifest lowering. G6-OS tidak boleh PASS sebelum image benar-benar boot dan subsystem tests lulus pada target yang dinyatakan.

## 24. KELEBIHAN SHERA JIKA TERWUJUD (KONDISIONAL)

1. **Spesifikasi yang memperkuat diri** (mutate-loop) — menyerang kelemahan nyata verifikasi AI.
2. **Nol lubang kepercayaan diam-diam** (Trust Ledger + CI gate).
3. **Iterasi cepat** (essence-keyed proof cache).
4. **Bug batas tertangkap** yang lolos uji acak (terbukti: uji acak gagal 30/30, pemeriksaan menyeluruh menemukan `x=1000`).
5. **Ramah AI secara struktural** (SGR ber-hash + pact eksplisit).
6. **Ringan di runtime** (guard dihapus saat terbukti; tanpa GC).
7. **Mudah dibaca manusia** (kosakata bertanggung jawab; kode bisa diterjemahkan ke prosa).

---

## 25. KEKURANGAN SHERA & JALUR PENGEMBANGAN

| Kekurangan | Status | Jalur Pengembangan |
|---|---|---|
| Backend belum terverifikasi | Kalah dari Rattle | v0.2 proof certificate; v0.3+ backend bertahap |
| Ergonomi / kemudahan belajar belum terbukti pada manusia | Hipotesis | Studi tugas belajar manusia, waktu penyelesaian, error, dan umpan balik; M2 hanya pelengkap untuk AI |
| OS/kernel belum diimplementasikan | Fakta: belum ada bootable image, kernel, scheduler, memory manager, driver, filesystem, atau system-call ABI | v1.0 adalah horizon desain; definisikan dan uji tiap subsystem sebelum klaim OS |
| Ekosistem nol | Fakta | Interop `foreign` + stdlib kualitas-dulu |
| Verifikasi bounded di sandbox | Fakta | SMT unbounded di CI |
| Undecidability | Hukum CS | `UNKNOWN` eksplisit + `assumed` tercatat |
| Sintesis invariant kompleks | Riset terbuka | Templat heuristik + asisten interaktif; ukur cakupan |
| Bebas deadlock | Tidak dijamin | `bond` menjamin bebas data-race; deadlock = detektor runtime |
| Adopsi | Risiko sosial | Niche kritis dulu |
| Float, kuantifier, generics | Ditunda | v0.2 |

---

## 26. TATA KELOLA MULTI-AI (KONTRAK KOLABORASI)

1. Dokumen ini kanonik. AI lain (Qwen/GPT/Grok) bekerja dari sini, bukan dari interpretasi bebas.
2. Setiap perubahan spec → naikkan versi + catat di `CHANGELOG-SPEC.md` + perbarui golden tests.
3. Setiap klaim baru → wajib masuk `HONESTY.md` dengan label **TERBUKTI / DESAIN / HIPOTESIS** dan bukti (test/benchmark/sitasi).
4. Setiap fitur yang meniru karya lain → wajib masuk Prior Art Ledger.
5. Dilarang menghapus gate demi membuat CI hijau.
6. Branch: jika dikerjakan di `foer-Research`, **langsung `main`**, tanpa branch lain (aturan pemilik visi).

---

## 27. STATUS KEJUJURAN SAAT INI

| Klaim | Status |
|---|---|
| Parser subset Shera berfungsi | **TERBUKTI** (sandbox) |
| DSA menangkap bug tersembunyi + counter-example | **TERBUKTI** (sandbox) |
| Essence hash tahan rename & komutatif | **TERBUKTI** (sandbox) |
| Essence hash ≠ ekuivalensi semantik | **TERBUKTI (batas)** |
| Proof cache inkremental 3% kerja ulang | **TERBUKTI** (skala mainan) |
| Contract mutation score + loop penguatan | **TERBUKTI** (skala mainan) |
| Trust ledger gate PASS/FAIL | **TERBUKTI** (sandbox) |
| Shera lebih ringkas dari bahasa lain | **TERBANTAH** (30 vs 27 token) |
| Shera lebih cepat/aman dari Rust | **BELUM ADA BUKTI** |
| AI Capability Benchmark M2 | **Opsional/advisory**; hasil mengukur model pada task pack, bukan keseluruhan kualitas Shera |
| OS/kernel | **BELUM DIIMPLEMENTASIKAN** | Target jangka panjang v1.0; butuh bootable image dan system-level acceptance pada target yang dinyatakan |
| Backend secepat C | **BELUM**, v0.1 interpreter |

---

## 28. CONTOH LENGKAP (WAJIB LOLOS GOLDEN)

```shera
realm money.pricing

bring std.result

seal AMBANG ~ Int = 1000
seal POTONGAN ~ Int = 100

act diskon [x ~ Int] give Int
    pact
        ask x >= 0
        vow result >= 0 && result <= x
        vow x <= AMBANG || result == x - POTONGAN
    touch []
    proof bounds { alloc = 0 }
{
    give flow x > AMBANG then x - POTONGAN else x
}

act total_belanja [harga ~ List<Int>] give Int
    pact
        ask harga.len >= 0
        vow result >= 0
    touch []
    proof bounds { alloc = 0, steps <= harga.len }
{
    hold total = 0
    flow harga |h| {
        proof { assert total >= 0 }
        total = total + diskon[h]
    }
    give total
}
```

**Terjemahan bahasa manusia** (wajib ada di docs untuk setiap contoh):
- "Kita bekerja di wilayah `money.pricing`."
- "Segel dua konstanta: ambang 1000, potongan 100."
- "Tindakan `diskon` menerima harga `x`, berjanji hasilnya tidak negatif dan tidak melebihi harga, dan bila harga di atas ambang maka hasilnya tepat harga dikurangi potongan. Tidak menyentuh dunia luar, tidak mengalokasikan memori."
- "Tindakan `total_belanja` menjumlahkan harga setelah diskon, berjanji hasilnya tidak negatif, dengan batas langkah sebanyak jumlah item dan tanpa alokasi."

---

### 28.x Verified state-machine example

`examples/state_machine.sx` adalah bounded transition-decision untuk closed shape `DoorState`. Command 0 berarti lock dan command 1 berarti unlock; hasil 0/1 adalah state tujuan dan -1 berarti transisi ditolak. Tier 2 memeriksa klasifikasi pada seluruh jalur match. Fixture negatif `tests/golden/state_machine_illegal.sx` mengklaim semua transisi diterima; verifier harus menemukan counterexample Locked + unlock. Contoh ini tidak menyimpan state secara persisten dan bukan controller konkuren.

## 29. LAMPIRAN: BRIEF UNTUK QEN MODE AGEN

**Misi**: bangun repo Shera sesuai dokumen ini, bukan sesuai selera.

**Urutan kerja wajib**:
1. Buat struktur Bab 21 persis. Salin Bab 6 ke `grammar/shera.ebnf`.
2. Tulis `HONESTY.md` dari Bab 27 apa adanya. Jangan memperhalus.
3. Minggu 1: lexer → parser → AST → checker. Jalankan golden parser/checker sampai hijau.
4. Minggu 2: DSA + solver bridge + lowering. Jalankan golden DSA; pastikan cx `max_bug`, `inc_overflow`, `safe_div` muncul persis kelasnya.
5. Minggu 3: essence → cache → mutate → ledger → audit. Ukur M1, M3, M5.
6. Tahap executable foundations: interpreter → SGR → CLI → CI. Ukur M4; jalankan M2 hanya bila pemilik proyek meminta AI Capability Benchmark.
7. Setiap selesai tahap: commit dengan pesan `feat(<modul>): <ringkas> [gate Gx]`. Jika di `foer-Research`, langsung `main`.

**Larangan keras**:
- Jangan menulis angka kinerja tanpa hasil `shera bench`.
- Jangan mengklaim "belum pernah ada di dunia".
- Jangan melewati gate yang merah.
- Jangan menaruh binary/SGR di dalam `.sx`.
- Jangan memakai sintaks bahasa lain di contoh Shera.
- Jangan memperlakukan `UNKNOWN` sebagai `PROVEN`.

**Definisi selesai v0.1**: `shera parse/check/verify/build/run/mutate/audit/sgr/bench` berjalan sesuai batas implementasi yang terdokumentasi; golden tests hijau; metrik core M1/M3/M4/M5 memiliki bukti; `HONESTY.md` mutakhir; CI hijau di `main`. M2 boleh NOT_RUN atau FAIL dan tidak memblokir core completion. OS/kernel bukan kemampuan v0.1; klaim OS hanya boleh dibuat setelah bootable image dan system-level acceptance terbukti.

---

**AKHIR SHERA-SPEC-v0.1.2**


---

## 30. AUTOMATIC BUG DETECTION, EXPLANATION, REPAIR & RE-VERIFICATION (ABDR) [DESAIN]

### 30.1 Tujuan dan empat tahap wajib

Shera wajib menyediakan alur bantuan bug otomatis yang terintegrasi dengan type checker, pact, DSA, runtime guards, mutation analysis, dan regression tests. Ini adalah kemampuan toolchain bahasa pemrograman umum, bukan fitur khusus web application.

1. **DETECT** — menemukan pelanggaran tipe, kontrak, batas, efek, ownership, dan kelas bug lain yang secara eksplisit didukung analyzer.
2. **EXPLAIN** — menunjukkan file, realm, act, source span jika tersedia, aturan yang dilanggar, severity, tier, bukti, counterexample yang dapat direproduksi, dan batas analisis.
3. **PROPOSE REPAIR** — menghasilkan kandidat perubahan minimal yang terhubung langsung ke diagnosis, dengan alasan dan diff yang dapat diperiksa.
4. **RE-VERIFY** — menjalankan ulang type check, verifier, regression tests, serta pact/mutation/negative controls yang relevan terhadap kandidat.

Tahap 3 dan 4 wajib dapat dijalankan otomatis pada kandidat patch. Source asli tidak boleh ditimpa diam-diam; penerapan patch memerlukan persetujuan eksplisit atau kebijakan agent/CI yang secara eksplisit diaktifkan pemilik. Jangan menyebut bug "fixed" sebelum re-verification lulus.

### 30.2 Model diagnosis dan aturan bukti

Setiap diagnosis wajib mencatat sekurang-kurangnya: `diagnostic_id`, file, realm, act, source span (jika tersedia), tier, analyzer/version, kind, severity, status, obligation, counterexample, explanation, repair candidate, re-verification result, dan keterbatasan/unsupported fragment.

Counterexample hanya boleh ditampilkan sebagai fakta jika berasal dari model solver yang valid. Bila source span, model, atau replay tidak tersedia, tool wajib menyatakannya; dilarang mengarang input, lokasi baris, atau penyebab. `UNKNOWN` bukan bug yang terbukti dan bukan bukti aman. Runtime monitoring bukan mathematical proof.

### 30.3 Semantik tier

Kode sumber tetap sama pada semua tier. Tier mengubah strategi verifikasi, tingkat bukti, dan kebijakan artifact; bukan makna program.

| Perilaku | Tier 1 — FAST | Tier 2 — STANDARD | Tier 3 — HIGHEST-EFFORT FAIL-CLOSED |
|---|---|---|---|
| Syntax/type/ownership | Wajib | Wajib | Wajib |
| Pact | Runtime guards; bukan bukti statis | DSA pada fragment yang didukung, timeout 5.000 ms | DSA pada fragment yang didukung, timeout 30.000 ms |
| Hasil solver | Static DSA `NOT_RUN` | `PROVEN`, `BREACH`, atau `UNKNOWN` | `PROVEN`, `BREACH`, atau `UNKNOWN` sesuai hasil solver |
| Counterexample | Guard melaporkan pelanggaran saat runtime | `BREACH` menyertakan model jika solver menghasilkannya | `BREACH` menyertakan model jika solver menghasilkannya |
| Guard | Tetap aktif | Dihapus hanya untuk obligation `PROVEN` | Dihapus hanya untuk obligation `PROVEN` |
| UNKNOWN/unsupported/timeout | Tetap guarded dan ditandai | Tidak dianggap lulus | Tolak verified artifact/build/run; exit code non-zero |
| Label artifact | `unverified` | `verified-partial` | `verified` hanya jika semua obligation `PROVEN`; selain itu build ditolak |
| Independent proof-certificate checker | Tidak diwajibkan | Tidak diwajibkan | Tidak diwajibkan pada v0.1/v0.2; riset masa depan v1.0+ |
| Penggunaan | Eksplorasi/prototyping | Development harian dan CI | Verifikasi dengan usaha tertinggi yang tersedia dan fail-closed |

**Koreksi label:** Tier 1 tidak boleh menampilkan `PROVEN` hanya karena runtime guard dipasang; statusnya tetap guarded/unverified.

**Semantik Tier 3:** Tier 3 memberi solver anggaran waktu lebih besar (30 detik), bukan jaminan pencarian tak terbatas atau kepastian matematis absolut. Jika Z3 mengembalikan `PROVEN` untuk obligation dalam fragment yang didukung, hasil tersebut diterima sebagai `PROVEN`. Jika solver menemukan model pelanggaran, hasilnya `BREACH` dengan counterexample. Jika timeout, input tidak didukung, atau solver tidak dapat memutuskan, hasilnya `UNKNOWN`; toolchain wajib menolak build/run/verified artifact untuk hasil tersebut. Tidak boleh ada promosi `UNKNOWN` menjadi `PROVEN`.

Tier 2 adalah default development. Tier 1 bukan kebijakan produksi. Independent proof-certificate checker bukan syarat penyelesaian Tier 3 pada fase v0.1/v0.2; pengembangan checker independen dapat dipertimbangkan sebagai riset masa depan v1.0+. Durasi "<1 detik", "1–10 detik", dan "10 detik–menit" adalah target pengalaman, bukan jaminan; ukur pada workload dan hardware yang dicatat.

### 30.4 Contoh kode dan pemakaian

```shera
realm money.pricing

act diskon [x ~ Int] give Int
    pact
        ask x >= 0
        vow result >= 0 && result <= x
        vow x <= 1000 implies result == x
        vow x > 1000 implies result == x - 100
{
    give flow x > 1000 then x - 100 else x
}
```

```sh
shera verify --tier=1 diskon.sx
shera verify --tier=2 diskon.sx
shera verify --tier=3 diskon.sx
shera diagnose --tier=2 diskon.sx
shera repair --dry-run diskon.sx
```

`shera diagnose` dan `shera repair` adalah rancangan CLI [DESAIN], bukan klaim subcommand tersebut sudah tersedia.

### 30.5 Negative control: bug diskon

```shera
realm money.pricing

act diskon_broken [x ~ Int] give Int
    pact
        ask x >= 0
        vow result >= 0 && result <= x
{
    give x + 100
}
```

Acceptance:
- Tier 1 memasang guard ask/vow yang belum dibuktikan dan tidak menyebut program `PROVEN`. Pemanggilan dengan `x = 0` wajib ditolak runtime karena hasil 100 melanggar `result <= x`.
- Tier 2 wajib memberi `BREACH` pada obligation `result <= x` dan counterexample yang memenuhi `x >= 0`, `result = x + 100`; `x = 0, result = 100` adalah model contoh yang valid.
- Tier 3 menjalankan solver dengan timeout 30.000 ms. Jika solver menemukan model pelanggaran, hasilnya `BREACH` dengan counterexample; jika timeout/tidak dapat memutuskan, hasilnya `UNKNOWN` dan build/run ditolak. Independent certificate checker bukan prasyarat v0.1/v0.2.
- Perbaikan tidak boleh sekadar menghapus vow, melemahkan ask, menambahkan `assumed`, atau menurunkan tier.
- Positive control §30.4 wajib `PROVEN` pada Tier 2. Unsupported fragment atau solver unavailable wajib `UNKNOWN`.

### 30.6 Repair safety

1. Jangan menghapus atau melemahkan kontrak untuk menghilangkan diagnosis tanpa persetujuan pemilik dan bukti bahwa spesifikasi awal keliru.
2. Kandidat wajib mempertahankan intent dan melewati typecheck, reproducer bug, regression tests, serta negative controls.
3. Bila beberapa repair mungkin, tampilkan alternatif dan trade-off; jangan mengubah semantik diam-diam.
4. Patch yang membuat verifier berkata `PROVEN` tetapi mengubah perilaku yang diminta adalah false repair dan wajib ditolak.
5. Bug di luar model statis boleh diarahkan ke property test, fuzz target, reproducer, atau runtime instrumentation; hasilnya diberi label empiris/runtime, bukan mathematical proof.
6. AI boleh membantu analisis dan patch generation, tetapi verdict keselamatan berasal dari checker, DSA, tests, dan bukti deterministik yang dapat direproduksi.

### 30.7 Acceptance dan metrik M6

ABDR belum selesai hanya karena CLI mencetak saran. Acceptance minimal:
- planted-bug corpus dengan expected positive/negative verdict;
- Tier 1 runtime guard benar-benar menolak pelanggaran;
- Tier 2 counterexample dapat direplay;
- unsupported cases fail-closed ke `UNKNOWN`;
- Tier 3 menerima `PROVEN` hanya dari hasil solver pada fragment yang didukung; `UNKNOWN`/timeout wajib ditolak untuk verified artifact;
- repair menghasilkan patch kandidat yang tidak mengubah kontrak secara oportunistik;
- re-verification membuktikan perbaikan dan menjalankan regression/negative controls;
- false repair dan patch yang memperkenalkan regresi ditolak.

Metrik baru: **M6 — Repair Validation Rate**, proporsi kandidat repair yang memperbaiki planted bug, lulus regression tests, mempertahankan intent/kontrak, dan tidak menambahkan bug baru. Denominator, korpus, serta seluruh kandidat gagal wajib diarsipkan.

**Status saat v0.1.2 diterbitkan: DESAIN / PARTIAL COMPONENTS.** DSA pada subset terbatas, runtime pact guards, mutation suggestions, dan beberapa planted-bug tests telah ada sebagai komponen terpisah. ABDR end-to-end, source-span diagnostics, patch generation, automatic re-verification, dan M6 belum boleh diklaim implemented sebelum acceptance baru lulus. Tier 3 memakai highest-effort fail-closed verification sesuai §30.3; independent proof-certificate checking bukan blocker v0.1/v0.2 dan ditempatkan sebagai riset masa depan v1.0+.

---

**AKHIR SHERA-SPEC-v0.1.2**
