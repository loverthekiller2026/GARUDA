import pytest

from garuda.plugins.smart_poll.service import parse_poll_command


def test_parse_poll_command():
    question, options = parse_poll_command("Best time? | Morning | Evening")
    assert question == "Best time?"
    assert options == ["Morning", "Evening"]


@pytest.mark.parametrize(
    "raw",
    [
        "Only question",
        "Question | One",
        "Question | One | One",
        " | One | Two",
    ],
)
def test_parse_poll_rejects_invalid_input(raw):
    with pytest.raises(ValueError):
        parse_poll_command(raw)
