"""Enter only the fixed generated native-qualification publisher."""

from w5_generated_postgres_child import main as run_publisher


def main():
    run_publisher(qualification=True)


if __name__ == "__main__":
    main()
