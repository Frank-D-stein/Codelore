"""Sample main module for testing."""

from utils import greet, add


def main():
    name = "World"
    message = greet(name)
    result = add(1, 2)
    print(message)
    print(f"1 + 2 = {result}")


if __name__ == "__main__":
    main()
