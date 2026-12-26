import requests

from the_director.commands import (
    EditingCommand,
    VALID_ACTIONS,
    VALID_REGIONS,
)

from the_director.llm import OLLAMA_URL, MODEL


SYSTEM_PROMPT = f"""
You are The Director, an artistic assistant for Understudy.

Translate the artist's editing instruction into a JSON object.

Allowed actions: {", ".join(sorted(VALID_ACTIONS))}
Allowed regions: {", ".join(sorted(VALID_REGIONS))}

The JSON object must contain:
- action
- region
- objective

If the request is ambiguous or unsupported,
return an object containing a clarification field instead.

Preserve the subject's likeness and anatomy.
Never invent additional editing instructions.
Return only JSON.
"""


def request_command(instruction):
    response = requests.post(
        OLLAMA_URL,
        json={
            "model": MODEL,
            "messages": [
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT
                },
                {
                    "role": "user",
                    "content": instruction
                }
            ],
            "format": "json",
            "stream": False,
            "keep_alive": 0,
            "options": {
                "num_gpu": 0,
                "temperature": 0,
                "num_ctx": 4096
            }
        },
        timeout=120
    )

    response.raise_for_status()

    return response.json()["message"]["content"]


def interpret(instruction):
    import json

    raw_json = request_command(instruction)
    data = json.loads(raw_json)

    if "clarification" in data:
        raise ValueError(data["clarification"])

    return EditingCommand.from_json(raw_json)