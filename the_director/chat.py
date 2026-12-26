from the_director.llm import ask_director


def main():
    print("Welcome to The Director.")
    print("Type 'exit' to leave.\n")

    while True:
        message = input("Mel: ").strip()

        if message.lower() == "exit":
            break

        if not message:
            continue

        try:
            response = ask_director(message)
            print(f"\nThe Director: {response}\n")
        except Exception as error:
            print(f"Error: {error}")


if __name__ == "__main__":
    main()
