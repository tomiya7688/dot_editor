# hyper-dot-ffi

他言語から Rust の核を呼ぶ C ABI 組み込みライブラリ（別の成果物）です。unsafe を許すのはこの crate だけです。設計は `docs/design/library-embedding.md`。

```
cargo build -p hyper-dot-ffi --release
cc crates/hyper-dot-ffi/examples/use_from_c.c -Icrates/hyper-dot-ffi/include \
   -Ltarget/release -lhyper_dot_ffi -lpthread -ldl -lm -o use_from_c
```
