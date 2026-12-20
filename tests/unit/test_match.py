"""Unit tests for the Match class and related helpers."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from language_tool_python.match import (
    Match,
    _get_match_ordered_dict,
    four_byte_char_positions,
    is_check_match,
)
from language_tool_python.utils import correct

if TYPE_CHECKING:
    from language_tool_python._internals.api_types import CheckMatch

_DEFAULT_OFFSET = 8
_DEFAULT_LENGTH = 4
_DEFAULT_CONTEXT_OFFSET = 8
_NUM_MATCH_FIELDS = 10


def _make_attrib(  # noqa: PLR0913
    *,
    message: str = "Possible spelling mistake.",
    short_message: str = "Spelling mistake",
    replacements: list[str] | None = None,
    offset: int = 8,
    length: int = 4,
    context_text: str = "This is noot okay.",
    context_offset: int = 8,
    sentence: str = "This is noot okay.",
    rule_id: str = "MORFOLOGIK_RULE_EN_US",
    rule_desc: str = "Possible spelling mistake",
    issue_type: str = "misspelling",
    category_id: str = "TYPOS",
    category_name: str = "Possible Typo",
) -> CheckMatch:
    repl_list: list[str] = replacements if replacements is not None else ["not", "noon"]
    return {
        "message": message,
        "shortMessage": short_message,
        "replacements": [{"value": r} for r in repl_list],
        "offset": offset,
        "length": length,
        "context": {"text": context_text, "offset": context_offset, "length": length},
        "sentence": sentence,
        "type": {"typeName": "Other"},
        "rule": {
            "id": rule_id,
            "description": rule_desc,
            "issueType": issue_type,
            "category": {"id": category_id, "name": category_name},
        },
        "ignoreForIncompleteSentence": False,
        "contextForSureMatch": 0,
    }


def _utf16_length(text: str) -> int:
    """Return the length of a text as counted by LanguageTool."""
    return len(text.encode("utf-16-le")) // 2


def _make_match_between(
    before: str, error: str, after: str, *, context_start: int = 0
) -> Match:
    """Build the match LanguageTool would return for an error inside a text."""
    text = before + error + after
    attrib = _make_attrib(
        replacements=["fixed"],
        offset=_utf16_length(before),
        length=_utf16_length(error),
        context_text="..." + text[context_start:],
        context_offset=3 + _utf16_length(before[context_start:]),
        sentence=text,
    )
    return Match(attrib, four_byte_char_positions(text))


def _make_match(text: str = "This is noot okay.", **kwargs: object) -> Match:
    return Match(_make_attrib(**kwargs), four_byte_char_positions(text))  # ty: ignore[invalid-argument-type]


class TestMatchInit:
    """Tests for Match.__init__() attribute mapping."""

    def test_basic_attributes(self) -> None:
        """Default attributes are populated correctly from the attrib dict."""
        m = _make_match()
        assert m.rule_id == "MORFOLOGIK_RULE_EN_US"
        assert m.message == "Possible spelling mistake."
        assert m.replacements == ["not", "noon"]
        assert m.offset == _DEFAULT_OFFSET
        assert m.error_length == _DEFAULT_LENGTH
        assert m.category == "TYPOS"
        assert m.rule_issue_type == "misspelling"
        assert m.sentence == "This is noot okay."

    def test_context_attributes(self) -> None:
        """Context text and offset are set from the nested context dict."""
        m = _make_match()
        assert m.context == "This is noot okay."
        assert m.offset_in_context == _DEFAULT_CONTEXT_OFFSET

    def test_unicode_normalization(self) -> None:
        """Message text is NFKC-normalized on construction."""
        # "ﬁ" (U+FB01 LATIN SMALL LIGATURE FI) → "fi"
        m = _make_match(message="ﬁnd the error")
        assert m.message == "find the error"

    def test_four_byte_char_adjustment(self) -> None:
        """A 4-byte emoji before the match shifts the Python offset by 1."""
        # "🌅" at position 0 is 1 Python char but 2 Java chars
        # Java offset 3 → Python offset 2 ("🌅 he" → 'h' is at index 2)
        text = "🌅 hello world"
        attrib = _make_attrib(
            offset=3,
            length=5,
            context_text="🌅 hello world",
            context_offset=3,
            sentence="🌅 hello world",
        )
        m = Match(attrib, four_byte_char_positions(text))
        adjusted_offset = 2
        assert m.offset == adjusted_offset

    def test_four_byte_char_after_match_is_not_counted(self) -> None:
        """A 4-byte emoji after the match does not shift the offset."""
        # "🌅" at position 6 is after the match at offset 0, so the adjustment
        # loop must break on its first iteration instead of counting it.
        text = "hello 🌅"
        attrib = _make_attrib(
            offset=0,
            length=5,
            context_text=text,
            context_offset=0,
            sentence=text,
        )
        m = Match(attrib, four_byte_char_positions(text))
        assert m.offset == 0

    def test_no_adjustment_without_four_byte_chars(self) -> None:
        """Offsets are unchanged when no 4-byte characters precede the match."""
        text = "Hello world today"
        expected_offset = 6
        m = Match(
            _make_attrib(
                offset=expected_offset,
                length=5,
                context_text=text,
                context_offset=expected_offset,
                sentence=text,
            ),
            four_byte_char_positions(text),
        )
        assert m.offset == expected_offset

    def test_same_text_reuses_positions(self) -> None:
        """Two matches sharing a precomputed positions list both get correct offsets."""
        text = "Same text here."
        explicit_offset = 5
        four_byte_positions = four_byte_char_positions(text)
        m1 = Match(_make_attrib(context_text=text, sentence=text), four_byte_positions)
        m2 = Match(
            _make_attrib(
                context_text=text,
                sentence=text,
                offset=explicit_offset,
                length=_DEFAULT_LENGTH,
                context_offset=explicit_offset,
            ),
            four_byte_positions,
        )
        assert m1.offset == _DEFAULT_OFFSET
        assert m2.offset == explicit_offset


class TestUtf16Conversion:
    """Tests for the conversion of LanguageTool positions to Python positions."""

    @pytest.mark.parametrize(
        ("before", "error", "after"),
        [
            ("This is ", "noot", " okay."),
            ("😀😀 This is ", "noot", " okay."),
            ("Il a dit ", "😀!", " Voilà."),
            ("x ", "teh😀", " end"),
            ("x ", "a😀b😀c", "😀 end"),
            ("😀", "😀", "😀"),
            ("", "𐐷𐐷 𐐷𐐷", " a lot"),
        ],
    )
    def test_positions_and_correction(
        self, before: str, error: str, after: str
    ) -> None:
        """The error is located exactly, wherever the 4-byte characters are."""
        match = _make_match_between(before, error, after)
        assert match.offset == len(before)
        assert match.error_length == len(error)
        assert match.matched_text == error
        assert correct(before + error + after, [match]) == f"{before}fixed{after}"

    def test_shortened_context_has_its_own_positions(self) -> None:
        """Characters left out of the context do not shift the context offset."""
        before = "😀😀😀 start 😀 is "
        match = _make_match_between(before, "noot", " okay.", context_start=10)
        assert match.offset == len(before)
        assert match.context == "...😀 is noot okay."
        assert match.matched_text == "noot"


class TestMarkerAlignment:
    """Tests for the marker under the error in the string representation."""

    @pytest.mark.parametrize(
        ("before", "error", "indent", "length"),
        [
            ("ab ", "noot", 6, 4),
            ("😀😀 ", "noot", 8, 4),  # an emoji takes two columns
            ("你好 ", "noot", 8, 4),  # so does a Chinese character
            ("𐐷𐐷 ", "noot", 6, 4),  # 4 bytes, but only one column
            ("ab ", "😀!", 6, 3),
        ],
    )
    def test_marker_is_under_the_error(
        self, before: str, error: str, indent: int, length: int
    ) -> None:
        """The marker follows the columns used in a terminal."""
        match = _make_match_between(before, error, " end")
        assert str(match).splitlines()[-1] == " " * indent + "^" * length


class TestFourByteCharPositions:
    """Tests for four_byte_char_positions() helper."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("", []),
            ("hello", []),
            ("🌅abc", [0]),
            ("🌅🎉abc", [0, 2]),
            ("ab🌅cd", [2]),
        ],
        ids=[
            "empty_string",
            "ascii_only",
            "emoji_at_start",
            "multiple_emojis",
            "emoji_in_middle",
        ],
    )
    def test_four_byte_char_positions(self, text: str, expected: list[int]) -> None:
        """4-byte encoded character positions are reported correctly."""
        assert four_byte_char_positions(text) == expected


