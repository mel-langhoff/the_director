from the_director.commands import EditingCommand
from the_director.dispatcher import select_department


def test_facial_refinement_routes_to_makeup():
    command = EditingCommand(
        "refine", "eyes", "preserve_likeness"
    )

    assert select_department(command) == "makeup_department"


def test_general_analysis_routes_to_critic():
    command = EditingCommand(
        "analyze", "entire_image", "assess_quality"
    )

    assert select_department(command) == "critic"


def test_background_adjustment_routes_to_backstage():
    command = EditingCommand(
        "adjust", "background", "remove_background"
    )

    assert select_department(command) == "backstage"


def test_facial_analysis_routes_to_makeup():
    command = EditingCommand(
        "analyze", "jaw", "assess_geometry"
    )

    assert select_department(command) == "makeup_department"