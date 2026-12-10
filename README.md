# The Arctic War - Distributed Systems Project

We build a multiplayer game by applying distributed systems functionality. The game's idea is that players (penguins) throw snowballs at each other. By hitting another player with a snowball, you gather points. When you are hit with a snowball, you lose a heart. Losing 3 hearts results in losing the game. You can join the same game again, but your points will be reset.

## Setting up the game

After cloning this repository run the following commands:
```bash
cd distributed-systems-project/src
```
```bash
python3 -m venv .venv
```
```bash
source .venv/bin/activate
```
```bash
pip install -r requirements.txt
```

## Starting up the game

In order to play the game a matchmaking server has to be running. The server will run on your computer in the port 8000 with the following command:
```bash
python matchmaking_server.py
```
In order to join the game as a player you have to be connected to the same network as the matchmaking server. Run the following command on a different terminal window:
```bash
python peer.py --host <YOUR_IP_ADDR> --port <PORT_NROR> --server <SERVER_IP_ADDR>:8000
```

## How to play

Move your mouse to move your character to that direction. Press spacebar to throw a snowball. You can have one snowball on the screen at a time. The snowball vanished when it hits another player or the border of the game window. Get points by hitting another player with a snowball. Player hit loses a heart and after all 3 hearts have been lost, they lose the game. Join the on-going game again by pressing the "Play Again" button. Your hearts and points will be reset.