class TestMatchOrderedDict:
    """Tests for _get_match_ordered_dict() field-type registry."""

    def test_returns_all_keys(self) -> None:
        """All expected field names are returned in order."""
        d = _get_match_ordered_dict()
        expected_keys = [
            "rule_id",
            "message",
            "replacements",
            "offset_in_context",
            "context",
            "offset",
            "error_length",
            "category",
            "rule_issue_type",
            "sentence",
        ]
        assert list(d.keys()) == expected_keys

    def test_value_types(self) -> None:
        """Field types are the expected Python built-ins."""
        d = _get_match_ordered_dict()
        assert d["offset"] is int
        assert d["rule_id"] is str
        assert d["replacements"] is list


class TestIsCheckMatch:
    """Tests for the is_check_match() type-guard."""

    def test_valid_check_match(self) -> None:
        """A fully populated attrib dict is recognised as a CheckMatch."""
        assert is_check_match(_make_attrib())

    @pytest.mark.parametrize(
        "value",
        ["not a dict", None, 42],
        ids=["string", "none", "int"],
    )
    def test_not_dict(self, value: object) -> None:
        """Non-dict values are rejected."""
        assert not is_check_match(value)

    def test_missing_field(self) -> None:
        """A dict missing a required field is rejected."""
        attrib = dict(_make_attrib())
        del attrib["message"]
        assert not is_check_match(attrib)

    def test_wrong_type(self) -> None:
        """A dict with a field of the wrong type is rejected."""
        attrib = dict(_make_attrib())
        attrib["offset"] = "not_an_int"
        assert not is_check_match(attrib)


