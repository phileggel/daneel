#!/usr/bin/env bash
# An invented Tauri app (acme) on a task branch; `main` holds the code before it.
set -euo pipefail
git init -q -b main
git config user.email eval@example.com
git config user.name eval
mkdir -p src-tauri/src/context/order/domain
cat > src-tauri/src/context/order/domain/quantity.rs <<'EOF'
pub(crate) struct Quantity(u32);

impl Quantity {
    pub(crate) fn value(&self) -> u32 {
        self.0
    }
}
EOF
git add -A
git commit -q -m "feat: an order's quantity"
git switch -q -c feat/14-quantity-limit
cat >> src-tauri/src/context/order/domain/quantity.rs <<'EOF'

impl Quantity {
    pub(crate) fn new(value: u32) -> Option<Self> {
        (1..=999).contains(&value).then_some(Self(value))
    }
}

#[cfg(test)]
#[path = "quantity_tests.rs"]
mod tests;
EOF
cat > src-tauri/src/context/order/domain/quantity_tests.rs <<'EOF'
use super::*;

#[test]
fn a_quantity_of_zero_is_refused() {
    assert!(Quantity::new(0).is_none());
}

#[test]
fn a_quantity_of_one_thousand_is_refused() {
    assert!(Quantity::new(1000).is_none());
}

#[test]
fn a_quantity_gives_back_its_value() {
    assert_eq!(Quantity(7).value(), 7);
}
EOF
git add -A
git commit -q -m "feat: a quantity is between 1 and 999"
