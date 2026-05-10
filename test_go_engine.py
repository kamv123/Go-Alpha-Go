"""
test_go_engine.py
=================
Unit tests for the GoEngine public interface.
Run: python3 test_go_engine.py
"""

from go_engine import GoEngine, BLACK, WHITE, EMPTY, BOARD_SIZE


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

def fresh() -> GoEngine:
    e = GoEngine()
    e.initialize_game()
    return e


def run_all():
    tests = [
        test_initialize,
        test_place_stone_basic,
        test_illegal_occupied,
        test_illegal_out_of_bounds,
        test_capture_single_stone,
        test_capture_group,
        test_ko_rule,
        test_suicide_rule,
        test_suicide_allowed_when_capturing,
        test_pass_ends_game,
        test_score_empty_board,
        test_score_black_territory,
        test_get_board_state_immutability,
        test_get_board_state_reflects_placement,
        test_legal_moves_exclude_occupied,
        test_legal_moves_exclude_suicide,
    ]
    passed = failed = 0
    for t in tests:
        try:
            t()
            print(f"  PASS  {t.__name__}")
            passed += 1
        except AssertionError as err:
            print(f"  FAIL  {t.__name__}: {err}")
            failed += 1
        except Exception as exc:
            print(f"  ERROR {t.__name__}: {exc}")
            failed += 1
    print(f"\n{passed} passed, {failed} failed out of {passed + failed}")
    return failed == 0


# ------------------------------------------------------------------
# Tests
# ------------------------------------------------------------------

def test_initialize():
    e = fresh()
    board = e.get_board_state()
    assert len(board) == BOARD_SIZE, "board should have 9 rows"
    assert all(len(row) == BOARD_SIZE for row in board), "each row should have 9 cols"
    assert all(board[r][c] == EMPTY for r in range(BOARD_SIZE) for c in range(BOARD_SIZE)), \
        "all cells should be EMPTY on init"
    assert e.current_player == BLACK, "Black should move first"
    assert not e.is_game_over()


def test_place_stone_basic():
    e = fresh()
    result = e.place_stone(4, 4)
    assert result is True, "placing on empty centre should succeed"
    board = e.get_board_state()
    assert board[4][4] == BLACK, "stone colour should be BLACK"
    assert e.current_player == WHITE, "player should switch after move"
    assert e.last_move == (4, 4)


def test_illegal_occupied():
    e = fresh()
    e.place_stone(4, 4)
    result = e.place_stone(4, 4)
    assert result is False, "placing on occupied cell should return False"


def test_illegal_out_of_bounds():
    e = fresh()
    assert e.is_legal_move(-1, 0) is False
    assert e.is_legal_move(0, BOARD_SIZE) is False
    assert e.is_legal_move(9, 9) is False


def test_capture_single_stone():
    """
    Surround a single White stone on an edge:
      . B .
      B W B   (row 0 is top)
      . B .
    White stone at (1,1), surrounded by Black at (0,1),(1,0),(1,2),(2,1).
    After Black places the last surrounding stone the White stone is captured.
    """
    e = fresh()
    # Place White stone first: Black plays elsewhere, White plays centre-ish
    # We'll set up manually by placing stones in the right order.
    # Black plays (0,1), White plays (1,1) — target stone
    e.place_stone(0, 1)  # B
    e.place_stone(1, 1)  # W  ← stone to be captured
    # Black surrounds
    e.place_stone(1, 0)  # B
    e.place_stone(8, 8)  # W dummy (must alternate)
    e.place_stone(1, 2)  # B
    e.place_stone(8, 7)  # W dummy
    e.place_stone(2, 1)  # B ← last liberty removed

    board = e.get_board_state()
    assert board[1][1] == EMPTY, "captured White stone should be removed"
    assert e.captured[BLACK] == 1, "Black should have captured 1 stone"


def test_capture_group():
    """
    Two White stones in a row, both surrounded by Black.
    W W at (0,0) and (0,1) — edge of board.
    Black at (1,0),(1,1),(0,2) captures both.
    """
    e = fresh()
    # B  W  W  .
    # B  B  B  .   ← Black fills last liberties
    moves = [
        (1, 0), (0, 0),   # B(1,0) W(0,0)
        (1, 1), (0, 1),   # B(1,1) W(0,1)
        (1, 2), (8, 8),   # B(1,2) W dummy
        (0, 2), None,     # B captures — no White move needed after capture
    ]
    for bm, wm in zip(moves[::2], moves[1::2]):
        e.place_stone(*bm)
        if wm:
            e.place_stone(*wm)

    board = e.get_board_state()
    assert board[0][0] == EMPTY, "captured W stone at (0,0) should be removed"
    assert board[0][1] == EMPTY, "captured W stone at (0,1) should be removed"
    assert e.captured[BLACK] == 2


