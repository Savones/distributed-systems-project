import math
import random

from variables import (
    SCREEN_WIDTH,
    SCREEN_HEIGHT,
    PLAYER_RADIUS,
    PLAYER_SPEED,
    BEAK_ROTATION_SPEED,
    BEAK_SIZE, SNOWBALL_RADIUS,
    SNOWBALL_SPEED,
    HIT_FLASH_DURATION
)


class Game:
    """Perform leader's computations and maintain room game state for peers
    """

    def __init__(self):
        self.state = {
            "sequence_number": 0,
            "players": {},
            "snowballs": [],
        }

    def add_player(self, peer_id):
        # Add a new player to the game state and randomize their position on the screen

        spacing = PLAYER_RADIUS * 2
        positions = [
            (x, y)
            for x in range(
                PLAYER_RADIUS, SCREEN_WIDTH - PLAYER_RADIUS + 1, spacing
            )
            for y in range(
                PLAYER_RADIUS, SCREEN_HEIGHT - PLAYER_RADIUS + 1, spacing
            )
        ]
        random.shuffle(positions)

        for x, y in positions:
            if not self.can_move_to(peer_id, x, y):
                continue

            self.state["players"][str(peer_id)] = {
                "x": x,
                "y": y,
                "target_x": x,
                "target_y": y,
                "angle": 0.0,
                "hearts": 3,
                "score": 0,
                "state": "playing",
                "hit_flash": 0.0,
            }
            return True
        return False

    def remove_player(self, peer_id):
        # Remove a player and player's snowballs from the game state

        player_id = str(peer_id)
        self.state["players"].pop(player_id, None)
        self.state["snowballs"] = [
            ball for ball in self.state["snowballs"]
            if ball["owner_id"] != player_id
        ]

    def process_input(self, peer_id, player_input):
        # Process player input depending on the input type and player's current state (playing or dead)

        player = self.state["players"][str(peer_id)]

        if player["state"] != "playing":
            if player_input.get("type") == "return_to_lobby":
                self.add_player(peer_id)
                return

        if player["state"] == "playing":
            if player_input.get("type") == "shoot":
                self.shoot(peer_id)
                return

            elif player_input.get("type") == "move":
                player["target_x"] = max(
                    PLAYER_RADIUS,
                    min(player_input["x"], SCREEN_WIDTH - PLAYER_RADIUS),
                )
                player["target_y"] = max(
                    PLAYER_RADIUS,
                    min(player_input["y"], SCREEN_HEIGHT - PLAYER_RADIUS),
                )

    def can_move_to(self, peer_id, x, y):
        # Check if a player can move to a specific position

        for other_id, other in self.state["players"].items():
            if other_id == str(peer_id) or other["state"] != "playing":
                continue

            distance_squared = (
                (x - other["x"]) ** 2
                + (y - other["y"]) ** 2
            )

            if distance_squared < (PLAYER_RADIUS * 2) ** 2:
                return False

        return True

    def shoot(self, peer_id):
        # Process player shooting a snowball, player have one snowball at a time on screen.

        player_id = str(peer_id)
        player = self.state["players"][player_id]

        if player["state"] != "playing":
            return

        if any(
            ball["owner_id"] == player_id
            for ball in self.state["snowballs"]
        ):
            return

        angle = math.radians(player["angle"])
        direction_x = math.cos(angle)
        direction_y = math.sin(angle)

        offset = PLAYER_RADIUS + BEAK_SIZE + SNOWBALL_RADIUS

        self.state["snowballs"].append({
            "owner_id": player_id,
            "x": player["x"] + direction_x * offset,
            "y": player["y"] + direction_y * offset,
            "direction_x": direction_x,
            "direction_y": direction_y,
        })

    def update_snowballs(self, dt):
        # Update snoball positions and check if snoball hit player or window border

        remaining = []

        for ball in self.state["snowballs"]:
            movement = SNOWBALL_SPEED * dt

            steps = max(1, math.ceil(movement / SNOWBALL_RADIUS))
            step_distance = movement / steps
            removed = False

            for _ in range(steps):
                ball["x"] += ball["direction_x"] * step_distance
                ball["y"] += ball["direction_y"] * step_distance

                touches_boundary = (
                    ball["x"] - SNOWBALL_RADIUS <= 0
                    or ball["x"] + SNOWBALL_RADIUS >= SCREEN_WIDTH
                    or ball["y"] - SNOWBALL_RADIUS <= 0
                    or ball["y"] + SNOWBALL_RADIUS >= SCREEN_HEIGHT
                )

                if touches_boundary:
                    removed = True
                    break

                for player_id, player in self.state["players"].items():
                    if player_id == ball["owner_id"]:
                        continue

                    if player["state"] != "playing":
                        continue

                    distance_squared = (
                        (ball["x"] - player["x"]) ** 2
                        + (ball["y"] - player["y"]) ** 2
                    )

                    hit_distance = PLAYER_RADIUS + SNOWBALL_RADIUS

                    if distance_squared <= hit_distance ** 2:
                        if player["hearts"] != 1:
                            player["hit_flash"] = HIT_FLASH_DURATION
                            player["hearts"] -= 1
                            shooter = self.state["players"].get(
                                ball["owner_id"])
                        else:
                            player["hearts"] = 0
                            player["state"] = "dead"
                            player["score"] = 0
                            shooter = self.state["players"].get(
                                ball["owner_id"])
                        if shooter is not None:
                            shooter["score"] += 1
                        removed = True
                        print(
                            f"Player {player_id} was hit by player {ball['owner_id']}!")
                        print(
                            f"Player {ball['owner_id']} score: {shooter['score']}")
                        break

                if removed:
                    break

            if not removed:
                remaining.append(ball)

        self.state["snowballs"] = remaining

    def update(self, dt):
        # Update the game state for each player and snowball

        for player in self.state["players"].values():
            player["hit_flash"] = max(0.0, player["hit_flash"] - dt)

        self.update_snowballs(dt)

        for peer_id, player in self.state["players"].items():
            if player["state"] != "playing":
                continue

            player["angle"] = (
                player["angle"] + BEAK_ROTATION_SPEED * dt
            ) % 360

            dx = player["target_x"] - player["x"]
            dy = player["target_y"] - player["y"]
            distance = math.hypot(dx, dy)

            if distance == 0:
                continue

            movement = min(PLAYER_SPEED * dt, distance)

            steps = max(1, math.ceil(movement / (PLAYER_RADIUS / 2)))
            step_x = (dx / distance) * movement / steps
            step_y = (dy / distance) * movement / steps

            for _ in range(steps):
                x = player["x"] + step_x
                y = player["y"] + step_y

                if not self.can_move_to(peer_id, x, y):
                    break

                player["x"] = x
                player["y"] = y
