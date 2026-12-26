from the_director.commands import EditingCommand


def test_create_editing_command():
    command = EditingCommand(
        action="refine",
        region="eyes",
        objective="preserve_likeness"
    )

    assert command.action == "refine"
    assert command.region == "eyes"
    assert command.objective == "preserve_likeness"
    assert command.requires_approval is True
    
import pytest


def test_invalid_action():
    with pytest.raises(ValueError):
        EditingCommand(
            action="explode",
            region="eyes",
            objective="preserve_likeness"
        )


def test_invalid_region():
    with pytest.raises(ValueError):
        EditingCommand(
            action="refine",
            region="elbows",
            objective="preserve_likeness"
        )


def test_empty_objective():
    with pytest.raises(ValueError):
        EditingCommand(
            action="refine",
            region="eyes",
            objective=""
        )