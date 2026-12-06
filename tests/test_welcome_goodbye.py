from garuda.plugins.welcome_goodbye.service import render_template


def test_welcome_template_escapes_user_values():
    result = render_template(
        "Welcome {full_name} to {chat_title}",
        first_name="A",
        full_name="<Admin>",
        username="@user",
        user_id=123,
        chat_title="<Group>",
    )
    assert result == "Welcome &lt;Admin&gt; to &lt;Group&gt;"


def test_unknown_template_braces_are_left_untouched():
    result = render_template(
        "Welcome {first_name} {unknown}",
        first_name="Member",
        full_name="Member",
        username="No username",
        user_id=1,
        chat_title="Group",
    )
    assert result == "Welcome Member {unknown}"


def test_welcome_goodbye_delete_delay_is_five_seconds():
    from garuda.plugins.welcome_goodbye.handlers import WELCOME_GOODBYE_DELETE_AFTER

    assert WELCOME_GOODBYE_DELETE_AFTER == 5
