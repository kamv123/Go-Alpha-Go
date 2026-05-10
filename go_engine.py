"""
go_engine.py
============
Core rule engine for a 9x9 Go game.

AI Strategy (see mcts.py for full detail):
    Monte Carlo Tree Search (MCTS) with UCB1 selection was chosen because it
    requires no hand-crafted evaluation function — it discovers good moves
    purely through random simulation statistics, making it well-suited to Go
    where a static board evaluator is notoriously hard to write. MCTS scales
    naturally with available thinking time (2-second budget per move) and
    outperforms simple minimax on large branching-factor games like Go.

Design decisions / challenges:
    - Ko detection: After each move+capture the board is snapshotted as a
      tuple-of-tuples (hashable, O(81) compare). The move is illegal if the
      resulting snapshot equals the snapshot from one full move ago.
    - Suicide rule: Legality is checked on a deep-copied board so the engine
      state is never mutated during the check.
    - Chinese scoring: BFS flood-fill classifies each empty region as Black
      territory, White territory, or neutral (dame) based on which stone colors
      border the region. Dead stone detection is out of scope (all on-board
      stones are treated as alive at game end).
    - Passing: Per the assignment spec, passing is treated as conceding —
      calling pass_turn() immediately ends the game.

Testing beyond the provided suite:
    - Manually reproduced ko and suicide positions from the lecture recording.
    - Stress-tested capture logic with ladders and snapbacks.
    - Verified Chinese scoring on hand-computed 9x9 positions.
    - Tested against GNU Go. 
"""

import copy

BOARD_SIZE = 9
EMPTY, BLACK, WHITE = 0, 1, 2

_OPPONENT = {BLACK: WHITE, WHITE: BLACK}


