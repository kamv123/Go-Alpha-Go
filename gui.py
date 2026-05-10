"""
gui.py
======
tkinter GUI for the 9×9 Go game.
Supports Human vs AI (as Black or White), Human vs Human, and AI vs AI modes.
"""

import math
import threading
import tkinter as tk
from tkinter import messagebox

from go_engine import GoEngine, BLACK, WHITE, EMPTY, BOARD_SIZE
from mcts import MCTSPlayer

# Board layout
CELL_SIZE    = 56
INNER_MARGIN = 30
COORD_MARGIN = 16
STONE_R      = 22
BOARD_PX     = INNER_MARGIN * 2 + CELL_SIZE * (BOARD_SIZE - 1) + COORD_MARGIN * 2

# Board colors (wooden aesthetic, unchanged)
COLOR_BG          = "#C8A96E"
COLOR_LINE        = "#4A3200"
COLOR_BLACK_STONE = "#111111"
COLOR_WHITE_STONE = "#F5F5F5"
COLOR_STAR        = "#4A3200"
STAR_POINTS       = [(2, 2), (2, 6), (4, 4), (6, 2), (6, 6)]

# Light panel theme
WIN_BG    = "#EEEBE4"   # warm off-white window
PANEL_BG  = "#F5F2EC"   # panel background
TEXT_FG   = "#2C1A0E"   # primary dark-brown text
SUB_FG    = "#7A6248"   # secondary medium-brown
ACCENT    = "#8B5E1A"   # golden-brown accent
DIV_COLOR = "#D9D0C1"   # divider line
PANEL_W   = 224         # panel width px
BAR_W     = PANEL_W - 24  # probability bar width


