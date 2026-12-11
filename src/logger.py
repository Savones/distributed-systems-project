import asyncio
from datetime import datetime


class Logger:
    def __init__(self, peer_id=None):
        self.last_state_log = None
        self.peer_id = peer_id

    def log_state_summary(self, source, role, game_state):
        now = asyncio.get_running_loop().time()

        if (
            self.last_state_log is not None
            and now - self.last_state_log < 5
        ):
            return

        self.last_state_log = now

        players = ", ".join(
            f"P{player_id}: {player['hearts']} HP, "
            f"{player['score']} points, {player['state']}"
            for player_id, player in game_state["players"].items()
        )

        self.log(
            role,
            f"{source} | snapshot #{game_state['sequence_number']} | "
            f"{len(game_state['players'])} players | "
            f"{len(game_state['snowballs'])} snowballs",
            "STATE",
        )
        self.log(role, players or "No players", "PLAYERS")

    def log(self, role, message, category="INFO"):
        timestamp = datetime.now().strftime("%H:%M:%S")
        peer_id = self.peer_id if self.peer_id is not None else "?"

        print(
            f"{timestamp} | Peer {peer_id} | {role.upper():<10} "
            f"| {category:<10} | {message}",
            flush=True,
        )

    def print_game_state(self, role, game_state):
        print(
            f"\n--- Peer {self.peer_id} | {role} "
            f"| Update #{game_state['sequence_number']} ---"
        )
        print(
            f"{'Player':<12}"
            f"{'X':<8}"
            f"{'Y':<8}"
            f"{'Hearts':<10}"
            f"{'Score':<10}"
            f"{'State'}"
        )

        for peer_id, player in game_state["players"].items():
            label = (
                f"{peer_id} (you)"
                if peer_id == str(self.peer_id)
                else peer_id
            )

            print(
                f"{label:<12}"
                f"{player['x']:<8}"
                f"{player['y']:<8}"
                f"{player['hearts']:<10}"
                f"{player['score']:<10}"
                f"{player['state']}"
            )

        print("-" * 60, flush=True)
