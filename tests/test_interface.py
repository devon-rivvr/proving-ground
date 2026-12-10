"""The interface section of a statement (taskpack.interface)."""

from proving_ground.taskpack import interface


def name(name: str, status: str, signature: str, members: list | None = None) -> dict:
    return {"name": name, "kind": "-", "status": status, "signature": signature, "members": members or []}


def member(name: str, status: str, signature: str) -> dict:
    return {"name": name, "status": status, "signature": signature}


DATA = {
    "modules": [
        {"path": "src/lib/cart.ts", "status": "new", "names": [name("total", "new", "(items: Item[]) => number")]},
        {
            "path": "src/lib/store.ts",
            "status": "existing",
            "names": [
                name("store", "unchanged", "Store", [
                    member("load", "unchanged", "(id: string) => Item"), member("clear", "new", "() => void"),
                ]),
                name("helper", "unchanged", "() => void"),
            ],
        },
        {"path": "src/lib/old.ts", "status": "existing", "names": [name("x", "unchanged", "number")]},
    ],
    "types": [
        {"path": "src/lib/cart.ts", "name": "Item", "status": "new", "declaration": "type Item = { price: number }"},
    ],
    "source_text_reads": [],
}  # fmt: skip


def test_the_section_states_only_what_the_fix_adds_or_changes() -> None:
    text = interface.section(DATA)
    assert text.startswith(interface.HEADING)
    assert "- `src/lib/cart.ts` (a new file)\n  - `total: (items: Item[]) => number` (new)" in text
    assert "  - `store` (existing), with:\n    - `clear: () => void` (new)" in text
    assert "load" not in text and "helper" not in text and "old.ts" not in text
    assert "```ts\n// src/lib/cart.ts\ntype Item = { price: number }\n```" in text


def test_a_fix_that_adds_nothing_the_tests_use_has_no_section() -> None:
    unchanged = {"modules": [DATA["modules"][2]], "types": [], "source_text_reads": []}
    assert interface.section(unchanged) == ""


def test_a_new_file_the_tests_name_in_a_string_is_stated() -> None:
    data = {"modules": [], "types": [], "source_text_reads": [],
            "files": [{"path": "db/migrations/0042_add_index.sql", "named_as": "_add_index.sql"}]}  # fmt: skip
    text = interface.section(data)
    assert "- `db/migrations/0042_add_index.sql` (a new file; the tests find it by `_add_index.sql`)" in text


def test_a_signature_too_long_to_read_is_named_not_pasted() -> None:
    huge = "{ " + "column: string; " * 1_000 + "}"
    data = {
        "modules": [{"path": "src/lib/types.ts", "status": "existing",
                     "names": [name("Database", "changed", huge)]}],
        "types": [{"path": "src/lib/types.ts", "name": "Row", "status": "changed", "declaration": huge}],
        "source_text_reads": [],
    }  # fmt: skip
    text = interface.section(data)
    assert huge not in text
    note = f"<a type of {len(huge):,} characters, not shown; read it in the file>"
    assert f"  - `Database: {note}` (changed)" in text
    assert f"// src/lib/types.ts\n{note}" in text
