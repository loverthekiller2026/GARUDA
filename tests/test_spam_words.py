from garuda.plugins.spam_words.service import contains_blocked_word, normalize_text


def test_normalize_text_ignores_case_and_punctuation():
    assert normalize_text("BAD-WORD!!") == "bad word"


def test_blocked_word_matches_whole_words_not_substrings():
    assert contains_blocked_word("That is a bad word.", ["bad word"]) == "bad word"
    assert contains_blocked_word("scunthorpe", ["cunt"]) is None


def test_blocked_word_matching_is_case_insensitive():
    assert contains_blocked_word("BAD WORD", ["bad word"]) == "bad word"
