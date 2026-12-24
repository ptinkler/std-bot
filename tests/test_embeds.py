"""The private "See Votes" embed."""

from std_bot.embeds import build_votes_embed
from tests.factories import make_poll


def test_votes_embed_lists_every_group() -> None:
    """Each date, the "can't make any" group and the pending respondents get a field."""
    poll = make_poll(votes={0: {10}}, cannot_attend={11}, expected_respondent_ids=[10, 11, 12])
    fields = {field.name: field.value for field in build_votes_embed(poll).fields}
    assert any((name or "").endswith("— 1 person") and value == "<@10>" for name, value in fields.items())
    assert any((name or "").endswith("— 0 people") and value == "*no votes*" for name, value in fields.items())
    assert fields["🚫 Can't make any — 1"] == "<@11>"
    assert fields["⏳ Expected but not yet responded"] == "<@12>"


def test_votes_embed_fields_fit_discords_limit() -> None:
    """A date with a hundred voters is cut to what an embed field can hold."""
    voters = {10**18 + number for number in range(100)}
    field = build_votes_embed(make_poll(votes={0: voters})).fields[0]
    assert (field.value or "").endswith("*+60 more…*")
    assert len(field.value or "") <= 1024
