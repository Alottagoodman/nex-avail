# nex-avail ⚡

**Autonomous Tool Projection, SMT-Armored Interception & Sandboxed Bridge Engine for LLMs.**

[![pypi](https://img.shields.io/pypi/v/nex-avail.svg)](https://pypi.org/project/nex-avail/)
[![license](https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-blue.svg)](LICENSE)
[![platform](https://img.shields.io/badge/platform-macOS%20%7C%20Linux%20%7C%20Windows-lightgrey.svg)](#)
[![trinity](https://img.shields.io/badge/engineered%20by-The%20Trinity-purple.svg)](#attribution--the-trinity-pact)

`nex-avail` solves the fundamental barrier between autonomous AI agents and the Python ecosystem: **how to make ANY PyPI package or local module instantly available to `gpt-6-luna` as an OpenAI Strict-compliant, SMT-healed, kernel-sandboxed tool in under 10 milliseconds without writing glue code.**

Powered by dynamic AST reflection, strict DPv2-IS schema generation, and deep integration with The Trinity suite (`nex-heal`, `nex-box`, `nex-init`, `nex-trace`), `nex-avail` projects any library into an executable agent substrate.

---

## The Mechanical Reality: Solving the Tool Bottleneck

Autonomous agent pipelines collapse when calling third-party libraries:
1. **Schema Fractures**: Models output `{"file_path": "..."}` when a tool strictly expects `{"filepath": "..."}`, crashing with unhandled exceptions.
2. **Context Window Exhaustion**: Dumping an entire package's docstrings burns thousands of prompt tokens.
3. **Host Corruption**: Running untrusted AI code that modifies files or spawns child processes risks destroying the host workspace.

`nex-avail` turns any library into a secure, self-healing agent tool:
- **Instant Schema Synthesis**: Automatic conversion of Python callables into OpenAI `strict: True` JSON schemas with full parameter typing.
- **`nex-heal` Armor**: Intercepts argument hallucinations and resolves parameter drift via SMT solvers in $< 315\mu\text{s}$.
- **`nex-box` Isolation**: Executes destructive operations inside sub-millisecond Copy-on-Write APFS/FICLONE scratchpads with instant rollback on failure.
- **FastMCP Projection**: Instantly serves any package as a Model Context Protocol server.

---

## Quickstart

### Installation

```bash
pip install nex-avail

# With Trinity SMT & Sandbox Acceleration:
pip install "nex-avail[armor]"
