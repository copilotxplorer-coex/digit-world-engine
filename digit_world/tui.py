"""Launch the Digit World interactive terminal UI."""
import argparse
from .tui_app import DigitWorldTui
from .tui_client import DEFAULT_GAME_URL

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', default=DEFAULT_GAME_URL)
    args = parser.parse_args()
    DigitWorldTui(game_url=args.url).run()

if __name__ == '__main__':
    main()
