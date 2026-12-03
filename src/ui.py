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
    SCOREBOARD_HEIGHT,
)


class GameUI():

    def __init__(self):
        pygame.init()
        pygame.display.set_caption('The Arctic War')
        self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        self.title_font = pygame.font.Font(None, 80)
        self.text_font = pygame.font.Font(None, 32)
        self.running = True
        self.clicked = False

    async def events(self, peer):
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
                    if 270 < x < 270 + 200 and 420 < y < 420 + 55:
                        await peer.submit_input({"type": "return_to_lobby"})
                        # submit inputtiin yhteyttä ja muuta gamea.py (miten state muuttuu)
                continue

            elif event.type == pygame.MOUSEMOTION:
                x, y = event.pos
                await self.motion(peer, x, y)

            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_SPACE:
                    await peer.submit_input({"type": "shoot"})

    def draw(self, peer):
        own_player = peer.game.state["players"].get(str(peer.peer_id))
        score_position = (SCREEN_WIDTH - SCOREBOARD_WIDTH + 10, 10)



        if own_player is not None and own_player["state"] == "dead":
            self.draw_game_over()
            return

        self.screen.fill(ICE_COLOR)

        for peer_id, player in peer.game.state["players"].items():
            if player["state"] != "playing":
                continue

            color = PLAYER_COLORS[(int(peer_id) - 1) % len(PLAYER_COLORS)]

            if player["hit_flash"] > 0:
                color = HIT_FLASH_COLOR

            pygame.draw.circle(
                self.screen,
                color,
                (int(player["x"]), int(player["y"])),
                PLAYER_RADIUS,
            )

            for i in range(3):

                if player["state"] == "playing":
                    if player["hearts"] == 2:
                        if i == 2:
                            heart_color = (0, 0, 0)
                        else:
                            heart_color = (255, 0, 0)  
                    elif player["hearts"] == 1:
                        if i == 2 or i == 1:
                              heart_color = (0, 0, 0)
                        else:
                            heart_color = (255, 0, 0)
                    else:
                        heart_color = (255, 0, 0)

                self.draw_heart(
                    self.screen,
                    int(player["x"]) - 17 + i * 13,
                    int(player["y"]) - PLAYER_RADIUS - 16,
                    heart_color,
                    pixel_size=2
                )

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


        ranked_players = sorted(
            peer.game.state["players"].items(),
            key=lambda item: (-item[1]["score"], int(item[0])),
        )

        for rank, (peer_id, player) in enumerate(ranked_players, start=1):
            score = self.text_font.render(
                f"{rank}. Player {peer_id}: {player['score']}",
                True,
                (0, 0, 0),
            )

            self.screen.blit(score, score_position)
            score_position = (score_position[0], score_position[1] + 30)

        for ball in peer.game.state["snowballs"]:
            position = (round(ball["x"]), round(ball["y"]))

            pygame.draw.circle(
                self.screen, (SNOWBALL_COLOR), position, SNOWBALL_RADIUS
            )
            pygame.draw.circle(
                self.screen, (0, 0, 0), position, SNOWBALL_RADIUS, width=1
            )

        pygame.display.flip()

    def draw_game_over(self):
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

        # button for returning to the same game room
        self.return_button = self.draw_button(
            "Play Again", 270, 420, 200, 55, (216, 204, 240), (194, 176, 232))

        pygame.display.flip()

    def draw_button(self, text, x, y, width, height, color, hover_color):
        """Draw a button on the screen."""
        rect = pygame.Rect(x, y, width, height)
        mouse_on_it = rect.collidepoint(pygame.mouse.get_pos())

        pygame.draw.rect(
            self.screen, hover_color if mouse_on_it else color, rect, border_radius=8)
        text_style = self.text_font.render(text, True, (45, 25, 70))
        self.screen.blit(text_style, text_style.get_rect(center=rect.center))

        return mouse_on_it and self.clicked
    
    def draw_heart(self, surface, x,y,color, pixel_size=5):
        """Draws a heart on the screen"""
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


    async def motion(self, peer, x, y):

        await peer.submit_input({"x": x, "y": y, "type": "move"})

    async def run(self, peer):
        while self.running:
            await self.events(peer)

            if not self.running:
                break

            self.draw(peer)
            await asyncio.sleep(1 / 60)

        pygame.quit()
