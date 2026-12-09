import asyncio
import pygame
import math

from variables import (
    SCREEN_WIDTH,
    SCREEN_HEIGHT,
    ICE_COLOR,
    PLAYER_COLORS,
    BEAK_COLOR,
    BEAK_SIZE,
    PLAYER_RADIUS,
    SNOWBALL_RADIUS,
    SNOWBALL_COLOR,
    HIT_FLASH_COLOR,
    SCOREBOARD_WIDTH,
    HEART_COLOR,
    LOST_HEART_COLOR
)


class GameUI:
    """Render the game's user interface and react to player inputs
    """

    def __init__(self, peers):
        pygame.init()
        pygame.display.set_caption('The Arctic War')
        self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        self.title_font = pygame.font.Font(None, 80)
        self.text_font = pygame.font.Font(None, 32)
        self.running = True
        self.clicked = False

        self.peers = peers
        self.padding = 15
        self.line_height = 35
        self.background_width = SCOREBOARD_WIDTH
        self.backround_height = (
            len(self.peers)*self.line_height + self.padding*2)

    async def events(self, peer):
        # Handle user input events

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
                return

            own_player = peer.game.state["players"].get(str(peer.peer_id))

            if own_player is None:
                continue

            if own_player["state"] != "playing":

                if event.type == pygame.MOUSEBUTTONDOWN:
                    x, y = event.pos
                    if 290 < x < 290 + 200 and 600 < y < 600 + 55:
                        await peer.submit_input({"type": "return_to_lobby"})
                continue

            elif event.type == pygame.MOUSEMOTION:
                x, y = event.pos
                await peer.submit_input({"x": x, "y": y, "type": "move"})

            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_SPACE:
                    await peer.submit_input({"type": "shoot"})

    def draw_game(self, peer):
        # Draw the ongoing game for player

        own_player = peer.game.state["players"].get(str(peer.peer_id))

        if own_player is not None and own_player["state"] == "dead":
            self.draw_game_over()
            return

        self.screen.fill(ICE_COLOR)

        # Draw players
        for peer_id, player in peer.game.state["players"].items():
            if player["state"] != "playing":
                continue

            colors = list(PLAYER_COLORS.values())
            color = colors[(int(peer_id) - 1) % len(colors)]

            if player["hit_flash"] > 0:
                color = HIT_FLASH_COLOR

            pygame.draw.circle(
                self.screen,
                color,
                (int(player["x"]), int(player["y"])),
                PLAYER_RADIUS,
            )

            self.draw_player_hearts(player)
            self.draw_beak(player)
            self.draw_eyes(player)

        self.draw_snowballs(peer)
        self.draw_scoreboard(peer)

        pygame.display.flip()

    def draw_player_hearts(self, player):
        # Draw player's hearts

        for i in range(3):
            if player["state"] == "playing":
                if player["hearts"] == 2:
                    if i == 2:
                        heart_color = LOST_HEART_COLOR
                    else:
                        heart_color = HEART_COLOR
                elif player["hearts"] == 1:
                    if i == 2 or i == 1:
                        heart_color = LOST_HEART_COLOR
                    else:
                        heart_color = HEART_COLOR
                else:
                    heart_color = HEART_COLOR

            self.draw_heart(
                self.screen,
                int(player["x"]) - 17 + i * 13,
                int(player["y"]) - PLAYER_RADIUS - 16,
                heart_color,
                pixel_size=2
            )

    def draw_beak(self, player):
        # Draw the player's rotaing beak

        angle = math.radians(player["angle"])
        cos_angle = math.cos(angle)
        sin_angle = math.sin(angle)

        points = [
            (PLAYER_RADIUS, -BEAK_SIZE / 2),
            (PLAYER_RADIUS + BEAK_SIZE, 0),
            (PLAYER_RADIUS, BEAK_SIZE / 2),
        ]

        rotated_points = [
            (
                player["x"] + x * cos_angle - y * sin_angle,
                player["y"] + x * sin_angle + y * cos_angle,
            )
            for x, y in points
        ]

        pygame.draw.polygon(self.screen, BEAK_COLOR, rotated_points)

    def draw_eyes(self, player):
        # Draw the player's eyes which rotate with the beak

        eye_width = round(PLAYER_RADIUS * 0.9)
        eye_height = round(PLAYER_RADIUS * 0.8)
        pupil_radius = max(1, round(PLAYER_RADIUS * 0.16))

        size = PLAYER_RADIUS * 4
        eyes = pygame.Surface((size, size), pygame.SRCALPHA)
        center = size // 2

        for side in (-1, 1):
            eye_rect = pygame.Rect(0, 0, eye_width, eye_height)
            eye_rect.center = (
                center + round(PLAYER_RADIUS * 0.55),
                center + side * (eye_height // 2),
            )

            pygame.draw.ellipse(eyes, (255, 255, 255), eye_rect)

            pygame.draw.circle(
                eyes,
                (0, 0, 0),
                (
                    eye_rect.centerx + eye_width // 4,
                    eye_rect.centery,
                ),
                pupil_radius,
            )

        rotated_eyes = pygame.transform.rotate(eyes, -player["angle"])

        self.screen.blit(
            rotated_eyes,
            rotated_eyes.get_rect(
                center=(round(player["x"]), round(player["y"]))
            ),
        )

    def draw_snowballs(self, peer):
        # Draw snowballs

        for ball in peer.game.state["snowballs"]:
            position = (round(ball["x"]), round(ball["y"]))

            pygame.draw.circle(
                self.screen, SNOWBALL_COLOR, position, SNOWBALL_RADIUS
            )
            pygame.draw.circle(
                self.screen, (0, 0, 0), position, SNOWBALL_RADIUS, width=2
            )

    def draw_scoreboard(self, peer):
        # Sort players by score (highest score first)
        ranked_players = sorted(
            peer.game.state["players"].items(),
            key=lambda item: (-item[1]["score"], int(item[0])),
        )

        # Calculate scoreboard background size
        background_height = (
            len(ranked_players) * self.line_height + self.padding * 2
        )

        background_rect = pygame.Rect(
            SCREEN_WIDTH - self.background_width -
            10, 10, self.background_width, background_height,
        )

        scoreboard_surface = pygame.Surface(
            (background_rect.width, background_rect.height), pygame.SRCALPHA)

        pygame.draw.rect(
            scoreboard_surface,
            (230, 210, 245, 160),
            scoreboard_surface.get_rect(),
            border_radius=16,
        )

        self.screen.blit(scoreboard_surface, background_rect.topleft)

        # Draw scores and ranks
        for rank, (peer_id, player) in enumerate(ranked_players, start=1):

            player_name = list(PLAYER_COLORS.keys())[(
                int(peer_id) - 1) % len(PLAYER_COLORS)]

            score = self.text_font.render(
                f"{rank}. {player_name}: {player['score']}",
                True,
                (45, 20, 70),
            )

            score_position = (
                background_rect.x + self.padding,
                background_rect.y + self.padding
                + (rank - 1) * self.line_height,
            )

            self.screen.blit(score, score_position)

    def draw_game_over(self):
        # Draw the game over screen for dead player

        self.screen.fill(ICE_COLOR)

        title = self.title_font.render(
            "Game Over", True, (0, 0, 0)
        )
        subtitle = self.text_font.render(
            "The other players are still playing.", True, (0, 0, 0)
        )

        center_x, center_y = self.screen.get_rect().center

        self.screen.blit(
            title,
            title.get_rect(center=(center_x, center_y - 40)),
        )
        self.screen.blit(
            subtitle,
            subtitle.get_rect(center=(center_x, center_y + 40)),
        )

        # Draw button for playing again
        self.draw_button(
            "Play Again", 290, 600, 200, 55, (216, 204, 240), (194, 176, 232))

        pygame.display.flip()

    def draw_button(self, text, x, y, width, height, color, hover_color):
        # Draw a button on the screen

        rect = pygame.Rect(x, y, width, height)
        mouse_on_it = rect.collidepoint(pygame.mouse.get_pos())

        pygame.draw.rect(
            self.screen, hover_color if mouse_on_it else color, rect, border_radius=8)
        text_style = self.text_font.render(text, True, (45, 25, 70))
        self.screen.blit(text_style, text_style.get_rect(center=rect.center))

    def draw_heart(self, surface, x, y, color, pixel_size=5):
        # Draw a heart shape on the screen

        HEART_PATTERN = [
            "011001100",
            "111111110",
            "111111110",
            "011111100",
            "001111000",
            "000110000",
        ]

        for row, line in enumerate(HEART_PATTERN):
            for col, pixel in enumerate(line):

                if pixel == "1":
                    pygame.draw.rect(
                        surface,
                        color,
                        (
                            x + col * pixel_size,
                            y + row * pixel_size,
                            pixel_size,
                            pixel_size
                        )
                    )

    async def run(self, peer):
        # Run the game loop for the peer

        while self.running:
            await self.events(peer)

            if not self.running:
                break

            self.draw_game(peer)
            await asyncio.sleep(1 / 60)

        pygame.quit()