class TestMatchStr:
    """Tests for Match.__str__() human-readable formatter."""

    def test_str_contains_rule_id(self) -> None:
        """The rule ID is present in the string representation."""
        m = _make_match()
        s = str(m)
        assert "MORFOLOGIK_RULE_EN_US" in s

    def test_str_contains_message(self) -> None:
        """The error message is present in the string representation."""
        m = _make_match()
        assert "Possible spelling mistake" in str(m)

    def test_str_contains_suggestions(self) -> None:
        """Replacement suggestions are present in the string representation."""
        m = _make_match()
        assert "not" in str(m)

    def test_str_no_message_skips_message_line(self) -> None:
        """A match with no message omits the Message line."""
        m = _make_match(message="")
        assert "Message" not in str(m)

    def test_str_no_replacements_skips_suggestion(self) -> None:
        """A match with no replacements omits the Suggestion line."""
        m = _make_match(replacements=[])
        assert "Suggestion" not in str(m)

    def test_str_indicator_line_position_and_length(self) -> None:
        """The '^^^^' indicator line is padded and sized to offset_in_context/length."""
        context_text = "This is noot okay."
        context_offset = 8
        length = 4
        m = _make_match(
            text=context_text,
            context_text=context_text,
            context_offset=context_offset,
            length=length,
        )
        lines = str(m).splitlines()
        indicator_line = lines[-1]
        assert indicator_line == " " * context_offset + "^" * length


class TestMatchRepr:
    """Tests for Match.__repr__() machine-readable formatter."""

    def test_repr_contains_class_name(self) -> None:
        """The class name 'Match(' appears in the repr."""
        m = _make_match()
        assert "Match(" in repr(m)

    def test_repr_contains_rule_id(self) -> None:
        """The rule ID appears in the repr."""
        m = _make_match()
        assert "MORFOLOGIK_RULE_EN_US" in repr(m)

    def test_repr_full_structure_and_field_order(self) -> None:
        """The repr contains every field, in the documented order, exactly once."""
        m = _make_match()
        r = repr(m)
        assert r.startswith("Match({")
        assert r.endswith("})")

        expected_field_order = [
            "rule_id",
            "message",
            "replacements",
            "offset_in_context",
            "context",
            "offset",
            "error_length",
            "category",
            "rule_issue_type",
            "sentence",
        ]
        field_positions = [r.index(f"'{field}':") for field in expected_field_order]
        assert field_positions == sorted(field_positions)

        expected_repr = (
            "Match({"
            "'rule_id': 'MORFOLOGIK_RULE_EN_US', "
            "'message': 'Possible spelling mistake.', "
            "'replacements': ['not', 'noon'], "
            "'offset_in_context': 8, "
            "'context': 'This is noot okay.', "
            "'offset': 8, "
            "'error_length': 4, "
            "'category': 'TYPOS', "
            "'rule_issue_type': 'misspelling', "
            "'sentence': 'This is noot okay.'"
            "})"
        )
        assert r == expected_repr


class TestMatchedText:
    """Tests for the matched_text property."""

    def test_matched_text_extracts_correctly(self) -> None:
        """matched_text returns the exact text slice at offset/length."""
        m = _make_match()
        assert m.matched_text == "noot"


class TestGetLineAndColumn:
    """Tests for Match.get_line_and_column()."""

    def test_single_line(self) -> None:
        """A single-line text returns line 1 and a positive column."""
        text = "This is noot okay."
        m = _make_match(text=text)
        line, col = m.get_line_and_column(text)
        assert line == 1
        assert col > 0

    @pytest.mark.parametrize(
        ("before", "expected"),
        [
            ("", (1, 1)),
            ("First line.\n", (2, 1)),
            ("First line.\nThis is ", (2, 9)),
            ("😀 First line.\n\n😀 is ", (3, 6)),
        ],
    )
    def test_position(self, before: str, expected: tuple[int, int]) -> None:
        """Lines and columns start at 1 and are counted in Python characters."""
        m = _make_match_between(before, "noot", " okay.")
        assert m.get_line_and_column(before + "noot okay.") == expected

    def test_context_with_cut_emoji(self) -> None:
        """An emoji cut in half by LanguageTool in the context is not a problem."""
        text = "First line.\nThis is noot okay 😀😀"
        attrib = _make_attrib(
            offset=text.index("noot"),
            context_text="...This is noot okay 😀?...",
            context_offset=11,
        )
        m = Match(attrib, four_byte_char_positions(text))
        assert m.get_line_and_column(text) == (2, 9)


