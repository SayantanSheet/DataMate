"""Loading and profiling on small made-up files, plus the two real files when present."""

import datetime as dt

import pandas as pd
import pytest

from datamate.data.loader import LoadError, LoadOptions, detect_encoding, load
from datamate.data.profiler import profile, safe_cell
from datamate.sandbox.executor import ROOT, profile_file, run_code


def write(tmp_path, text, encoding="utf-8", name="a b - c.csv"):
    f = tmp_path / name
    f.write_bytes(text.encode(encoding))
    return f


@pytest.mark.parametrize("text,encoding,expected", [
    ("a\nplain", "ascii", "utf-8"),
    ("a\nপণ্য उत्पाद", "utf-8", "utf-8"),
    ("a\né", "utf-8-sig", "utf-8-sig"),
    ("a\né", "utf-16", "utf-16"),
    ("a\n“5 ¾” x 11”", "cp1252", "cp1252"),
    ("a\nRésumé", "latin-1", "latin-1"),
])
def test_encodings(tmp_path, text, encoding, expected):
    f = write(tmp_path, text, encoding)
    assert detect_encoding(f.read_bytes())[0] == expected
    df, info = load(f)
    assert df["a"].iloc[0] == text.split("\n")[1] and info.encoding_evidence


def test_encoding_override_and_bad_encoding(tmp_path):
    f = write(tmp_path, "a\nжук", "cp1251")
    assert load(f, LoadOptions(encoding="cp1251"))[0]["a"].iloc[0] == "жук"
    with pytest.raises(LoadError):
        load(f, LoadOptions(encoding="utf-8"))


def test_date_order_is_decided_by_all_rows(tmp_path):
    day, i1 = load(write(tmp_path, "d,n\n03/02/2024,1\n25/02/2024,2\n"))
    month, i2 = load(write(tmp_path, "d,n\n3/2/2024,1\n2/25/2024,2\n"))
    assert day["d"].iloc[0] == pd.Timestamp(2024, 2, 3) and i1.date_formats["d"] == "%d/%m/%Y"
    assert month["d"].iloc[0] == pd.Timestamp(2024, 3, 2) and i2.date_formats["d"] == "%m/%d/%Y"


def test_ambiguous_dates_are_not_guessed(tmp_path):
    f = write(tmp_path, "d,n\n03/02/2024,1\n05/06/2024,2\n")
    df, info = load(f)
    assert info.ambiguous_dates == ["d"] and df["d"].iloc[0] == "03/02/2024"
    df, info = load(f, LoadOptions(date_order={"d": "month_first"}))
    assert df["d"].iloc[0] == pd.Timestamp(2024, 3, 2) and not info.ambiguous_dates


def test_mixed_date_formats_stay_text(tmp_path):
    df, info = load(write(tmp_path, "d,n\n25/02/2024,1\n02/25/2024,2\n"))
    assert df["d"].iloc[0] == "25/02/2024" and "no single format" in info.notes[0]


@pytest.mark.parametrize("value", ["2024-02-03", "2024-02-03 00:00:00", "03 Feb 2024", "Feb 3, 2024"])
def test_other_date_formats(tmp_path, value):
    assert load(write(tmp_path, f'd,n\n"{value}",1\n'))[0]["d"].iloc[0] == pd.Timestamp(2024, 2, 3)


def test_numbers_codes_and_missing_values(tmp_path):
    df, info = load(write(tmp_path, (
        "Postal Code,Code,Price,Lakh,Pct,Region,Qty,Empty\n"
        '10001,007,"$1,234.50","1,23,456",12%,NA,1,\n'
        '1040,008,$5.00,"2,000",5%,EU,NA,\n'
        '10002,009,$1.00,50,1%,EU,3,\n')))
    assert df["Postal Code"].tolist() == ["10001", "1040", "10002"]
    assert any("lost leading zero" in n for n in info.notes)
    assert df["Code"].tolist() == ["007", "008", "009"]
    assert df["Price"].tolist() == [1234.5, 5.0, 1.0] and df["Lakh"].tolist() == [123456, 2000, 50]
    assert df["Pct"].tolist() == [12, 5, 1]
    assert df["Region"].iloc[0] == "NA"                    # text, not missing
    assert df["Qty"].isna().sum() == 1 and df["Qty"].sum() == 4
    assert df["Empty"].isna().all()


def test_special_spaces_and_delimiter(tmp_path):
    df, info = load(write(tmp_path, "name;n\nKonftel\u00a0250;1\nplain;2\n"))
    assert info.delimiter == ";" and df["name"].iloc[0] == "Konftel 250"
    assert any("1 rows" in n for n in info.notes)


