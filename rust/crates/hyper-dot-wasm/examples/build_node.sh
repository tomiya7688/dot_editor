#!/bin/sh
# wasmをビルドし、Node用のJS接着コードをpkg/へ生成して試験する。wasm-bindgen-cli(Cargo.lockの版)が必要。
set -eu
cd "$(dirname "$0")/.."
cargo build -p hyper-dot-wasm --target wasm32-unknown-unknown --release
wasm-bindgen --target nodejs --out-dir pkg ../../target/wasm32-unknown-unknown/release/hyper_dot_wasm.wasm
node examples/node_test.mjs
