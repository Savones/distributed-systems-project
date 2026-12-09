import asyncio
import argparse
import json

from websockets.asyncio.client import connect
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed
from datetime import datetime

from game import Game
from ui import GameUI
from election import BullyElection

from variables import (
    GAME_TICK_RATE,
    HEARTBEAT_INTERVAL,
    HEARTBEAT_TIMEOUT
)


class Peer:
    """Manage peer connections and communtications
    """

    def __init__(self, host, port, server_uri):
        self.host = host
        self.port = port
        self.server_uri = server_uri

        self.peer_id = None
        self.room_id = None
        self.role = None

        self.leader = None
        self.election = None

        self.game = Game()

        self.peers = []
        self.status = "connecting"
        self.connections = {}
        self.ui = GameUI(self.peers)

        self.last_state_log = None
        self.last_heartbeat = {}

    def log_state_summary(self, source):
        now = asyncio.get_running_loop().time()

        if (
            self.last_state_log is not None
            and now - self.last_state_log < 5
        ):
            return

        self.last_state_log = now
        state = self.game.state

        players = ", ".join(
            f"P{player_id}: {player['hearts']} HP, "
            f"{player['score']} points, {player['state']}"
            for player_id, player in state["players"].items()
        )

        self.log(
            f"{source} | snapshot #{state['sequence_number']} | "
            f"{len(state['players'])} players | "
            f"{len(state['snowballs'])} snowballs",
            "STATE",
        )
        self.log(players or "No players", "PLAYERS")

    def log(self, message, category="INFO"):
        timestamp = datetime.now().strftime("%H:%M:%S")
        role = self.role or "connecting"
        peer_id = self.peer_id if self.peer_id is not None else "?"

        print(
            f"{timestamp} | Peer {peer_id} | {role.upper():<10} "
            f"| {category:<10} | {message}",
            flush=True,
        )

    def print_game_state(self):
        print(
            f"\n--- Peer {self.peer_id} | {self.role} "
            f"| Update #{self.game.state['sequence_number']} ---"
        )
        print(
            f"{'Player':<12}"
            f"{'X':<8}"
            f"{'Y':<8}"
            f"{'Hearts':<10}"
            f"{'Score':<10}"
            f"{'State'}"
        )

        for peer_id, player in self.game.state["players"].items():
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

    async def submit_input(self, player_input):
        if self.role == "leader":
            await self.handle_player_input(self.peer_id, player_input)

        elif self.leader is not None:
            await self.leader.send(json.dumps({
                "action": "input",
                "input": player_input,
            }))

    async def receive_messages(self, websocket, peer_id=None):
        sender_id = peer_id

        try:
            async for message in websocket:
                data = json.loads(message)

                if data["action"] == "hello":
                    sender_id = data["peer_id"]
                    self.connections[sender_id] = websocket

                    self.last_heartbeat[sender_id] = (
                        asyncio.get_running_loop().time()
                    )
                    self.log(f"Received hello from peer {sender_id}")

                    if self.role == "leader":

                        await websocket.send(json.dumps({
                            "action": "leader_info",
                            "leader_id": self.peer_id,
                        }))

                        self.game.add_player(sender_id)
                        self.log(f"Added player {sender_id} to the game")

                elif data["action"] == "input":
                    if self.role == "leader" and sender_id is not None:
                        await self.handle_player_input(
                            sender_id, data["input"]
                        )

                elif data["action"] == "update":
                    if self.role == "follower" and websocket is self.leader:
                        incoming_state = data["game_state"]

                        if (
                            incoming_state["sequence_number"]
                            > self.game.state["sequence_number"]
                        ):
                            self.game.state = incoming_state
                            self.log_state_summary(
                                f"Received update from leader {self.leader_id}")

                elif data["action"] == "leader_info":
                    leader_id = int(data["leader_id"])

                    if self.connections.get(leader_id) is websocket:
                        self.election.leader_id = leader_id
                        await self.on_leader_selected(leader_id)

                elif data["action"] in ("ELECTION", "OK", "COORDINATOR"):
                    self.log(
                        f"RECEIVED {data['action']} from peer {data['sender']}",
                        "ELECTION",
                    )

                    await self.election.handle_message(data)

                elif data["action"] == "heartbeat":
                    if (
                        sender_id is not None
                        and self.connections.get(sender_id) is websocket
                    ):
                        self.last_heartbeat[sender_id] = (
                            asyncio.get_running_loop().time()
                        )
                        self.log(
                            f"Received heartbeat from peer {sender_id}",
                            "HEARTBEAT",
                        )

                elif data["action"] == "leave":
                    break

        except ConnectionClosed:
            pass

        finally:
            if sender_id is not None:
                self.remove_peer(sender_id, websocket)

            await websocket.close()

    async def handle_player_input(self, peer_id, player_input):
        if self.role != "leader":
            return

        self.game.process_input(peer_id, player_input)

    async def broadcast_game_state(self):
        message = json.dumps({
            "action": "update",
            "game_state": self.game.state,
        })

        for peer_id, websocket in list(self.connections.items()):
            try:
                await websocket.send(message)
            except ConnectionClosed:
                self.remove_peer(peer_id, websocket)

    async def connect_to_peer(self, peer):
        address = f"ws://{peer['host']}:{peer['port']}"

        async with connect(address) as websocket:
            self.connections[peer["peer_id"]] = websocket

            self.last_heartbeat[peer["peer_id"]] = (
                asyncio.get_running_loop().time()
            )

            self.log(
                f"Connected to peer {peer['peer_id']} at {address}"
            )

            await websocket.send(json.dumps({
                "action": "hello",
                "peer_id": self.peer_id,
            }))

            if peer["role"] == "leader":
                self.leader = websocket
                self.leader_id = int(peer["peer_id"])

                self.election.leader_id = self.leader_id

            await self.receive_messages(websocket, peer["peer_id"])

    def remove_peer(self, peer_id, websocket):
        if self.connections.get(peer_id) is not websocket:
            return

        self.connections.pop(peer_id, None)
        self.last_heartbeat.pop(peer_id, None)

        self.peers = [
            peer for peer in self.peers
            if peer["peer_id"] != peer_id
        ]

        if self.role == "leader":
            self.game.remove_player(peer_id)

        if peer_id == self.leader_id:

            self.leader = None
            self.leader_id = None

            self.log("Leader disconnected!")

            asyncio.create_task(
                self.election.start_election())

        if websocket is self.leader:
            self.leader = None

        self.log(
            f"Connection to leader {peer_id} closed. Starting election. "
            f"Remaining connections: {sorted(self.connections)}",
            "FAILURE",
        )

    async def leave_room(self, server_websocket):
        self.status = "disconnected"
        message = json.dumps({"action": "leave"})

        sockets = [
            *list(self.connections.values()),
            server_websocket,
        ]

        for websocket in sockets:
            try:
                await websocket.send(message)
            except ConnectionClosed:
                pass

        for websocket in sockets:
            await websocket.close()

        self.connections.clear()
        self.log("Left the room")

    async def heartbeat_loop(self):
        loop = asyncio.get_running_loop()
        message = json.dumps({"action": "heartbeat"})

        while True:
            await asyncio.sleep(HEARTBEAT_INTERVAL)

            for peer_id, websocket in list(self.connections.items()):
                if self.connections.get(peer_id) is not websocket:
                    continue

                last_seen = self.last_heartbeat.get(peer_id, loop.time())
                elapsed = loop.time() - last_seen

                if elapsed > HEARTBEAT_TIMEOUT:
                    self.log(
                        f"No heartbeat from peer {peer_id} for "
                        f"{elapsed:.1f}s. Closing connection."
                    )

                    self.remove_peer(peer_id, websocket)
                    await websocket.close()
                    continue

                try:
                    await asyncio.wait_for(
                        websocket.send(message),
                        timeout=HEARTBEAT_INTERVAL,
                    )

                except (ConnectionClosed, asyncio.TimeoutError):
                    self.log(f"Heartbeat send failed for peer {peer_id}")

                    self.remove_peer(peer_id, websocket)
                    await websocket.close()

    async def game_loop(self):
        loop = asyncio.get_running_loop()
        previous_time = loop.time()

        while True:
            await asyncio.sleep(1 / GAME_TICK_RATE)

            current_time = loop.time()

            dt = min(current_time - previous_time, 0.1)
            previous_time = current_time

            # Only the current leader updates the game.
            if self.role == "leader":
                self.game.update(dt)
                self.game.state["sequence_number"] += 1
                await self.broadcast_game_state()
                self.log_state_summary(
                    f"Computed state; connected peers: {sorted(self.connections)}"
                )

    async def run(self):
        async with serve(self.receive_messages, self.host, self.port):
            print(
                f"Listening at ws://{self.host}:{self.port}",
                flush=True,
            )

            async with connect(self.server_uri) as websocket:
                await websocket.send(json.dumps({
                    "action": "connect",
                    "host": self.host,
                    "port": self.port,
                }))

                response = json.loads(await websocket.recv())

                self.peer_id = int(response["peer_id"])
                self.room_id = response["room_id"]
                self.role = response["role"]
                self.peers = response["peers"]
                self.status = "connected"

                self.log(
                    f"Joined room {self.room_id} "
                    f"at {self.host}:{self.port}"
                )

                # Set the initial leader ID.
                self.leader_id = (
                    self.peer_id if self.role == "leader" else None
                )

                # Initialize the Bully Election algorithm.
                self.election = BullyElection(
                    peer_id=self.peer_id,
                    connections=self.connections,
                    send_message=self.send_to_peer,
                    become_leader=self.on_become_leader,
                    leader_selected=self.on_leader_selected,
                )

                self.election.leader_id = self.leader_id

                # Add this peer to the game if it starts as leader.
                if self.role == "leader":
                    self.game.add_player(self.peer_id)
                    self.log(f"Added player {self.peer_id} to the game")
                    self.print_game_state()

                # Start networking.
                network_tasks = [
                    asyncio.create_task(
                        self.receive_messages(websocket)
                    )
                ]

                # Connect to the other peers.
                for peer in self.peers:
                    network_tasks.append(
                        asyncio.create_task(
                            self.connect_to_peer(peer)
                        )
                    )

                # Start the game loop on every peer.
                # Only the current leader should update the game.
                network_tasks.append(
                    asyncio.create_task(self.game_loop())
                )

                network_tasks.append(
                    asyncio.create_task(self.heartbeat_loop())
                )

                try:
                    # Run the Pygame interface.
                    await self.ui.run(self)

                finally:
                    await self.election.stop()
                    # Cancel all background tasks.
                    for task in network_tasks:
                        task.cancel()

                    await asyncio.gather(
                        *network_tasks,
                        return_exceptions=True
                    )

                    # Leave the room.
                    await self.leave_room(websocket)

    async def send_to_peer(self, peer_id, message):

        websocket = self.connections.get(peer_id)

        if websocket is None:
            self.log(f"Cannot send message: peer {peer_id} is not connected")
            return

        try:
            await websocket.send(json.dumps(message))
            if message.get("action") in ("ELECTION", "OK", "COORDINATOR"):
                self.log(
                    f"SENT {message['action']} to peer {peer_id}",
                    "ELECTION",
                )

        except ConnectionClosed:
            self.remove_peer(peer_id, websocket)

    async def on_become_leader(self):
        self.role = "leader"
        self.leader_id = self.peer_id
        self.leader = None

        connected_ids = {
            str(peer_id) for peer_id in self.connections
        }
        connected_ids.add(str(self.peer_id))

        for player_id in list(self.game.state["players"]):
            if player_id not in connected_ids:
                self.game.remove_player(player_id)

        self.last_state_log = None

        self.log(
            f"I am now leader. Continuing from local snapshot "
            f"#{self.game.state['sequence_number']}; "
            f"players retained: {list(self.game.state['players'])}",
            "LEADER",
        )

    async def on_leader_selected(self, leader_id):
        already_following = (
            self.role == "follower"
            and self.leader_id == leader_id
        )

        self.role = "follower"
        self.leader_id = leader_id
        self.leader = self.connections[leader_id]

        if not already_following:
            self.last_state_log = None
            self.log(
                f"Following leader {leader_id}. "
                "Inputs go to this peer; its snapshots update my local state.",
                "LEADER",
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--server", default="ws://127.0.0.1:8000")
    args = parser.parse_args()

    peer = Peer(args.host, args.port, args.server)
    asyncio.run(peer.run())
