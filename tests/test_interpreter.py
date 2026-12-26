from unittest.mock import patch
from the_director.interpreter import interpret


@patch("the_director.interpreter.request_command")
def test_interpret_artistic_instruction(mock_request):
    mock_request.return_value = """
    {
        "action": "refine",
        "region": "eyes",
        "objective": "preserve_likeness"
    }
    """

    command = interpret("Make his eyes more accurate.")

    assert command.action == "refine"
    assert command.region == "eyes"
    assert command.requires_approval is True