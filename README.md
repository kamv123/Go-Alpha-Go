# Go-Alpha-Go

A complete 9×9 Go engine with GUI and MCTS AI, written in Python.

## How to Run

```bash
python3 main.py
```

Requires Python 3.10+ (tkinter is bundled with the standard library).

## How to Run Tests

```bash
python3 test_go_engine.py
```

All 16 tests should pass.

## Rules Implemented

| Rule | Details |
|------|---------|
| Liberties / Capture | Groups with 0 liberties are removed after each move |
| Ko | Recapturing into the immediately prior board state is forbidden |
| Suicide | Placing a stone that leaves your group with 0 liberties is illegal unless it first captures an opponent group |
| Passing | Counts as conceding — game ends immediately |
| Chinese scoring | `score = stones_on_board + enclosed_empty_territory`; White receives **2.5 komi** |

## AI Strategy

Monte Carlo Tree Search (MCTS) with UCB1 selection (1.5-second budget).

1. **Selection** — walk the tree choosing the child that maximises UCB1 = Q/N + √2 · √(ln N_parent / N).  
2. **Expansion** — add one unexplored legal move to the tree.  
3. **Simulation** — play out a random game (capped at 243 moves) and record win/loss.  
4. **Backpropagation** — update visit counts and win totals up to the root.  

After the time budget expires the move with the highest visit count is chosen.

MCTS was chosen because it requires no hand-crafted board evaluation function and scales naturally with available time. It consistently outperforms simple heuristics on the large branching factor of 9×9 Go.

## File Structure

```
go_engine.py      — board, rules, capture, ko, scoring
mcts.py           — MCTS AI (UCB1 selection, random rollout)
gui.py            — tkinter GUI (board rendering, click handler, AI thread)
main.py           — entry point
test_go_engine.py — 16 unit tests for the public engine interface
README.md         — this file
```
