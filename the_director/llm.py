import requests


OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
MODEL = "qwen2.5:1.5b"


def ask_director(message: str) -> str:
    response = requests.post(
        OLLAMA_URL,
        json={
            "model": MODEL,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are The Director, an artistic "
                        "assistant for Understudy, a free "
                        "offline stencil generation application."
                    )
                },
                {
                    "role": "user",
                    "content": message
                }
            ],
            "stream": False,
            "keep_alive": 0,
            "options": {
                "num_gpu": 0,
                "num_ctx": 2048,
                "temperature": 0.2
            }
        },
        timeout=120
    )

    response.raise_for_status()

    return response.json()["message"]["content"]


def ask_conversation(conversation):
    response = requests.post(
        OLLAMA_URL,
        json={
            "model": MODEL,
            "messages": conversation.messages,
            "stream": False,
            "keep_alive": 0,
            "options": {
                "num_gpu": 0,
                "num_ctx": 4096,
                "temperature": 0.2
            }
        },
        timeout=120
    )

    response.raise_for_status()

    return response.json()["message"]["content"]