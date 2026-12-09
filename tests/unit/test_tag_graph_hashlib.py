import symtable
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / "scripts" / "iib" / "tag_graph.py"


def _functions(table):
    for child in table.get_children():
        if child.get_type() == "function":
            yield child
        yield from _functions(child)


class TagGraphHashlibTest(unittest.TestCase):
    def test_hashlib_is_not_shadowed_by_a_local_import(self):
        # A function-level `import hashlib` makes the name local to the whole
        # function, so earlier uses raise UnboundLocalError.
        table = symtable.symtable(SOURCE.read_text(encoding="utf-8"), str(SOURCE), "exec")
        shadowing = [
            f.get_name()
            for f in _functions(table)
            if "hashlib" in f.get_identifiers() and f.lookup("hashlib").is_local()
        ]
        self.assertEqual(shadowing, [])


if __name__ == "__main__":
    unittest.main()
