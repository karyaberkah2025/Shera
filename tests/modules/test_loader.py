import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.checker.checker import check
from src.interp.interpreter import run_program
from src.modules.loader import ModuleResolutionError, load_linked_project


class ModuleLoaderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def write(self, relative, source):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")
        return path

    def test_standalone_program_keeps_v011_path_independent_execution(self):
        entry = self.write("tests/golden/g1_assignment.sx", '''realm golden.assignment
act increment [] give Int {
    hold n = 9
    n = n + 1
    give n
}
''')
        linked = load_linked_project(entry, self.root)
        self.assertEqual(linked.order, ("golden.assignment",))
        self.assertIs(linked.program, linked.entry)
        self.assertEqual(run_program(linked.program, "increment", []), 10)

    def test_selected_bring_links_and_runs_imported_act(self):
        self.write("app/math.sx", '''realm app.math
act double [x ~ Int] give Int
    pact
        ask x >= 0
        vow result == x * 2
{
    give x * 2
}
''')
        entry = self.write("app/main.sx", '''realm app.main
bring app.math.{double}
act main [] give Int { give double[21] }
''')
        linked = load_linked_project(entry, self.root)
        self.assertEqual(linked.order, ("app.math", "app.main"))
        self.assertEqual([act.name for act in linked.program.acts], ["double", "main"])
        self.assertEqual(check(linked.program).errors, [])
        self.assertEqual(run_program(linked.program, "main", []), 42)

    def test_module_only_bring_links_all_module_declarations(self):
        self.write("app/math.sx", '''realm app.math
act double [x ~ Int] give Int { give x * 2 }
act triple [x ~ Int] give Int { give x * 3 }
''')
        entry = self.write("app/main.sx", '''realm app.main
bring app.math
act main [] give Int { give double[7] }
''')
        linked = load_linked_project(entry, self.root)
        self.assertEqual({act.name for act in linked.program.acts}, {"double", "triple", "main"})
        self.assertEqual(run_program(linked.program, "main", []), 14)

    def test_transitive_bring_dependencies_are_linked_before_importer(self):
        self.write("app/base.sx", '''realm app.base
act twice [x ~ Int] give Int { give x * 2 }
''')
        self.write("app/math.sx", '''realm app.math
bring app.base.{twice}
act double [x ~ Int] give Int { give twice[x] }
''')
        entry = self.write("app/main.sx", '''realm app.main
bring app.math.{double}
act main [] give Int { give double[9] }
''')
        linked = load_linked_project(entry, self.root)
        self.assertEqual(linked.order, ("app.base", "app.math", "app.main"))
        self.assertEqual(run_program(linked.program, "main", []), 18)

    def test_missing_bring_realm_is_rejected(self):
        entry = self.write("app/main.sx", '''realm app.main
bring app.missing
act main [] give Int { give 0 }
''')
        with self.assertRaisesRegex(ModuleResolutionError, "missing realm 'app.missing'"):
            load_linked_project(entry, self.root)

    def test_missing_selected_symbol_is_rejected(self):
        self.write("app/math.sx", '''realm app.math
act double [x ~ Int] give Int { give x * 2 }
''')
        entry = self.write("app/main.sx", '''realm app.main
bring app.math.{square}
act main [] give Int { give 0 }
''')
        with self.assertRaisesRegex(ModuleResolutionError, "square"):
            load_linked_project(entry, self.root)

    def test_realm_must_match_source_path(self):
        self.write("app/math.sx", '''realm wrong.math
act double [x ~ Int] give Int { give x * 2 }
''')
        entry = self.write("app/main.sx", '''realm app.main
bring app.math
act main [] give Int { give 0 }
''')
        with self.assertRaisesRegex(ModuleResolutionError, "realm/path mismatch"):
            load_linked_project(entry, self.root)

    def test_bring_cycle_is_rejected(self):
        self.write("app/utility.sx", '''realm app.utility
bring app.main
act zero [] give Int { give 0 }
''')
        entry = self.write("app/main.sx", '''realm app.main
bring app.utility
act main [] give Int { give 0 }
''')
        with self.assertRaisesRegex(ModuleResolutionError, "cyclic bring"):
            load_linked_project(entry, self.root)

    def test_standard_library_realm_maps_to_stdlib_directory(self):
        self.write("stdlib/math.sx", '''realm std.math
act double [x ~ Int] give Int { give x * 2 }
''')
        entry = self.write("app/main.sx", '''realm app.main
bring std.math.{double}
act main [] give Int { give double[11] }
''')
        linked = load_linked_project(entry, self.root)
        self.assertEqual(linked.order, ("std.math", "app.main"))
        self.assertEqual(run_program(linked.program, "main", []), 22)

    def test_duplicate_import_name_from_two_realms_is_ambiguous(self):
        self.write("app/left.sx", '''realm app.left
act value [] give Int { give 1 }
''')
        self.write("app/right.sx", '''realm app.right
act value [] give Int { give 2 }
''')
        entry = self.write("app/main.sx", '''realm app.main
bring app.left.{value}
bring app.right.{value}
act main [] give Int { give 0 }
''')
        with self.assertRaisesRegex(ModuleResolutionError, "ambiguous imported symbol 'value'"):
            load_linked_project(entry, self.root)


    def test_cli_verify_resolves_imported_form_declarations(self):
        import contextlib
        import io
        import json
        from unittest.mock import patch
        from src.cli.main import main

        self.write("app/types.sx", """realm app.types
form Point {
    x ~ Int,
}
""")
        self.write("app/ledger.sx", """realm app.ledger
bring app.types.{Point}
act identity [point ~ Point] give Point
    pact
        vow result.x == point.x
{
    hold output = Point { x = point.x }
    give output
}
""")
        stdout = io.StringIO()
        stderr = io.StringIO()
        with patch("src.modules.loader.Path.cwd", return_value=self.root):
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                status = main(["verify", "--tier=2", "app/ledger.sx"])
        self.assertEqual(status, 0, stderr.getvalue())
        reports = json.loads(stdout.getvalue())
        self.assertEqual(reports[0]["verdict"], "PROVEN", reports)


if __name__ == "__main__":
    unittest.main()