class GoGUI:
    def __init__(self, root: tk.Tk, engine: GoEngine,
                 ai_black: MCTSPlayer, ai_white: MCTSPlayer) -> None:
        self.root        = root
        self.engine      = engine
        self.ai_black    = ai_black
        self.ai_white    = ai_white
        self.ai_thinking = False
        self.mode        = "HvAI"   # "HvAI" | "HvH" | "AIvAI"
        self.human_color = BLACK    # which color the human plays in HvAI mode

        self._build_layout()
        self._draw_empty_board()
        self._update_status()

    # ------------------------------------------------------------------
    # Layout construction
    # ------------------------------------------------------------------

    def _build_layout(self) -> None:
        self.root.configure(bg=WIN_BG)
        self.root.resizable(False, False)

        self.canvas = tk.Canvas(
            self.root, width=BOARD_PX, height=BOARD_PX,
            bg=COLOR_BG, highlightthickness=2, highlightbackground=DIV_COLOR,
        )
        self.canvas.grid(row=0, column=0, padx=(16, 8), pady=16)
        self.canvas.bind("<Button-1>", self._on_click)

        panel = tk.Frame(self.root, bg=PANEL_BG, width=PANEL_W)
        panel.grid(row=0, column=1, sticky="ns", padx=(8, 16), pady=16)
        panel.grid_propagate(False)
        self._build_panel(panel)

    def _build_panel(self, panel: tk.Frame) -> None:
        lbl = dict(bg=PANEL_BG, fg=TEXT_FG)
        sub = dict(bg=PANEL_BG, fg=SUB_FG)

        # Title
        tk.Label(panel, text="9×9 Go", bg=PANEL_BG, fg=ACCENT,
                 font=("Helvetica", 17, "bold")).pack(pady=(14, 10))

        self._hr(panel)

        # Game mode selector — uses Frame+Label so macOS respects bg/fg colors
        tk.Label(panel, text="GAME MODE", **sub,
                 font=("Helvetica", 9, "bold")).pack(pady=(9, 4))

        mode_row = tk.Frame(panel, bg=PANEL_BG)
        mode_row.pack(fill="x", padx=10, pady=(0, 6))

        self.mode_btn_frames: dict[str, tk.Frame] = {}
        self.mode_btn_labels: dict[str, tk.Label] = {}
        for text, key in [("H vs AI", "HvAI"), ("H vs H", "HvH"), ("AI vs AI", "AIvAI")]:
            f = tk.Frame(mode_row, cursor="hand2")
            f.pack(side="left", expand=True, fill="x", padx=2)
            lb = tk.Label(f, text=text, font=("Helvetica", 9, "bold"),
                          padx=4, pady=4, cursor="hand2")
            lb.pack(fill="x")
            for w in (f, lb):
                w.bind("<Button-1>", lambda e, k=key: self._set_mode(k))
            self.mode_btn_frames[key] = f
            self.mode_btn_labels[key] = lb

        # Color selector (for HvAI mode) — also Frame+Label for reliable colors
        color_row = tk.Frame(panel, bg=PANEL_BG)
        color_row.pack(fill="x", padx=10, pady=(0, 8))
        tk.Label(color_row, text="You play:", **sub,
                 font=("Helvetica", 9, "bold")).pack(side="left", padx=(0, 6))

        self.color_btn_frames: dict[int, tk.Frame] = {}
        self.color_btn_labels: dict[int, tk.Label] = {}
        for text, color in [("● Black", BLACK), ("○ White", WHITE)]:
            f = tk.Frame(color_row, cursor="hand2")
            f.pack(side="left", padx=2)
            lb = tk.Label(f, text=text, font=("Helvetica", 9), padx=5, pady=3,
                          cursor="hand2")
            lb.pack()
            for w in (f, lb):
                w.bind("<Button-1>", lambda e, c=color: self._set_human_color(c))
            self.color_btn_frames[color] = f
            self.color_btn_labels[color] = lb

        self._refresh_mode_btns()
        self._refresh_color_btns()

        self._hr(panel)

        # Turn / status
        self.lbl_turn = tk.Label(panel, text="", **lbl, font=("Helvetica", 13, "bold"))
        self.lbl_turn.pack(pady=(9, 2))
        self.lbl_status = tk.Label(panel, text="", **sub, font=("Helvetica", 10),
                                    wraplength=200)
        self.lbl_status.pack(pady=(0, 7))

        self._hr(panel)

        # Win probability
        tk.Label(panel, text="WIN PROBABILITY", **sub,
                 font=("Helvetica", 9, "bold")).pack(pady=(8, 3))
        prob_row = tk.Frame(panel, bg=PANEL_BG)
        prob_row.pack(fill="x", padx=12)
        tk.Label(prob_row, text="Black", **sub, font=("Helvetica", 9)).pack(side="left")
        tk.Label(prob_row, text="White", **sub, font=("Helvetica", 9)).pack(side="right")

        self.prob_canvas = tk.Canvas(panel, width=BAR_W, height=20,
                                      bg=WIN_BG, highlightthickness=0)
        self.prob_canvas.pack(padx=12, pady=(3, 2))
        self.lbl_prob = tk.Label(panel, text="", **sub, font=("Helvetica", 9))
        self.lbl_prob.pack(pady=(0, 7))

        self._hr(panel)

        # Score
        tk.Label(panel, text="SCORE", **sub, font=("Helvetica", 9, "bold")).pack(pady=(8, 3))
        for attr, label_text in [("lbl_score_b", "Black"), ("lbl_score_w", "White")]:
            row = tk.Frame(panel, bg=PANEL_BG)
            row.pack(fill="x", padx=16, pady=1)
            tk.Label(row, text=f"{label_text}:", **lbl, font=("Helvetica", 11),
                     width=6, anchor="w").pack(side="left")
            v = tk.Label(row, text="0.0", **lbl, font=("Helvetica", 11, "bold"))
            v.pack(side="left")
            setattr(self, attr, v)
        tk.Label(panel, text="(komi 2.5 for White)", **sub,
                 font=("Helvetica", 8)).pack(pady=(2, 7))

        self._hr(panel)

        # Captures
        tk.Label(panel, text="CAPTURES", **sub, font=("Helvetica", 9, "bold")).pack(pady=(8, 3))
        cap_row = tk.Frame(panel, bg=PANEL_BG)
        cap_row.pack(fill="x", padx=16, pady=(0, 7))
        tk.Label(cap_row, text="By Black:", **lbl, font=("Helvetica", 11)).pack(side="left")
        self.lbl_cap_black = tk.Label(cap_row, text="0", **lbl, font=("Helvetica", 11, "bold"))
        self.lbl_cap_black.pack(side="left", padx=(4, 12))
        tk.Label(cap_row, text="By White:", **lbl, font=("Helvetica", 11)).pack(side="left")
        self.lbl_cap_white = tk.Label(cap_row, text="0", **lbl, font=("Helvetica", 11, "bold"))
        self.lbl_cap_white.pack(side="left", padx=4)

        self._hr(panel)

        # Action buttons
        btn_row = tk.Frame(panel, bg=PANEL_BG)
        btn_row.pack(fill="x", padx=10, pady=(10, 6))

        self.btn_pass = tk.Button(
            btn_row, text="Pass", command=self._on_pass, relief="flat", cursor="hand2",
            bg="#FFCCCC", fg="#880000", activebackground="#FF9999", activeforeground="#880000",
            font=("Helvetica", 11, "bold"), padx=6, pady=5,
        )
        self.btn_pass.pack(side="left", expand=True, fill="x", padx=(0, 4))

        self.btn_undo = tk.Button(
            btn_row, text="Undo", command=self._on_undo, relief="flat", cursor="hand2",
            bg="#CCE0FF", fg="#003388", activebackground="#99BBFF", activeforeground="#003388",
            font=("Helvetica", 11, "bold"), padx=6, pady=5,
        )
        self.btn_undo.pack(side="left", expand=True, fill="x", padx=(4, 0))

        self.btn_new = tk.Button(
            panel, text="New Game", command=self._new_game, relief="flat", cursor="hand2",
            bg="#CCF0CC", fg="#005500", activebackground="#99DD99", activeforeground="#005500",
            font=("Helvetica", 11, "bold"), padx=8, pady=5,
        )
        self.btn_new.pack(fill="x", padx=10, pady=(0, 10))

    def _hr(self, parent: tk.Frame) -> None:
        tk.Frame(parent, bg=DIV_COLOR, height=1).pack(fill="x", padx=8)

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------

    def _draw_empty_board(self) -> None:
        self.canvas.delete("all")
        for c in range(BOARD_SIZE):
            x = COORD_MARGIN + INNER_MARGIN + c * CELL_SIZE
            y = COORD_MARGIN + INNER_MARGIN - 14
            self.canvas.create_text(x, y, text=chr(ord('A') + c),
                                    font=("Helvetica", 14, "bold"), fill=COLOR_LINE)
        for r in range(BOARD_SIZE):
            x = COORD_MARGIN + INNER_MARGIN - 14
            y = COORD_MARGIN + INNER_MARGIN + r * CELL_SIZE
            self.canvas.create_text(x, y, text=str(BOARD_SIZE - r),
                                    font=("Helvetica", 14, "bold"), fill=COLOR_LINE)
        for i in range(BOARD_SIZE):
            x0 = COORD_MARGIN + INNER_MARGIN + i * CELL_SIZE
            y0 = COORD_MARGIN + INNER_MARGIN + i * CELL_SIZE
            x1 = COORD_MARGIN + INNER_MARGIN + (BOARD_SIZE - 1) * CELL_SIZE
            y1 = COORD_MARGIN + INNER_MARGIN + (BOARD_SIZE - 1) * CELL_SIZE
            self.canvas.create_line(COORD_MARGIN + INNER_MARGIN, y0, x1, y0,
                                    fill=COLOR_LINE, width=1)
            self.canvas.create_line(x0, COORD_MARGIN + INNER_MARGIN, x0, y1,
                                    fill=COLOR_LINE, width=1)
        for r, c in STAR_POINTS:
            cx, cy = self._to_px(r, c)
            self.canvas.create_oval(cx - 4, cy - 4, cx + 4, cy + 4,
                                    fill=COLOR_STAR, outline="")

    def refresh(self) -> None:
        self._draw_empty_board()
        board = self.engine.get_board_state()
        last  = self.engine.last_move
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                cell = board[r][c]
                if cell != EMPTY:
                    self._draw_stone(r, c, cell, highlight=(last == (r, c)))
        self._update_status()

    def _draw_stone(self, row: int, col: int, color: int, highlight: bool) -> None:
        cx, cy  = self._to_px(row, col)
        fill    = COLOR_BLACK_STONE if color == BLACK else COLOR_WHITE_STONE
        outline = COLOR_WHITE_STONE if color == BLACK else COLOR_BLACK_STONE
        self.canvas.create_oval(cx - STONE_R, cy - STONE_R, cx + STONE_R, cy + STONE_R,
                                fill=fill, outline=outline, width=2)
        if highlight:
            r2  = STONE_R // 3
            dot = COLOR_WHITE_STONE if color == BLACK else COLOR_BLACK_STONE
            self.canvas.create_oval(cx - r2, cy - r2, cx + r2, cy + r2, fill=dot, outline="")

    # ------------------------------------------------------------------
    # Status / stats updates
    # ------------------------------------------------------------------

    def _update_status(self) -> None:
        if self.engine.is_game_over():
            self.lbl_turn.config(text="Game Over", fg=TEXT_FG)
            self.btn_pass.config(state="disabled")
        elif self.ai_thinking:
            name = "Black" if self.engine.current_player == BLACK else "White"
            self.lbl_turn.config(text=f"{name} AI thinking…", fg=SUB_FG)
        else:
            if self.mode == "HvH":
                name  = "Black" if self.engine.current_player == BLACK else "White"
                label = f"Turn: {name}"
            elif self.mode == "AIvAI":
                name  = "Black" if self.engine.current_player == BLACK else "White"
                label = f"Turn: {name} (AI)"
            else:  # HvAI
                if self.engine.current_player == self.human_color:
                    pname = "Black" if self.human_color == BLACK else "White"
                    label = f"Turn: {pname} (You)"
                else:
                    pname = "Black" if self.engine.current_player == BLACK else "White"
                    label = f"Turn: {pname} (AI)"
            self.lbl_turn.config(text=label, fg=TEXT_FG)

        self.lbl_cap_black.config(text=str(self.engine.captured[BLACK]))
        self.lbl_cap_white.config(text=str(self.engine.captured[WHITE]))

        score = self.engine.compute_score()
        self.lbl_score_b.config(text=f"{score['black']:.1f}")
        self.lbl_score_w.config(text=f"{score['white']:.1f}")
        self._draw_win_prob(score)

        can_undo = (bool(self.engine._history)
                    and not self.ai_thinking
                    and not self.engine.is_game_over())
        self.btn_undo.config(state="normal" if can_undo else "disabled")

    def _draw_win_prob(self, score: dict) -> None:
        # Exclude komi from the probability so the bar starts at 50/50 on an empty board.
        # Komi is only relevant for final scoring, not mid-game position strength.
        diff   = score["black"] - (score["white"] - 2.5)
        prob_b = 1.0 / (1.0 + math.exp(-diff / 10.0))

        # Avoid showing impossible-looking 0% / 100% during unfinished games
        if not self.engine.is_game_over():
            prob_b = max(0.05, min(0.95, prob_b))

        prob_w = 1.0 - prob_b

        H     = 20
        split = max(0, min(BAR_W, int(BAR_W * prob_b)))

        self.prob_canvas.delete("all")
        if split > 0:
            self.prob_canvas.create_rectangle(0, 0, split, H, fill="#333333", outline="")
        if split < BAR_W:
            self.prob_canvas.create_rectangle(split, 0, BAR_W, H, fill="#CCCCCC", outline="")
        if prob_b > 0.10:
            self.prob_canvas.create_text(split // 2, H // 2,
                                          text=f"{prob_b:.0%}", fill="#FFFFFF",
                                          font=("Helvetica", 8, "bold"))
        if prob_w > 0.10:
            self.prob_canvas.create_text(split + (BAR_W - split) // 2, H // 2,
                                          text=f"{prob_w:.0%}", fill="#333333",
                                          font=("Helvetica", 8, "bold"))
        self.lbl_prob.config(text=f"B {prob_b:.0%}  —  W {prob_w:.0%}")

    # ------------------------------------------------------------------
    # Mode / color management
    # ------------------------------------------------------------------

    def _set_mode(self, mode: str) -> None:
        self.mode = mode
        self._refresh_mode_btns()
        self._refresh_color_btns()
        self._new_game()

    def _set_human_color(self, color: int) -> None:
        if self.mode != "HvAI":
            return
        self.human_color = color
        self._refresh_color_btns()
        self._new_game()

    def _refresh_mode_btns(self) -> None:
        for key in self.mode_btn_frames:
            sel = (key == self.mode)
            bg  = ACCENT    if sel else "#E0D8CC"
            fg  = "#FFFFFF" if sel else TEXT_FG
            self.mode_btn_frames[key].config(bg=bg)
            self.mode_btn_labels[key].config(bg=bg, fg=fg)

    def _refresh_color_btns(self) -> None:
        active = (self.mode == "HvAI")
        for color in (BLACK, WHITE):
            sel = active and (color == self.human_color)
            if sel:
                bg, fg = ACCENT, "#FFFFFF"
            elif active:
                bg, fg = "#E0D8CC", TEXT_FG
            else:
                bg, fg = "#F0EDE8", "#B0A090"  # grayed out when not in HvAI mode
            self.color_btn_frames[color].config(bg=bg)
            self.color_btn_labels[color].config(bg=bg, fg=fg)

    # ------------------------------------------------------------------
    # Event handlers
    # ------------------------------------------------------------------

    def _on_click(self, event: tk.Event) -> None:
        if self.engine.is_game_over() or self.ai_thinking:
            return
        if self.mode == "AIvAI":
            return
        if self.mode == "HvAI" and self.engine.current_player != self.human_color:
            return

        cell = self._from_px(event.x, event.y)
        if cell is None:
            return
        row, col = cell

        if self.engine.place_stone(row, col):
            self.refresh()
            if self.engine.is_game_over():
                self._show_result()
            else:
                self._check_and_schedule_ai()

    def _on_pass(self) -> None:
        if self.engine.is_game_over() or self.ai_thinking:
            return
        self.engine.pass_turn()
        self.refresh()
        self._show_result()

    def _on_undo(self) -> None:
        if self.ai_thinking or not self.engine._history:
            return
        if self.mode == "HvAI":
            # Undo AI's last move + human's move before it to stay on human's turn
            self.engine.undo()
            if self.engine._history:
                self.engine.undo()
        else:
            self.engine.undo()
        self.btn_pass.config(state="normal")
        self.lbl_status.config(text="")
        self.refresh()

    def _new_game(self) -> None:
        self.ai_thinking = False
        self.engine.initialize_game()
        self.btn_pass.config(state="normal")
        self.lbl_status.config(text="")
        self.refresh()
        # AI goes first when it's AI vs AI, or when human chose to play White
        needs_ai_first = (self.mode == "AIvAI" or
                          (self.mode == "HvAI" and self.human_color == WHITE))
        if needs_ai_first:
            self.root.after(400, self._check_and_schedule_ai)

    # ------------------------------------------------------------------
    # AI scheduling
    # ------------------------------------------------------------------

    def _check_and_schedule_ai(self) -> None:
        if self.engine.is_game_over() or self.mode == "HvH":
            return
        if self.mode == "AIvAI":
            self._schedule_ai()
        elif self.mode == "HvAI" and self.engine.current_player != self.human_color:
            self._schedule_ai()

    def _schedule_ai(self) -> None:
        self.ai_thinking = True
        self._update_status()
        threading.Thread(target=self._run_ai, daemon=True).start()

    def _run_ai(self) -> None:
        ai   = self.ai_black if self.engine.current_player == BLACK else self.ai_white
        move = ai.choose_move(self.engine)
        self.root.after(0, lambda: self._apply_ai(move))

    def _apply_ai(self, move) -> None:
        self.ai_thinking = False
        if move is None:
            self.engine.pass_turn()
        else:
            self.engine.place_stone(*move)
        self.refresh()
        if self.engine.is_game_over():
            self._show_result()
        else:
            self._check_and_schedule_ai()

    # ------------------------------------------------------------------
    # Game over
    # ------------------------------------------------------------------

    def _show_result(self) -> None:
        score = self.engine.compute_score()
        self.lbl_status.config(text=f"{score['winner']} wins!")
        msg = (
            f"Game Over!\n\n"
            f"Black: {score['black']:.1f}\n"
            f"White: {score['white']:.1f}  (includes 2.5 komi)\n\n"
            f"Winner: {score['winner']}"
        )
        messagebox.showinfo("Result", msg)

    # ------------------------------------------------------------------
    # Coordinate helpers
    # ------------------------------------------------------------------

    def _to_px(self, row: int, col: int) -> tuple[int, int]:
        x = COORD_MARGIN + INNER_MARGIN + col * CELL_SIZE
        y = COORD_MARGIN + INNER_MARGIN + row * CELL_SIZE
        return x, y

    def _from_px(self, x: int, y: int) -> tuple[int, int] | None:
        col = round((x - COORD_MARGIN - INNER_MARGIN) / CELL_SIZE)
        row = round((y - COORD_MARGIN - INNER_MARGIN) / CELL_SIZE)
        if 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE:
            return row, col
        return None