class GoEngine:
    def __init__(self) -> None:
        self.initialize_game()

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def initialize_game(self) -> None:
        """Reset to a fresh empty 9×9 board. Black moves first."""
        self.board: list[list[int]] = [[EMPTY] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        self.current_player: int = BLACK
        self.captured: dict[int, int] = {BLACK: 0, WHITE: 0}
        self.ko_state: tuple | None = None      # forbidden board state (one move back)
        self.previous_board: tuple | None = None
        self.last_move: tuple[int, int] | None = None
        self.game_over: bool = False
        self.passed: bool = False
        self._history: list[dict] = []

    def _save_state(self) -> None:
        self._history.append({
            "board": [r[:] for r in self.board],
            "current_player": self.current_player,
            "captured": dict(self.captured),
            "ko_state": self.ko_state,
            "previous_board": self.previous_board,
            "last_move": self.last_move,
            "game_over": self.game_over,
            "passed": self.passed,
        })

    def undo(self) -> bool:
        """Restore the state from before the most recent placed stone. Returns True on success."""
        if not self._history:
            return False
        s = self._history.pop()
        self.board = [r[:] for r in s["board"]]
        self.current_player = s["current_player"]
        self.captured = dict(s["captured"])
        self.ko_state = s["ko_state"]
        self.previous_board = s["previous_board"]
        self.last_move = s["last_move"]
        self.game_over = s["game_over"]
        self.passed = s["passed"]
        return True

    def place_stone(self, row: int, col: int) -> bool:
        """Place a stone for the current player at (row, col).

        Returns True on success, False if the move is illegal or game is over.
        """
        if self.game_over:
            return False
        if not self.is_legal_move(row, col):
            return False

        self._save_state()
        prev_snap = self._board_as_tuple()

        self.board[row][col] = self.current_player
        opponent = _OPPONENT[self.current_player]
        captures = self._capture_dead_groups(opponent)
        self.captured[self.current_player] += captures

        # The state that existed BEFORE this move is now forbidden for the opponent.
        self.ko_state = prev_snap
        self.previous_board = prev_snap
        self.last_move = (row, col)
        self.current_player = opponent
        return True

    def is_legal_move(self, row: int, col: int) -> bool:
        """Return True iff placing a stone at (row, col) is legal right now."""
        if self.game_over:
            return False
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return False
        if self.board[row][col] != EMPTY:
            return False

        # Work on a copy so we never mutate real state.
        test_board = [r[:] for r in self.board]
        test_board[row][col] = self.current_player
        opponent = _OPPONENT[self.current_player]

        # Capture any opponent groups that would die.
        captured_count = _capture_dead_groups_on(test_board, opponent)

        # Ko check: would the resulting position be the forbidden state?
        if self.ko_state is not None:
            candidate = tuple(tuple(r) for r in test_board)
            if candidate == self.ko_state:
                return False

        # Suicide check: after captures, does the placed group have liberties?
        group = _get_group_on(test_board, row, col)
        liberties = _get_liberties_on(test_board, group)
        if len(liberties) == 0 and captured_count == 0:
            return False

        return True

    def get_board_state(self) -> list[list[int]]:
        """Return a deep copy of the current board (mutation-safe)."""
        return [row[:] for row in self.board]

    def pass_turn(self) -> None:
        """The current player passes, which concedes the game per the spec."""
        self.game_over = True
        self.passed = True

    def is_game_over(self) -> bool:
        return self.game_over

    def compute_score(self) -> dict:
        """Compute Chinese (area) scoring and return the winner.

        Returns:
            {"black": float, "white": float, "winner": "Black" | "White"}
        """
        territory = self._flood_fill_territory()

        black_stones = sum(self.board[r][c] == BLACK
                           for r in range(BOARD_SIZE) for c in range(BOARD_SIZE))
        white_stones = sum(self.board[r][c] == WHITE
                           for r in range(BOARD_SIZE) for c in range(BOARD_SIZE))

        black_score = black_stones + territory[BLACK]
        white_score = white_stones + territory[WHITE] + 2.5  # komi

        winner = "Black" if black_score > white_score else "White"
        return {"black": black_score, "white": white_score, "winner": winner}

    def get_legal_moves(self) -> list[tuple[int, int]]:
        """Return all legal (row, col) moves for the current player."""
        moves = []
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                if self.is_legal_move(r, c):
                    moves.append((r, c))
        return moves

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _board_as_tuple(self) -> tuple:
        return tuple(tuple(row) for row in self.board)

    def _capture_dead_groups(self, player: int) -> int:
        """Remove all dead groups of `player` from self.board. Returns count."""
        return _capture_dead_groups_on(self.board, player)

    def _flood_fill_territory(self) -> dict[int, int]:
        """BFS flood-fill to assign empty regions to Black, White, or neutral."""
        visited = [[False] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        territory = {BLACK: 0, WHITE: 0}

        for start_r in range(BOARD_SIZE):
            for start_c in range(BOARD_SIZE):
                if self.board[start_r][start_c] != EMPTY or visited[start_r][start_c]:
                    continue

                region: list[tuple[int, int]] = []
                border_colors: set[int] = set()
                queue = [(start_r, start_c)]
                visited[start_r][start_c] = True

                while queue:
                    r, c = queue.pop()
                    region.append((r, c))
                    for nr, nc in _neighbors(r, c):
                        cell = self.board[nr][nc]
                        if cell == EMPTY and not visited[nr][nc]:
                            visited[nr][nc] = True
                            queue.append((nr, nc))
                        elif cell != EMPTY:
                            border_colors.add(cell)

                if border_colors == {BLACK}:
                    territory[BLACK] += len(region)
                elif border_colors == {WHITE}:
                    territory[WHITE] += len(region)
                # mixed or empty board → neutral (dame)

        return territory


# ------------------------------------------------------------------
# Module-level helpers (operate on arbitrary board arrays)
# ------------------------------------------------------------------

def _neighbors(row: int, col: int) -> list[tuple[int, int]]:
    result = []
    if row > 0:             result.append((row - 1, col))
    if row < BOARD_SIZE-1:  result.append((row + 1, col))
    if col > 0:             result.append((row, col - 1))
    if col < BOARD_SIZE-1:  result.append((row, col + 1))
    return result


def _get_group_on(board: list[list[int]], row: int, col: int) -> set[tuple[int, int]]:
    """BFS: return all stones connected to (row, col)."""
    color = board[row][col]
    if color == EMPTY:
        return set()
    visited: set[tuple[int, int]] = set()
    queue = [(row, col)]
    while queue:
        r, c = queue.pop()
        if (r, c) in visited:
            continue
        visited.add((r, c))
        for nr, nc in _neighbors(r, c):
            if board[nr][nc] == color and (nr, nc) not in visited:
                queue.append((nr, nc))
    return visited


def _get_liberties_on(board: list[list[int]], group: set[tuple[int, int]]) -> set[tuple[int, int]]:
    liberties: set[tuple[int, int]] = set()
    for r, c in group:
        for nr, nc in _neighbors(r, c):
            if board[nr][nc] == EMPTY:
                liberties.add((nr, nc))
    return liberties


def _capture_dead_groups_on(board: list[list[int]], player: int) -> int:
    """Remove all zero-liberty groups of `player` from board. Returns stone count."""
    captured = 0
    visited: set[tuple[int, int]] = set()
    for r in range(BOARD_SIZE):
        for c in range(BOARD_SIZE):
            if board[r][c] == player and (r, c) not in visited:
                group = _get_group_on(board, r, c)
                visited |= group
                if not _get_liberties_on(board, group):
                    for gr, gc in group:
                        board[gr][gc] = EMPTY
                    captured += len(group)
    return captured
