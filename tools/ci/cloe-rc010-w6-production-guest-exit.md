# Exit CLOE-RC010-W6-PRODUCTION-GUEST

## Scope

Implement the ADR 0232 opt-in configured PostgreSQL Rust refresh and
observed syntax location commands. Admit the added source and test
owners under the existing Python checks.

## Verification

The installed 0.1.0 CLI exercised the pinned native ARM64 CPython 3.13.18
slim Trixie guest and disposable PostgreSQL 16.15. Three accepted
publications established current readback, rename and deletion. A refused
source file preserved the prior publication. The earlier run pin became
stale, and owned Docker resources were removed.

The five selected unit owners passed 38 cases. The CLI and storage
integration selectors plus the qualifier closure owner passed six cases.
Both selections ran with coverage disabled. The separate CI parser
qualifier retains Python 3.13.12. Complete, staging and system suites
were unselected.

Native AMD64 evidence and public CI qualification are pending.
