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
        
def test_command_to_dict():
    command = EditingCommand(
        action="refine",
        region="eyes",
        objective="preserve_likeness"
    )

    assert command.to_dict() == {
        "action": "refine",
        "region": "eyes",
        "objective": "preserve_likeness",
        "requires_approval": True
    }


def test_command_from_json():
    data = """
    {
        "action": "refine",
        "region": "nose",
        "objective": "improve_accuracy"
    }
    """

    command = EditingCommand.from_json(data)

    assert command.action == "refine"
    assert command.region == "nose"
    assert command.objective == "improve_accuracy"


def test_ai_cannot_bypass_approval():
    data = """
    {
        "action": "refine",
        "region": "eyes",
        "objective": "preserve_likeness",
        "requires_approval": false
    }
    """

    command = EditingCommand.from_json(data)

    assert command.requires_approval is True