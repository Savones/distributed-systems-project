import asyncio
import argparse
import json

from websockets.asyncio.client import connect
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

from game import Game
from ui import GameUI
from election import BullyElection
from logger import Logger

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
        self.logger = Logger()

        self.peers = []
        self.status = "connecting"
        self.connections = {}
        self.ui = GameUI(self.peers)
        self.last_heartbeat = {}

    async def submit_input(self, player_input):
        # Send leader player input to the leader

        if self.role == "leader":
            await self.handle_player_input(self.peer_id, player_input)

        elif self.leader is not None:
            await self.leader.send(json.dumps({
                "action": "input",
                "input": player_input,
            }))

    async def handle_hello_message(self, sender_id, websocket):
        # Handle received hello messages

        self.connections[sender_id] = websocket

        self.last_heartbeat[sender_id] = (
            asyncio.get_running_loop().time()
        )

        self.logger.log(
            self.role, f"Received hello from peer {sender_id}")

        if self.role == "leader":

            await websocket.send(json.dumps({
                "action": "leader_info",
                "leader_id": self.peer_id,
            }))

            self.game.add_player(sender_id)
            self.logger.log(
                self.role, f"Added player {sender_id} to the game")

    async def handle_input_message(self, sender_id, player_input):
        # Handle received player input messages

        if self.role == "leader" and sender_id is not None:
            await self.handle_player_input(
                sender_id, player_input
            )

    async def handle_election_message(self, message):
        # Handle received election messages (ELECTION, OK, COORDINATOR)

        self.logger.log(
            self.role,
            f"RECEIVED {message['action']} from peer {message['sender']}",
            "ELECTION",
        )

        await self.election.handle_message(message)

    async def handle_update_message(self, websocket, incoming_state):
        # Handle received game state update messages from the leader

        if self.role == "follower" and websocket is self.leader:

            if (
                incoming_state["sequence_number"]
                > self.game.state["sequence_number"]
            ):
                self.game.state = incoming_state
                self.logger.log_state_summary(
                    f"Received update from leader {self.leader_id}", self.role, self.game.state
                )

    async def handle_heartbeat_message(self, sender_id, websocket):
        # Handle received heartbeat messages from peers

        if (
            sender_id is not None
            and self.connections.get(sender_id) is websocket
        ):
            self.last_heartbeat[sender_id] = (
                asyncio.get_running_loop().time()
            )
            self.logger.log(
                self.role,
                f"Received heartbeat from peer {sender_id}",
                "HEARTBEAT",
            )

    async def receive_messages(self, websocket, peer_id=None):
        # Receive and handle messages

        sender_id = peer_id

        try:
            async for message in websocket:
                data = json.loads(message)

                if data["action"] == "hello":
                    sender_id = int(data["peer_id"])
                    await self.handle_hello_message(sender_id, websocket)

                elif data["action"] == "input":
                    await self.handle_input_message(sender_id, data["input"])

                elif data["action"] == "update":
                    await self.handle_update_message(websocket, data["game_state"])

                elif data["action"] == "leader_info":
                    leader_id = int(data["leader_id"])

                    if self.connections.get(leader_id) is websocket:
                        self.election.leader_id = leader_id
                        await self.on_leader_selected(leader_id)

                elif data["action"] in ("ELECTION", "OK", "COORDINATOR"):
                    await self.handle_election_message(data)

                elif data["action"] == "heartbeat":
                    await self.handle_heartbeat_message(sender_id, websocket)

                elif data["action"] == "leave":
                    break

        except ConnectionClosed:
            pass

        finally:
            if sender_id is not None:
                self.remove_peer(sender_id, websocket)

            await websocket.close()

    async def handle_player_input(self, peer_id, player_input):
        # Handle player input depending on the sender's role

        if self.role != "leader":
            return
        self.game.process_input(peer_id, player_input)

    async def broadcast_game_state(self):
        # Broadcast the current game state to all connected peers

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
        # Connect to a peer and send hello message to establish the connection

        address = f"ws://{peer['host']}:{peer['port']}"

        async with connect(address) as websocket:
            self.connections[peer["peer_id"]] = websocket

            self.last_heartbeat[peer["peer_id"]] = (
                asyncio.get_running_loop().time()
            )

            self.logger.log(
                self.role,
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
        # Remove a peer from the connections and update the game state if necessary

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

            self.logger.log(self.role, "Leader disconnected!")

            asyncio.create_task(
                self.election.start_election())

        if websocket is self.leader:
            self.leader = None

        self.logger.log(
            self.role,
            f"Connection to leader {peer_id} closed. Starting election. "
            f"Remaining connections: {sorted(self.connections)}",
            "FAILURE",
        )

    async def leave_room(self, server_websocket):
        # Leave the room and notify the server and connected peers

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
        self.logger.log(self.role, "Left the room")

    async def heartbeat_loop(self):
        # Send heartbeat messages to all connected peers and check for missed heartbeats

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
                    self.logger.log(
                        self.role, f"Heartbeat send failed for peer {peer_id}")

                    self.remove_peer(peer_id, websocket)
                    await websocket.close()

    async def game_loop(self):
        # Run the game loop

        loop = asyncio.get_running_loop()
        previous_time = loop.time()

        while True:
            await asyncio.sleep(1 / GAME_TICK_RATE)

            current_time = loop.time()

            dt = min(current_time - previous_time, 0.1)
            previous_time = current_time

            if self.role == "leader":
                self.game.update(dt)
                self.game.state["sequence_number"] += 1
                await self.broadcast_game_state()
                self.logger.log_state_summary(
                    f"Computed state; connected peers: {sorted(self.connections)}",
                    self.role,
                    self.game.state
                )

    async def run(self):
        # Start the peer, connect to the server, and handle messages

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
                self.logger.peer_id = self.peer_id
                self.room_id = response["room_id"]
                self.role = response["role"]
                self.peers = response["peers"]
                self.status = "connected"

                self.logger.log(
                    self.role,
                    f"Joined room {self.room_id} "
                    f"at {self.host}:{self.port}"
                )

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

                if self.role == "leader":
                    self.game.add_player(self.peer_id)
                    self.logger.log(
                        self.role, f"Added player {self.peer_id} to the game")
                    self.logger.print_game_state(self.role, self.game.state)

                network_tasks = [
                    asyncio.create_task(
                        self.receive_messages(websocket)
                    )
                ]

                # Connect to the other peers
                for peer in self.peers:
                    network_tasks.append(
                        asyncio.create_task(
                            self.connect_to_peer(peer)
                        )
                    )

                # Start the game loop on every peer.
                network_tasks.append(
                    asyncio.create_task(self.game_loop())
                )
                network_tasks.append(
                    asyncio.create_task(self.heartbeat_loop())
                )

                try:
                    await self.ui.run(self)

                finally:
                    await self.election.stop()
                    for task in network_tasks:
                        task.cancel()

                    await asyncio.gather(
                        *network_tasks,
                        return_exceptions=True
                    )
                    await self.leave_room(websocket)

    async def send_to_peer(self, peer_id, message):
        # Send a message to a specific peer

        websocket = self.connections.get(peer_id)

        if websocket is None:
            self.logger.log(
                self.role, f"Cannot send message: peer {peer_id} is not connected")
            return

        try:
            await websocket.send(json.dumps(message))
            if message.get("action") in ("ELECTION", "OK", "COORDINATOR"):
                self.logger.log(
                    self.role,
                    f"SENT {message['action']} to peer {peer_id}",
                    "ELECTION",
                )

        except ConnectionClosed:
            self.remove_peer(peer_id, websocket)

    async def on_become_leader(self):
        # Handle becoming the leader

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

        self.logger.log(
            self.role,
            f"I am now leader. Continuing from local snapshot "
            f"#{self.game.state['sequence_number']}; "
            f"players retained: {list(self.game.state['players'])}",
            "LEADER",
        )

    async def on_leader_selected(self, leader_id):
        # Handle when a new leader is selected

        already_following = (
            self.role == "follower"
            and self.leader_id == leader_id
        )

        self.role = "follower"
        self.leader_id = leader_id
        self.leader = self.connections[leader_id]

        if not already_following:
            self.last_state_log = None
            self.logger.log(
                self.role,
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
