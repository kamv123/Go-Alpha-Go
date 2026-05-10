"""
main.py
=======
Entry point. Wires GoEngine, MCTSPlayer, and GoGUI together.

Run: python3 main.py
"""

import tkinter as tk
from go_engine import GoEngine, BLACK, WHITE
from mcts import MCTSPlayer
from gui import GoGUI


def main() -> None:
    engine   = GoEngine()
    engine.initialize_game()
    ai_black = MCTSPlayer(player_color=BLACK)
    ai_white = MCTSPlayer(player_color=WHITE)

    root = tk.Tk()
    root.title("Go 9×9")
    GoGUI(root, engine, ai_black, ai_white)
    root.mainloop()


if __name__ == "__main__":
    main()