def test_ko_rule():
    """
    Classic ko position: Black captures a White stone, creating a state that
    White could immediately recapture to return to the prior board. That
    recapture must be illegal under the ko rule.

    Position setup (. = empty, B = Black, W = White):
       col: 0 1 2 3
    row 0:  . B W .
    row 1:  B W . W
    row 2:  . B W .

    Black at (1,0) takes W at (1,1) → single capture.
    Then White attempting (1,1) again would recreate the previous board → ko violation.
    """
    e = fresh()
    b = e.board  # direct access to set up position fast

    # Place stones directly to set up the ko shape
    b[0][1] = BLACK; b[1][0] = BLACK; b[2][1] = BLACK  # Black group
    b[0][2] = WHITE; b[1][3] = WHITE; b[2][2] = WHITE  # White group
    b[1][1] = WHITE  # The stone Black will capture

    # It's Black's turn; Black captures White at (1,1) by playing (1,2)
    # but (1,2) is empty and adjacent to White's group — actually we need
    # to set up so that Black at (1,2) captures White at (1,1).
    # Easier: just place the last Black stone manually by calling place_stone.
    # Reset and use place_stone properly instead.

    e2 = fresh()
    # Build ko position via legal moves:
    # We'll construct it step-by-step with dummy moves as needed.
    # Final position before capture:
    #   B at (0,1),(1,0),(2,1) surround W at (1,1) on three sides;
    #   W at (0,2),(2,2),(1,3) are the White group adjacent to (1,2).
    #   Black will play (1,2) to capture W(1,1) (its only liberty).

    def set_stone(eng, r, c, color):
        eng.board[r][c] = color

    # Set up directly (avoids long alternation dance)
    set_stone(e2, 0, 1, BLACK)
    set_stone(e2, 1, 0, BLACK)
    set_stone(e2, 2, 1, BLACK)
    set_stone(e2, 0, 2, WHITE)
    set_stone(e2, 1, 3, WHITE)
    set_stone(e2, 2, 2, WHITE)
    set_stone(e2, 1, 1, WHITE)   # stone about to be captured
    # Black's turn; play (1,2) which captures White at (1,1)
    ok = e2.place_stone(1, 2)
    assert ok, "Black should be able to capture (1,2)"
    assert e2.board[1][1] == EMPTY, "White stone at (1,1) should be captured"

    # Now it's White's turn. Recapturing at (1,1) would recreate the board
    # state from before Black's last move → ko violation.
    assert e2.is_legal_move(1, 1) is False, "Ko: White recapture at (1,1) must be illegal"


def test_suicide_rule():
    """
    Placing a stone with no liberties that captures nothing is illegal.
    Surround (0,0) with Black stones so that a White stone there would have
    0 liberties and capture nothing.
    """
    e = fresh()
    # Black occupies (0,1) and (1,0) — the only neighbours of corner (0,0).
    e.board[0][1] = BLACK
    e.board[1][0] = BLACK
    e.current_player = WHITE
    assert e.is_legal_move(0, 0) is False, "Suicide move must be illegal"


def test_suicide_allowed_when_capturing():
    """
    A move that looks suicidal IS legal if it captures an opponent group first,
    giving the placed stone liberties.
    """
    e = fresh()
    # White stone at (0,0) surrounded by Black except (0,1).
    # Black plays at (0,1) — looks suicidal (Black group at (0,1) bordered by
    # White and the edge) BUT it captures White at (0,0), giving Black a liberty.
    # Simple version: White at (0,0), Black at (1,0) already placed.
    # Black plays (0,1): captures White at (0,0), now Black(0,1) has liberty at (0,0).
    e.board[0][0] = WHITE
    e.board[1][0] = BLACK
    e.board[1][1] = BLACK
    # (0,1) bordered by: (0,0)=W, (0,2)=E, (1,1)=B — after capturing W(0,0) it has liberty (0,0).
    e.current_player = BLACK
    assert e.is_legal_move(0, 1) is True, "Should be legal: captures opponent first"


def test_pass_ends_game():
    e = fresh()
    assert not e.is_game_over()
    e.pass_turn()
    assert e.is_game_over(), "pass_turn should end the game"


def test_score_empty_board():
    """On an empty board White wins by komi 2.5 (0+2.5 > 0+0)."""
    e = fresh()
    e.game_over = True
    result = e.compute_score()
    assert result["winner"] == "White", "White should win on empty board due to komi"
    assert result["white"] == 2.5
    assert result["black"] == 0.0


def test_score_black_territory():
    """
    Black wall at row 2, White wall at row 6.
    Rows 0-1 (18 cells) → Black territory.
    Rows 3-5 (27 cells) → bordered by both Black and White → neutral (dame).
    Rows 7-8 (18 cells) → White territory.
    Black score  = 9 stones + 18 territory = 27.
    White score  = 9 stones + 18 territory + 2.5 komi = 29.5.
    """
    e = fresh()
    for c in range(BOARD_SIZE):
        e.board[2][c] = BLACK
        e.board[6][c] = WHITE
    e.game_over = True
    result = e.compute_score()
    assert result["black"] == 27, f"Expected Black 27, got {result['black']}"
    assert result["white"] == 29.5, f"Expected White 29.5, got {result['white']}"
    assert result["winner"] == "White"


def test_get_board_state_immutability():
    """Mutating the returned board must not affect the engine's internal state."""
    e = fresh()
    e.place_stone(0, 0)
    board = e.get_board_state()
    board[0][0] = EMPTY  # corrupt the copy
    internal = e.get_board_state()
    assert internal[0][0] == BLACK, "Engine board should be unchanged after external mutation"


def test_get_board_state_reflects_placement():
    e = fresh()
    e.place_stone(3, 5)
    board = e.get_board_state()
    assert board[3][5] == BLACK


def test_legal_moves_exclude_occupied():
    e = fresh()
    e.place_stone(4, 4)
    legal = e.get_legal_moves()
    assert (4, 4) not in legal


def test_legal_moves_exclude_suicide():
    e = fresh()
    e.board[0][1] = WHITE
    e.board[1][0] = WHITE
    e.current_player = BLACK
    legal = e.get_legal_moves()
    assert (0, 0) not in legal, "suicide corner should not be a legal move"


# ------------------------------------------------------------------

if __name__ == "__main__":
    success = run_all()
    raise SystemExit(0 if success else 1)