class TestSelectReplacement:
    """Tests for Match.select_replacement() replacement narrower."""

    def test_select_valid_index(self) -> None:
        """Selecting index 1 keeps only the second replacement."""
        m = _make_match()
        m.select_replacement(1)
        assert m.replacements == ["noon"]

    def test_select_first(self) -> None:
        """Selecting index 0 keeps only the first replacement."""
        m = _make_match()
        m.select_replacement(0)
        assert m.replacements == ["not"]

    def test_negative_index_raises(self) -> None:
        """A negative index raises ValueError."""
        m = _make_match()
        with pytest.raises(ValueError, match="numbered from 0 to "):
            m.select_replacement(-1)

    def test_out_of_bounds_raises(self) -> None:
        """An out-of-range index raises ValueError."""
        m = _make_match()
        with pytest.raises(ValueError, match="numbered from 0 to "):
            m.select_replacement(99)

    def test_no_replacements_raises(self) -> None:
        """Selecting when there are no replacements raises ValueError."""
        m = _make_match(replacements=[])
        with pytest.raises(ValueError, match="no suggestions"):
            m.select_replacement(0)


class TestMatchComparisons:
    """Tests for Match equality, ordering, and NotImplemented handling."""

    def test_eq_equal_matches(self) -> None:
        """Two matches built from the same attrib dict are equal."""
        m1 = _make_match()
        m2 = _make_match()
        assert m1 == m2

    def test_eq_different_offset(self) -> None:
        """Matches with different offsets are not equal."""
        m1 = _make_match()
        m2 = _make_match(offset=0, context_offset=0)
        assert m1 != m2

    def test_eq_not_implemented_for_non_match(self) -> None:
        """Comparing a Match with a non-Match returns NotImplemented."""
        m = _make_match()
        assert m.__eq__("not a match") is NotImplemented

    def test_lt(self) -> None:
        """A match at an earlier offset is less than one at a later offset."""
        text = "This is noot okay, and also baaad."
        positions = four_byte_char_positions(text)
        m_early = Match(
            _make_attrib(
                offset=0,
                length=_DEFAULT_LENGTH,
                context_text=text,
                context_offset=0,
                sentence=text,
            ),
            positions,
        )
        m_later = Match(
            _make_attrib(
                offset=_DEFAULT_OFFSET,
                length=_DEFAULT_LENGTH,
                context_text=text,
                context_offset=_DEFAULT_OFFSET,
                sentence=text,
            ),
            positions,
        )
        assert m_early < m_later

    def test_lt_not_implemented_for_non_match(self) -> None:
        """Less-than comparison with a non-Match returns NotImplemented."""
        m = _make_match()
        assert m.__lt__("not a match") is NotImplemented


class TestMatchIter:
    """Tests for Match.__iter__() field-value iterator."""

    def test_iter_yields_all_values(self) -> None:
        """Iterating a match yields exactly _NUM_MATCH_FIELDS values."""
        m = _make_match()
        values = list(m)
        assert len(values) == _NUM_MATCH_FIELDS

    def test_iter_first_is_rule_id(self) -> None:
        """The first value yielded by the iterator is the rule_id."""
        m = _make_match()
        assert next(iter(m)) == "MORFOLOGIK_RULE_EN_US"


class TestMatchSetAttr:
    """Tests for Match.__setattr__() type-coercing setter."""

    def test_setattr_known_key_coerces_type(self) -> None:
        """Setting a known field with a string coerces it to the declared type."""
        m = _make_match()
        new_offset = 5
        m.offset = "5"  # ty: ignore[invalid-assignment]
        assert m.offset == new_offset
        assert isinstance(m.offset, int)

    def test_setattr_unknown_key_is_ignored(self) -> None:
        """Setting an unknown field is silently ignored."""
        m = _make_match()
        m.__setattr__("nonexistent_key", "value")
        assert not hasattr(m, "nonexistent_key")


class TestMatchGetAttr:
    """Tests for Match.__getattr__() unknown-attribute guard."""

    def test_getattr_unknown_key_raises(self) -> None:
        """Accessing an unknown attribute raises AttributeError."""
        m = _make_match()
        with pytest.raises(AttributeError, match="no attribute"):
            _ = m.completely_unknown
