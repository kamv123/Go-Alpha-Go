"""
mcts.py
=======
AI strategy: Monte Carlo Tree Search (MCTS) with UCB1 selection.

Algorithm outline:
  1. Selection   — walk the tree choosing the child maximising UCB1 =
                   Q/N + C*sqrt(ln(parent_N)/N) until a leaf or unvisited node.
  2. Expansion   — add one unexplored child (a legal move) to the tree.
  3. Simulation  — play a random rollout to game end from that child's state.
  4. Backprop    — propagate the win/loss result up through all visited nodes.

The search repeats for TIME_LIMIT_SECONDS (1.5 s), then the child of the root
with the highest visit count N is chosen as the best move.

Passing is not considered by MCTS because passing concedes the game.
"""

import math
import random
import time
from go_engine import GoEngine, BLACK, WHITE, EMPTY, BOARD_SIZE

TIME_LIMIT_SECONDS = 1.5
UCB1_C = 1.414          # sqrt(2) — standard exploration constant
MAX_ROLLOUT_MOVES = BOARD_SIZE * BOARD_SIZE * 3
OPENING_MOVES = [(4, 4), (2, 2), (2, 6), (6, 2), (6, 6)]

# ------------------------------------------------------------------
# Engine state serialization
# ------------------------------------------------------------------

def _serialize(engine: GoEngine) -> dict:
    return {
        "board": [row[:] for row in engine.board],
        "current_player": engine.current_player,
        "captured": dict(engine.captured),
        "ko_state": engine.ko_state,
        "previous_board": engine.previous_board,
        "last_move": engine.last_move,
        "game_over": engine.game_over,
        "passed": engine.passed,
    }


def _restore(engine: GoEngine, state: dict) -> None:
    engine.board = [row[:] for row in state["board"]]
    engine.current_player = state["current_player"]
    engine.captured = dict(state["captured"])
    engine.ko_state = state["ko_state"]
    engine.previous_board = state["previous_board"]
    engine.last_move = state["last_move"]
    engine.game_over = state["game_over"]
    engine.passed = state["passed"]
    engine._history = []   # clones don't need undo history


def _clone(engine: GoEngine) -> GoEngine:
    clone = GoEngine.__new__(GoEngine)
    _restore(clone, _serialize(engine))
    return clone


# ------------------------------------------------------------------
# MCTS Node
# ------------------------------------------------------------------

class MCTSNode:
    __slots__ = ("state", "move", "parent", "children", "wins", "visits", "untried_moves")

    def __init__(self, state: dict, move, parent: "MCTSNode | None") -> None:
        self.state = state
        self.move = move          # (row, col) or None for pass
        self.parent = parent
        self.children: list["MCTSNode"] = []
        self.wins: float = 0.0
        self.visits: int = 0
        # Compute untried moves lazily from the state
        tmp = GoEngine.__new__(GoEngine)
        _restore(tmp, state)
        self.untried_moves: list = tmp.get_legal_moves()
        random.shuffle(self.untried_moves)

    def is_fully_expanded(self) -> bool:
        return len(self.untried_moves) == 0

    def ucb1(self) -> float:
        if self.visits == 0:
            return float("inf")
        return (self.wins / self.visits) + UCB1_C * math.sqrt(
            math.log(self.parent.visits) / self.visits
        )

    def best_child(self) -> "MCTSNode":
        return max(self.children, key=lambda c: c.ucb1())

    def expand(self, engine: GoEngine) -> "MCTSNode":
        move = self.untried_moves.pop()
        engine.place_stone(*move)
        child = MCTSNode(_serialize(engine), move, self)
        self.children.append(child)
        return child


# ------------------------------------------------------------------
# MCTS Player
# ------------------------------------------------------------------

class MCTSPlayer:
    def __init__(self, player_color: int) -> None:
        self.player_color = player_color

    def choose_move(self, engine: GoEngine):
        """Run MCTS for TIME_LIMIT_SECONDS and return the best legal (row, col) move."""
        legal = engine.get_legal_moves()

        if all(engine.board[r][c] == EMPTY for r in range(BOARD_SIZE) for c in range(BOARD_SIZE)):
            openings = [m for m in OPENING_MOVES if m in legal]
            if openings:
                return random.choice(openings)

        # Passing concedes the game in this assignment, so never intentionally pass.
        if not legal:
            return None

        root_state = _serialize(engine)
        root = MCTSNode(root_state, None, None)
        root.visits = 1

        deadline = time.time() + TIME_LIMIT_SECONDS

        while time.time() < deadline:
            node = root
            sim_engine = _clone(engine)

            while node.is_fully_expanded() and node.children:
                node = node.best_child()
                _restore(sim_engine, node.state)

            if not node.is_fully_expanded():
                _restore(sim_engine, node.state)
                node = node.expand(sim_engine)

            result = self._simulate(sim_engine)
            self._backpropagate(node, result)

        if not root.children:
            return random.choice(legal)

        best = max(root.children, key=lambda c: (c.visits, random.random()))
        return best.move
    
##########################################################################

    def _simulate(self, engine: GoEngine) -> float:
        """Biased rollout: prefer captures first, then center moves."""
        moves = 0

        while not engine.is_game_over() and moves < MAX_ROLLOUT_MOVES:
            legal = engine.get_legal_moves()

            if not legal:
                break   # don't call pass_turn(); just stop rollout

            # --- strongest simple heuristic: prefer capturing moves ---
            capture_moves = []
            player = engine.current_player

            for move in legal:
                test_engine = _clone(engine)
                before_captures = test_engine.captured[player]
                test_engine.place_stone(*move)

                if test_engine.captured[player] > before_captures:
                    capture_moves.append(move)

            # --- secondary heuristic: prefer center moves ---
            center_moves = [
                m for m in legal
                if 2 <= m[0] <= 6 and 2 <= m[1] <= 6
            ]

            if capture_moves and random.random() < 0.85:
                move = random.choice(capture_moves)
            elif center_moves and random.random() < 0.8:
                move = random.choice(center_moves)
            else:
                move = random.choice(legal)

            engine.place_stone(*move)
            moves += 1

        score = engine.compute_score()

        if score["winner"] == "Black" and self.player_color == BLACK:
            return 1.0
        if score["winner"] == "White" and self.player_color == WHITE:
            return 1.0
        return 0.0

    def _backpropagate(self, node: MCTSNode, result: float) -> None:
        while node is not None:
            node.visits += 1
            node.wins += result
            node = node.parent
