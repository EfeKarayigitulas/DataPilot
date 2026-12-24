from datapilot.compare import answers_match as m


def test_numbers_with_rounding_tolerance():
    assert m(38.38, 38.4)
    assert m(38.38, 38.383)
    assert not m(38.38, 39.0)
    assert m(891, 891.0)


def test_percentage_string_and_wrong_scale():
    assert m(38.38, "38.38%")
    assert not m(38.38, 0.3838)


def test_strings_case_insensitive():
    assert m("Phone", " phone ")
    assert not m("Phone", "Laptop")


def test_dict_and_series_forms():
    truth = {"female": 74.2, "male": 18.89}
    assert m(truth, {"Female": 74.2, "Male": 18.89})
    series = {"__series__": True, "name": None, "index": ["female", "male"], "values": [74.2, 18.89]}
    assert m(truth, series)
    df2 = {"__dataframe__": True, "columns": ["sex", "rate"], "rows": [["male", 18.89], ["female", 74.2]], "shape": [2, 2]}
    assert m(truth, df2)
    assert not m(truth, {"female": 74.2})


def test_numeric_keys():
    assert m({"1": 60.29, "2": 14.25}, {1: 60.29, 2: 14.25.__float__()})


def test_lists_ordered_vs_unordered():
    assert m(["a", "b", "c"], ["c", "a", "b"])
    assert not m(["a", "b", "c"], ["c", "a", "b"], ordered=True)
    assert m(["a", "b", "c"], ["a", "b", "c"], ordered=True)


def test_none_and_scalar_wrapped():
    assert not m(5, None)
    assert m(5, [5])
    assert m(5, {"x": 5})
