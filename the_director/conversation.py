class Conversation:
    def __init__(self):
        self.messages = [
            {
                "role": "system",
                "content": (
                    "You are The Director, an artistic assistant "
                    "for Understudy. You specialize in hand "
                    "engraving, pyrography, stencil design "
                    "and artistic composition. Never claim to "
                    "have edited or inspected an image unless "
                    "a connected tool has actually done so."
                )
            }
        ]

    def add_user_message(self, content):
        self.messages.append({
            "role": "user",
            "content": content
        })

    def add_assistant_message(self, content):
        self.messages.append({
            "role": "assistant",
            "content": content
        })

    def clear(self):
        self.messages = self.messages[:1]