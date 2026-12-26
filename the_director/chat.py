from the_director.llm import ask_conversation
from the_director.conversation import Conversation


def main():
    conversation = Conversation()

    print("Welcome to The Director.")
    print("Commands: exit, clear\n")

    while True:
        message = input("Mel: ").strip()

        if message.lower() == "exit":
            break

        if message.lower() == "clear":
            conversation.clear()
            print("Conversation cleared.")
            continue

        if not message:
            continue

        conversation.add_user_message(message)

        try:
            response = ask_conversation(conversation)
            conversation.add_assistant_message(response)
            print(f"\nThe Director: {response}\n")

        except Exception as error:
            conversation.messages.pop()
            print(f"Error: {error}")


if __name__ == "__main__":
    main()