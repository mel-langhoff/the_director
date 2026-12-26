from the_director.conversation import Conversation


def test_conversation_remembers_messages():
    conversation = Conversation()

    conversation.add_user_message("My name is Mel.")
    conversation.add_assistant_message("Hello, Mel!")

    assert len(conversation.messages) == 3
    assert conversation.messages[1]["role"] == "user"
    assert conversation.messages[2]["content"] == "Hello, Mel!"