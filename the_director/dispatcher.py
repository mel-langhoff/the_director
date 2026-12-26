FACIAL_REGIONS = {
    "face",
    "eyes",
    "eyebrows",
    "nose",
    "lips",
    "jaw",
    "hair",
}


def select_department(command):
    if command.region in FACIAL_REGIONS:
        return "makeup_department"

    if command.action == "analyze":
        return "critic"

    return "backstage"