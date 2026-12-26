from dataclasses import dataclass


VALID_ACTIONS = {
    "analyze",
    "refine",
    "simplify",
    "adjust",
}

VALID_REGIONS = {
    "face",
    "eyes",
    "eyebrows",
    "nose",
    "lips",
    "jaw",
    "hair",
    "background",
    "entire_image",
}


@dataclass
class EditingCommand:
    action: str
    region: str
    objective: str
    requires_approval: bool = True

    def __post_init__(self):
        if self.action not in VALID_ACTIONS:
            raise ValueError("Invalid action")

        if self.region not in VALID_REGIONS:
            raise ValueError("Invalid region")

        if not self.objective.strip():
            raise ValueError("Objective cannot be empty")