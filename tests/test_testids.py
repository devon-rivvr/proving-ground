from proving_ground.taskpack.testids import PrTests, is_test_module, module_paths, split_test_id

BEFORE = """
def test_old() -> None:
    assert True


class BlackTestCase:
    def test_untouched(self) -> None:
        assert True

    def test_edited(self) -> None:
        assert 1
"""

MAIN = """
def test_old() -> None:
    assert True


def test_new() -> None:
    assert True


def test_reads_case() -> None:
    read_data("cases", "starred_subscript")


class BlackTestCase:
    def test_untouched(self) -> None:
        assert True

    def test_edited(self) -> None:
        assert 2
"""

FILES = ["tests/test_black.py", "tests/data/cases/starred_subscript.py"]


def make() -> PrTests:
    return PrTests.from_texts(FILES, main={"tests/test_black.py": MAIN}, before_pr={"tests/test_black.py": BEFORE})


def test_split_test_id() -> None:
    assert split_test_id("tests.test_black.BlackTestCase::test_x") == ("tests.test_black.BlackTestCase", "test_x", None)
    assert split_test_id("tests.test_format::test_simple_format[case-1-True]") == (
        "tests.test_format",
        "test_simple_format",
        "case-1-True",
    )


def test_is_test_module() -> None:
    assert is_test_module("tests/test_black.py")
    assert not is_test_module("tests/data/cases/starred_subscript.py")
    assert not is_test_module("tests/util.py")


def test_links_tests_parametrized_by_touched_data_files() -> None:
    prt = make()
    assert prt.linked("tests.test_format::test_simple_format[starred_subscript]")
    assert prt.linked("tests.test_black::test_doctests[starred_subscript-18-True]")
    assert not prt.linked("tests.test_format::test_simple_format[starred_subscript_extra]")
    assert not prt.linked("tests.test_format::test_simple_format[other_case]")


def test_links_only_functions_the_pull_request_added_or_changed() -> None:
    prt = make()
    assert prt.linked("tests.test_black::test_new")
    assert prt.linked("tests.test_black.BlackTestCase::test_edited")
    assert not prt.linked("tests.test_black::test_old")
    assert not prt.linked("tests.test_black.BlackTestCase::test_untouched")
    assert not prt.linked("tests.test_blackd::test_new")


def test_links_unchanged_functions_that_read_a_touched_data_file() -> None:
    before = (
        BEFORE
        + """

def test_reads_case() -> None:
    read_data("cases", "starred_subscript")
"""
    )
    prt = PrTests.from_texts(FILES, main={"tests/test_black.py": MAIN}, before_pr={"tests/test_black.py": before})
    assert "test_reads_case" not in prt.changed["tests.test_black"]
    assert prt.linked("tests.test_black::test_reads_case")


OPTIMIZER = """
class TestOptimizer:
    def test_simplify(self):
        self.check_file("simplify", simplify, schema=self.schema)

    def test_tpcds(self):
        self.check_file("tpc-ds/tpc-ds", optimize, pretty=True)

    def test_annotate_funcs(self):
        for sql in load_sql_fixture_pairs("optimizer/annotate_functions.sql"):
            pass

    def test_normalize(self):
        self.check_file("normalize", normalize)
"""


def test_links_tests_in_unchanged_modules_through_fixture_files_they_name() -> None:
    files = [
        "tests/fixtures/optimizer/simplify.sql",
        "tests/fixtures/optimizer/tpc-ds/tpc-ds.sql",
        "tests/fixtures/optimizer/annotate_functions.sql",
    ]
    prt = PrTests.from_texts(files, main={}, before_pr={})
    assert not prt.linked("tests.test_optimizer.TestOptimizer::test_simplify")
    prt.add_module("tests/test_optimizer.py", OPTIMIZER)
    assert prt.linked("tests.test_optimizer.TestOptimizer::test_simplify")
    assert prt.linked("tests.test_optimizer.TestOptimizer::test_tpcds")
    assert prt.linked("tests.test_optimizer.TestOptimizer::test_annotate_funcs")
    assert not prt.linked("tests.test_optimizer.TestOptimizer::test_normalize")


def test_module_paths() -> None:
    assert module_paths("tests.test_optimizer.TestOptimizer") == [
        "tests/test_optimizer/TestOptimizer.py",
        "tests/test_optimizer.py",
    ]
