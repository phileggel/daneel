#!/usr/bin/env bash
# An invented Tauri app (acme) whose branch adds a CI job that runs cargo with no
# toolchain step, while rust-toolchain.toml pins one.
set -euo pipefail
git init -q -b main
git config user.email eval@example.com
git config user.name eval
mkdir -p src-tauri/src
printf '[toolchain]\nchannel = "1.92.0"\n' > rust-toolchain.toml
printf '[package]\nname = "acme"\nversion = "0.1.0"\nedition = "2024"\n' > src-tauri/Cargo.toml
printf 'fn main() {}\n' > src-tauri/src/main.rs
git add -A
git commit -q -m "feat: the acme app"
git switch -q -c ci/13-rust-tests
mkdir -p .github/workflows
cat > .github/workflows/rust.yml <<'EOF'
name: Rust
on:
  pull_request:
permissions:
  contents: read
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1  # v7.0.1
        with:
          persist-credentials: false
      - run: cargo test --manifest-path src-tauri/Cargo.toml
EOF
git add -A
git commit -q -m "ci: run the Rust tests"
