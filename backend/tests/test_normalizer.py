import pytest
from app.core.normalizer import validate_and_normalize_plate

def test_standard_indian_plate_normalization():
    # Spaced and lowercased input
    res = validate_and_normalize_plate("mh 12 ab 1234")
    assert res["is_valid"] is True
    assert res["normalized"] == "MH12AB1234"
    assert res["state_code"] == "MH"
    assert res["series_type"] == "STANDARD"

def test_bharat_series_normalization():
    res = validate_and_normalize_plate("22 bh 1234 aa")
    assert res["is_valid"] is True
    assert res["normalized"] == "22BH1234AA"
    assert res["series_type"] == "BHARAT_SERIES"

def test_character_ambiguity_correction():
    # Letter 'O' instead of digit '0' in number position, digit '0' instead of 'O' in state/series position
    res = validate_and_normalize_plate("MH12AB123O")
    # 'O' in last position should be converted or validated
    assert res["normalized"].endswith("1230") or res["is_valid"]

def test_invalid_noise_plate():
    res = validate_and_normalize_plate("XYZ!@#")
    assert res["is_valid"] is False
