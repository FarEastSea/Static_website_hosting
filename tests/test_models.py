"""Unit tests for models.py — slugify, is_valid_slug, site_row_to_dict."""

import pytest

from app.models import site_row_to_dict, slugify, is_valid_slug


class TestSlugify:
    def test_basic_slug(self):
        assert slugify("Hello World") == "hello-world"

    def test_slug_with_special_chars(self):
        assert slugify("My Site! @#$%") == "my-site"

    def test_slug_truncation(self):
        long_name = "a" * 100
        result = slugify(long_name)
        assert len(result) <= 64

    def test_slug_minimum_length(self):
        assert len(slugify("ab")) >= 3  # "site" minimum

    def test_slug_leading_trailing_hyphens(self):
        assert slugify("---hello---") == "hello"

    def test_slug_unicode(self):
        result = slugify("中文站点名称")
        assert isinstance(result, str)
        assert len(result) >= 3


class TestIsValidSlug:
    def test_valid_slugs(self):
        assert is_valid_slug("my-site")
        assert is_valid_slug("abc")
        assert is_valid_slug("a0b1c2")
        assert is_valid_slug("my-long-site-name-123")

    def test_invalid_slugs(self):
        assert not is_valid_slug("")
        assert not is_valid_slug("ab")  # too short
        assert not is_valid_slug("-leading")  # leading hyphen
        assert not is_valid_slug("trailing-")  # trailing hyphen
        assert not is_valid_slug("UPPERCASE")  # uppercase
        assert not is_valid_slug("space space")  # spaces
        assert not is_valid_slug("a" * 70)  # too long


class TestSiteRowToDict:
    def test_basic_conversion(self):
        """Test site_row_to_dict handles all expected fields."""

        class FakeRow:
            def __init__(self, data, columns):
                self._data = data
                self._columns = columns

            def __getitem__(self, k):
                return self._data[k]

            def keys(self):
                return self._columns

        columns = ["id", "slug", "name", "description", "root_dir", "entry_file",
                    "is_active", "config_json", "created_at", "updated_at"]
        values = {
            "id": 1,
            "slug": "my-site",
            "name": "My Site",
            "description": "A test site",
            "root_dir": "/tmp/sites/my-site",
            "entry_file": "index.html",
            "is_active": 1,
            "config_json": '{"key": "value"}',
            "created_at": "2024-01-01T00:00:00",
            "updated_at": "2024-01-02T00:00:00",
        }
        row = FakeRow(values, columns)

        result = site_row_to_dict(row)
        assert result["slug"] == "my-site"
        assert result["name"] == "My Site"
        assert result["is_active"] is True
        assert result["config"]["key"] == "value"
        assert result["url"] == "/sites/my-site/"
        assert result["status"] == "active"
