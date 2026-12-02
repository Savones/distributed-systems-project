
import asyncio


class BullyElection:

    def __init__(
        self,
        peer_id,
        connections,
        send_message,
        become_leader
    ):
        self.peer_id = int(peer_id)
        self.connections = connections
        self.send_message = send_message
        self.become_leader_callback = become_leader

        self.leader_id = None
        self.election_running = False
        self.got_ok = False

    async def start_election(self):

        if self.election_running:
            return

        self.election_running = True
        self.got_ok = False

        # Find connected peers with higher IDs.
        higher = [
            int(peer_id)
            for peer_id in self.connections
            if int(peer_id) > self.peer_id
        ]

        if not higher:
            await self.become_leader()
            return

        # Send ELECTION messages to higher-ID peers.
        for peer_id in higher:
            await self.send_message(
                peer_id,
                {
                    "action": "ELECTION",
                    "sender": self.peer_id
                }
            )

        # Wait for an OK response.
        try:
            await asyncio.wait_for(
                self.wait_for_ok(),
                timeout=2
            )
        except asyncio.TimeoutError:
            await self.become_leader()
            return

        # A higher peer responded, so wait for its coordinator message.
        self.election_running = False

    async def wait_for_ok(self):
        while not self.got_ok:
            await asyncio.sleep(0.05)

    async def handle_message(self, msg):

        msg_type = msg.get("action")
        sender = int(msg.get("sender", -1))

        if msg_type == "ELECTION":

            if sender < self.peer_id:

                await self.send_message(
                    sender,
                    {
                        "action": "OK",
                        "sender": self.peer_id
                    }
                )

                asyncio.create_task(self.start_election())

        elif msg_type == "OK":

            self.got_ok = True

        elif msg_type == "COORDINATOR":

            if sender > self.peer_id:
                self.leader_id = sender
                self.election_running = False

    async def become_leader(self):

        self.leader_id = self.peer_id
        self.election_running = False

        # Update the Peer object.
        await self.become_leader_callback()

        # Announce the new leader to all connected peers.
        for peer_id in list(self.connections):
            await self.send_message(
                int(peer_id),
                {
                    "action": "COORDINATOR",
                    "sender": self.peer_id
                }
            )

        print(f"Player {self.peer_id} is the new leader!")
