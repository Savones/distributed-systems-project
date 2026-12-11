import asyncio
import json

from websockets.asyncio.server import serve


class MatchmakingServer:
    """Assign joining peers to rooms and provide same room's peer information to joiner
    """

    def __init__(self, host, port):
        self.host = host
        self.port = port
        self.rooms = {}
        self.peer_connections = {}
        self.room_capacity = 10
        self.next_room_id = 1
        self.next_peer_id = 1

    async def handle_connection(self, websocket):
        peer_id = None

        try:
            async for message in websocket:
                data = json.loads(message)

                if data["action"] == "connect" and peer_id is None:
                    response = self.join_room(data["host"], data["port"])
                    peer_id = response["peer_id"]
                    self.peer_connections[peer_id] = websocket

                    await websocket.send(json.dumps(response))
                    print(
                        f"Peer {peer_id} connected to room {response['room_id']}."
                    )

                elif data["action"] == "leave":
                    break

        finally:
            if peer_id is not None:
                self.remove_peer(peer_id)
                self.peer_connections.pop(peer_id, None)

    def join_room(self, host, port):
        room_id = None

        for existing_id, peers in self.rooms.items():
            if len(peers) < self.room_capacity:
                room_id = existing_id
                break

        if room_id is None:
            room_id = self.next_room_id
            self.next_room_id += 1
            self.rooms[room_id] = []

        room = self.rooms[room_id]
        existing_peers = room.copy()
        role = "leader" if not room else "follower"

        peer = {
            "role": role,
            "host": host,
            "port": port,
            "peer_id": self.next_peer_id,
        }

        room.append(peer)
        self.next_peer_id += 1

        return {
            "room_id": room_id,
            "role": role,
            "peer_id": peer["peer_id"],
            "peers": existing_peers,
        }

    def remove_peer(self, peer_id):
        for room_id, peers in list(self.rooms.items()):
            self.rooms[room_id] = [
                peer for peer in peers
                if peer["peer_id"] != peer_id
            ]

            if not self.rooms[room_id]:
                del self.rooms[room_id]

        print(f"Removed peer {peer_id}.")

    async def run(self):
        async with serve(
            self.handle_connection, self.host, self.port
        ) as server:
            print(f"Server running at ws://{self.host}:{self.port}")
            await server.serve_forever()


if __name__ == "__main__":
    server = MatchmakingServer("0.0.0.0", 8000)
    asyncio.run(server.run())
