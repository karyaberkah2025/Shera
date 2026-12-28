import sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from src.parser.parser import parse
from src.checker.checker import check

class CheckerTests(unittest.TestCase):
    def test_all_valid_source_fixtures_typecheck(self):
        files=list((ROOT/'examples').glob('*.sx'))+list((ROOT/'stdlib').glob('*.sx'))
        files += [p for p in (ROOT/'tests/golden').glob('*.sx') if p.name not in {'bond_leak.sx', 'g1_neg_syntax.sx'}]
        for f in files:
            with self.subTest(file=str(f)):
                result=check(parse(f.read_text()))
                self.assertEqual(result.errors,[])
    def test_duplicate_seal_declarations_are_rejected(self):
        p=parse("""realm x
seal LIMIT ~ Int = 10
seal LIMIT ~ Int = 20
act f [] give Int {
    give LIMIT
}
""")
        self.assertTrue(any("duplicate seal declaration LIMIT" in e for e in check(p).errors))

    def test_parameter_cannot_shadow_seal(self):
        p=parse("""realm x
seal LIMIT ~ Int = 10
act f [LIMIT ~ Int] give Int {
    give LIMIT
}
""")
        self.assertTrue(any("cannot shadow a seal" in e for e in check(p).errors))

    def test_assignment_to_hold_is_allowed(self):
        p = parse("""realm x
act f [] give Int {
    hold n = 1
    n = n + 1
    give n
}
""")
        self.assertEqual(check(p).errors, [])

    def test_assignment_to_parameter_is_rejected(self):
        p = parse("""realm x
act f [n ~ Int] give Int {
    n = n + 1
    give n
}
""")
        self.assertTrue(any("immutable binding n" in e for e in check(p).errors))

    def test_assignment_to_unknown_name_is_rejected(self):
        p = parse("""realm x
act f [] give Int {
    missing = 1
    give 0
}
""")
        self.assertTrue(any("unknown variable missing" in e for e in check(p).errors))

    def test_assignment_type_mismatch_is_rejected(self):
        p = parse("""realm x
act f [] give Int {
    hold n = 1
    n = "wrong"
    give n
}
""")
        self.assertTrue(any("assignment n expected Int, got Text" in e for e in check(p).errors))

    def test_bond_parameter_must_be_consumed(self):
        p = parse("""realm x
bond Handle { path ~ Text, }
act leak [h ~ Handle] give Int {
    give 0
}
""")
        self.assertTrue(check(p).errors)

    def test_bond_transfer_to_act_consumes_source(self):
        p = parse("""realm x
bond Handle { path ~ Text, }
act close [h ~ Handle] give Int foreign "native.close_handle" { give 0 }
act owner [h ~ Handle] give Int {
    close[h]
    give 0
}
""")
        self.assertEqual(check(p).errors, [])

    def test_bond_use_after_move_is_rejected(self):
        p = parse("""realm x
bond Handle { path ~ Text, }
act close [h ~ Handle] give Int foreign "native.close_handle" { give 0 }
act owner [h ~ Handle] give Int {
    close[h]
    h.path
    give 0
}
""")
        self.assertTrue(any("used after move" in e for e in check(p).errors))

    def test_bond_double_transfer_is_rejected(self):
        p = parse("""realm x
bond Handle { path ~ Text, }
act close [h ~ Handle] give Int foreign "native.close_handle" { give 0 }
act owner [h ~ Handle] give Int {
    close[h]
    close[h]
    give 0
}
""")
        self.assertTrue(any("transferred more than once" in e for e in check(p).errors))

    def test_bond_must_be_consumed_on_every_match_path(self):
        p = parse("""realm x
bond Handle { path ~ Text, }
act close [h ~ Handle] give Int foreign "native.close_handle" { give 0 }
act owner [h ~ Handle, flag ~ Bool] give Int {
    flow flag
        | true -> { close[h] }
        | false -> { give 0 }
    give 0
}
""")
        self.assertTrue(check(p).errors)
    def test_bond_must_be_consumed_on_each_boolean_branch(self):
        p = parse("""realm x
bond Handle { path ~ Text, }
act close [h ~ Handle] give Int foreign "native.close_handle" { give 0 }
act owner [h ~ Handle, flag ~ Bool] give Int {
    flow flag
        | true -> { close[h] }
        | false -> { close[h] }
    give 0
}
""")
        self.assertEqual(check(p).errors, [])

    def test_bond_can_be_returned_to_caller(self):
        p = parse("""realm x
bond Handle { path ~ Text, }
act relay [h ~ Handle] give Handle { give h }
""")
        self.assertEqual(check(p).errors, [])
    def test_type_mismatch_rejected(self):
        p=parse('realm x\nact f [x ~ Int] give Bool { give x }')
        self.assertTrue(any('give expected Bool' in e for e in check(p).errors))
    def test_weak_pact_warning(self):
        p=parse('realm x\nact f [] give Int\n pact\n  vow true\n{ give 1 }')
        self.assertIn('WEAK_PACT: f',check(p).warnings)

    def test_text_concat_length_and_comparison(self):
        p=parse('''realm x\nact f [name ~ Text] give Text\n{\n    hold greeting = \"hello \" + name\n    proof { assert greeting.len >= 0 }\n    give greeting\n}''')
        self.assertEqual(check(p).errors,[])

    def test_match_expression_arms_do_not_count_as_act_return(self):
        p=parse('''realm x\nshape Choice { A, B, }\nact f [x ~ Int] give Int\n{\n    flow x\n      | 0 -> 1\n      | _ -> 2\n}''')
        self.assertTrue(any('does not give a value' in e for e in check(p).errors))

    def test_non_exhaustive_match_does_not_prove_total_return(self):
        p=parse("""realm x
shape Outcome { Paid, Rejected[reason ~ Text] }
act status [outcome ~ Outcome] give Int
{
    flow outcome
    | Paid -> {
        give 1
    }
}""")
        r=check(p)
        self.assertTrue(any("does not give a value" in e for e in r.errors))

    def test_shape_variant_constructors_and_exhaustive_payload_patterns_typecheck(self):
        p=parse("""realm variants.check
shape Outcome { Paid, Rejected[reason ~ Text], Pending[until ~ Int] }
act make_paid [] give Outcome { give Paid }
act make_rejected [] give Outcome { give Rejected["bad"] }
act classify [outcome ~ Outcome] give Int {
    hold answer = 0
    flow outcome
        | Paid -> { answer = 1 }
        | Rejected[reason] -> { answer = reason.len }
        | Pending[until] -> { answer = until }
    give answer
}
""")
        self.assertEqual(check(p).errors, [])

    def test_shape_match_requires_all_variants(self):
        p=parse("""realm variants.partial
shape Outcome { Paid, Rejected[reason ~ Text], Pending[until ~ Int] }
act classify [outcome ~ Outcome] give Int {
    flow outcome
        | Paid -> { give 1 }
        | Rejected[reason] -> { give reason.len }
}
""")
        self.assertTrue(any("non-exhaustive match" in error and "Pending" in error for error in check(p).errors))

    def test_shape_payload_pattern_arity_and_constructor_arity_are_checked(self):
        p=parse("""realm variants.arity
shape Outcome { Paid, Rejected[reason ~ Text] }
act make [] give Outcome { give Rejected[] }
act classify [outcome ~ Outcome] give Int {
    flow outcome
        | Paid -> { give 1 }
        | Rejected[] -> { give 2 }
}
""")
        errors=check(p).errors
        self.assertTrue(any("expected 1 payload argument" in error for error in errors))
        self.assertTrue(any("expected 1 payload pattern" in error for error in errors))

    def test_match_payload_bindings_are_immutable(self):
        p=parse("""realm variants.immutable
shape Outcome { Rejected[reason ~ Text] }
act classify [outcome ~ Outcome] give Int {
    flow outcome
        | Rejected[reason] -> {
            reason = "changed"
            give 1
        }
}
""")
        self.assertTrue(any("immutable binding reason" in error for error in check(p).errors))

    def test_duplicate_shape_variant_names_are_rejected(self):
        p=parse("""realm variants.duplicate
shape First { Shared }
shape Second { Shared }
act main [] give Int { give 0 }
""")
        self.assertTrue(any("duplicate shape variant name Shared" in error for error in check(p).errors))

    def test_shape_variant_constructor_cannot_collide_with_a_seal(self):
        p=parse("""realm variants.seal_collision
shape Outcome { Paid }
seal Paid ~ Int = 1
act main [] give Outcome { give Paid }
""")
        self.assertTrue(any("constructor Paid collides with a seal" in e for e in check(p).errors))

    def test_shape_variant_constructor_cannot_collide_with_a_type_name(self):
        p=parse("""realm variants.type_collision
form Paid { label ~ Text }
shape Outcome { Paid }
act main [] give Outcome { give Paid }
""")
        self.assertTrue(any("constructor Paid collides with a type declaration" in e for e in check(p).errors))

    def test_parameter_cannot_shadow_a_shape_variant_constructor(self):
        p=parse("""realm variants.parameter_collision
shape Outcome { Paid }
act f [Paid ~ Int] give Int { give Paid }
""")
        self.assertTrue(any("cannot shadow a shape variant constructor" in e for e in check(p).errors))

    def test_local_binding_cannot_shadow_a_shape_variant_constructor(self):
        p=parse("""realm variants.local_collision
shape Outcome { Paid }
act f [] give Int {
    hold Paid = 1
    give Paid
}
""")
        self.assertTrue(any("cannot shadow a shape variant constructor" in e for e in check(p).errors))

    def test_payload_pattern_binding_cannot_shadow_another_constructor(self):
        p=parse("""realm variants.pattern_collision
shape Other { Paid }
shape Outcome { Rejected[reason ~ Text] }
act f [outcome ~ Outcome] give Int {
    flow outcome
        | Rejected[Paid] -> { give 1 }
        | _ -> { give 0 }
}
""")
        self.assertTrue(any("collides with a shape variant constructor" in e for e in check(p).errors))

    def test_duplicate_form_declaration_fields_are_rejected(self):
        p=parse("""realm forms.duplicate_fields
form Account { id ~ Int, id ~ Text }
act main [] give Int { give 0 }
""")
        self.assertTrue(any("form Account: duplicate field id" in e for e in check(p).errors))

    def test_form_literal_must_supply_every_required_field(self):
        p=parse("""realm forms.missing_field
form Account { id ~ Int, name ~ Text }
act make [] give Account {
    give Account { id = 1 }
}
""")
        self.assertTrue(any("missing required field(s): name" in e for e in check(p).errors))

    def test_form_literal_with_all_fields_typechecks(self):
        p=parse("""realm forms.complete
form Account { id ~ Int, name ~ Text }
act make [] give Account {
    give Account { id = 1, name = "Ada" }
}
""")
        self.assertEqual(check(p).errors, [])

    def test_form_cannot_hide_a_linear_bond_in_a_field(self):
        p=parse("""realm bonds.in_form
bond Handle { fd ~ Int }
form FileRecord { handle ~ Handle }
act drop [record ~ FileRecord] give Int { give 0 }
""")
        self.assertTrue(any("aggregate fields cannot embed bond resources" in e for e in check(p).errors))

    def test_shape_cannot_hide_a_linear_bond_in_payload(self):
        p=parse("""realm bonds.in_shape
bond Handle { fd ~ Int }
shape Resource { Owned[handle ~ Handle] }
act drop [resource ~ Resource] give Int { give 0 }
""")
        self.assertTrue(any("shape payloads cannot embed bond resources" in e for e in check(p).errors))

    def test_generic_parameter_cannot_hide_a_linear_bond(self):
        p=parse("""realm bonds.generic
bond Handle { fd ~ Int }
act drop [handles ~ List<Handle>] give Int { give 0 }
""")
        self.assertTrue(any("cannot hide a bond inside an aggregate" in e for e in check(p).errors))

    def test_unknown_named_types_are_rejected(self):
        p=parse("""realm types.unknown
act identity [value ~ Mystery] give Mystery {
    give value
}
""")
        errors=check(p).errors
        self.assertTrue(any("unknown type Mystery" in e for e in errors))

    def test_unknown_types_in_aggregate_fields_are_rejected(self):
        p=parse("""realm types.aggregate_unknown
form Account { id ~ MissingId }
act main [] give Int { give 0 }
""")
        self.assertTrue(any("unknown type MissingId" in e for e in check(p).errors))

    def test_builtin_generic_type_arity_is_checked(self):
        p=parse("""realm types.generic_arity
act bad [value ~ List<Int, Text>] give Int { give 0 }
""")
        self.assertTrue(any("List expects 1 type argument(s), got 2" in e for e in check(p).errors))

    def test_builtin_option_and_result_wrappers_accept_their_declared_arity(self):
        p=parse("""realm types.option_result
act echo_option [value ~ Option<Int>] give Option<Int> { give value }
act echo_result [value ~ Result<Int, Text>] give Result<Int, Text> { give value }
""")
        self.assertEqual(check(p).errors, [])

    def test_local_list_cannot_hide_a_bond_returned_by_an_act(self):
        p=parse("""realm bonds.hidden_local
bond Handle { fd ~ Int }
act make [] give Handle { give make[] }
act hide [] give Int {
    hold items = [make[]]
    give 0
}
""")
        self.assertTrue(any("cannot hide a bond inside aggregate or generic type List<Handle>" in e for e in check(p).errors))

    def test_discarded_list_expression_cannot_drop_a_bond_returned_by_an_act(self):
        p=parse("""realm bonds.discarded_list
bond Handle { fd ~ Int }
act make [] give Handle { give make[] }
act hide [] give Int {
    [make[]]
    give 0
}
""")
        self.assertTrue(any("expression discards a bond-bearing value" in e for e in check(p).errors))

    def test_match_expression_arm_cannot_discard_a_bond_returned_by_an_act(self):
        p=parse("""realm bonds.match_arm
bond Handle { fd ~ Int }
shape Flag { Enabled }
act make [] give Handle { give make[] }
act hide [flag ~ Flag] give Int {
    flow flag
        | Enabled -> make[]
    give 0
}
""")
        self.assertTrue(any("match arm discards a bond-bearing value" in e for e in check(p).errors))


    def test_checker_preserves_iteration_binding_during_bond_ownership_analysis(self):
        source = """realm checker.iteration_environment
form Task { id ~ Int, title ~ Text }
act all_tasks [] give List<Task> {
    give [Task { id = 1, title = "first" }]
}
act render [] give Int {
    hold tasks = all_tasks[]
    hold count = 0
    flow tasks |task| {
        hold label = task.title
        count = count + label.len
    }
    give count
}
"""
        self.assertEqual(check(parse(source)).errors, [])

if __name__=='__main__': unittest.main()
