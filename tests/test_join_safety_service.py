from garuda.plugins.join_safety.service import contains_adult_text, looks_obviously_fake_name


def test_adult_text_detected_in_username_and_name():
    assert contains_adult_text("Alice", "alice_xxx")
    assert contains_adult_text("Porn Star")


def test_normal_names_are_not_rejected_as_fake():
    assert not looks_obviously_fake_name("Anjali", "Menon")
    assert not looks_obviously_fake_name("Krzysztof")
    assert not looks_obviously_fake_name("മലയാളം പേര്")


def test_blank_and_obvious_machine_names_are_flagged():
    assert looks_obviously_fake_name("   ")
    assert looks_obviously_fake_name("zzzzzzzz")
    assert looks_obviously_fake_name("bcdfghjklm")


def test_explicit_terms_only():
    assert not contains_adult_text("Sussex")
    assert not contains_adult_text("Sexton")
    assert contains_adult_text("മുതിർന്നവർക്കുള്ള ഉള്ളടക്കം")
    assert contains_adult_text("18+")
    assert contains_adult_text("s.e.x.video")