@pytest.mark.parametrize("text", ["", "  \n", "a,b\n", "a,b\n1,2\n1,2,3,4\n"])
def test_bad_files_give_a_clear_error(tmp_path, text):
    with pytest.raises(LoadError):
        load(write(tmp_path, text))


def test_excel(tmp_path):
    f = tmp_path / "book one.xlsx"
    with pd.ExcelWriter(f) as w:
        pd.DataFrame({"Day": [dt.datetime(2024, 2, 3), dt.datetime(2024, 3, 4)], "Zip": [1040, 10001],
                      "Sales": [1.5, 2], "Who": ["A\u00a0B", None]}).to_excel(w, sheet_name="S1", index=False)
        pd.DataFrame({"x": [1]}).to_excel(w, sheet_name="S2", index=False)
    df, info = load(f)
    assert df["Day"].iloc[0] == pd.Timestamp(2024, 2, 3) and df["Zip"].tolist() == ["1040", "10001"]
    assert df["Sales"].sum() == 3.5 and df["Who"].iloc[0] == "A B" and info.sheet == "S1"
    assert run_code(f, "result = df['x'].sum()", load_options={"sheet": "S2"}).result == 1
    assert profile_file(f, load_options={"sheet": "nope"}).status == "load_error"


def test_broken_or_unsupported_files_in_the_sandbox(tmp_path):
    bad = tmp_path / "x.xlsx"
    bad.write_bytes(b"not a zip")
    assert profile_file(bad).status == "load_error"
    assert profile_file(tmp_path / "x.pkl").status == "load_error"
    assert profile_file(tmp_path / "missing.csv").status == "load_error"


def test_profile_masks_contacts_and_shortens():
    df = pd.DataFrame({"id": [1, 2, 3], "mail": ["a@b.com", "c@d.org", "a@b.com"],
                       "Phone": ["98300 12345", "+91 98300 12345", "98300 12345"],
                       "order": ["CA-2016-152156"] * 3, "long": ["x" * 500] * 3})
    p = profile(df)
    text = str(p)
    assert "a@b.com" not in text and "98300" not in text and "x" * 81 not in text
    assert "CA-2016-152156" in text
    assert p["row_number_columns"] == ["id"] and p["duplicate_rows"] == 1
    assert safe_cell(float("nan")) is None


MAIN, SECOND = ROOT / "data" / "Sample - Superstore.csv", ROOT / "data" / "train.csv"


@pytest.mark.skipif(not MAIN.exists(), reason="dataset not in git; download it (see README)")
def test_main_dataset_matches_the_design():
    p = profile_file(MAIN).result
    c = {x["name"]: x for x in p["columns"]}
    assert (p["rows"], len(c), p["duplicate_rows"]) == (9994, 21, 1)
    assert p["load"]["encoding"] == "cp1252"
    assert (c["Order Date"]["min"], c["Order Date"]["max"]) == ("2014-01-03", "2017-12-30")
    assert c["Ship Date"]["max"] == "2018-01-05"
    assert (c["Order ID"]["unique"], c["Product Name"]["unique"]) == (5009, 1850)
    assert round(c["Sales"]["sum"], 2) == 2297200.86 and c["Quantity"]["sum"] == 37873
    assert round(c["Profit"]["sum"], 2) == 286397.02 and c["Profit"]["negative"] == 1871
    assert c["Postal Code"]["type"] == "text" and not any(x["missing"] for x in p["columns"])
    assert any("438 values" in n for n in p["load"]["notes"])
    assert any("225 rows" in n for n in p["load"]["notes"])
    r = run_code(MAIN, "d = df[df['Order Date'].dt.year == 2017]\n"
                       "result = d.groupby('Category')['Profit'].sum().nlargest(1)").result
    assert r["rows"][0][0] == "Technology" and round(r["rows"][0][1], 2) == 50684.26


@pytest.mark.skipif(not SECOND.exists(), reason="dataset not in git; download it (see README)")
def test_second_dataset_matches_the_design():
    p = profile_file(SECOND).result
    c = {x["name"]: x for x in p["columns"]}
    assert (p["rows"], len(c), p["duplicate_rows"]) == (9800, 18, 1)
    assert p["load"]["encoding"] == "utf-8" and "Profit" not in c
    assert (c["Order Date"]["min"], c["Order Date"]["max"]) == ("2015-01-03", "2018-12-30")
    assert c["Postal Code"]["missing"] == 11 and (c["Order ID"]["unique"], c["Customer ID"]["unique"]) == (4922, 793)
    assert round(c["Sales"]["sum"], 2) == 2261536.78
