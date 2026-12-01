import asyncio

from peer import peer_id, peers, leader


class BullyElection:

    def __init__(self, send_message):
        self.id = peer_id
        self.players = set(peers)

        self.send_message = send_message

        self.leader = leader
        self.leader = None

        self.election_running = False
        self.got_ok = False

    async def start_election(self):

        if self.election_running:
            return

        self.election_running = True
        self.got_ok = False

        higher = [
            p for p in self.players
            if p > self.id
        ]

        if not higher:
            await self.become_leader()
            return

        # Send ELECTION to higher-ID players
        await self.send_message({
            "type": "ELECTION",
            "sender": self.id,
            "targets": higher
        })

        # Wait for OK responses
        await asyncio.sleep(2)

        if not self.got_ok:
            await self.become_leader()

        else:
            self.election_running = False

    async def handle_message(self, msg):

        msg_type = msg["type"]
        sender = msg.get("sender")

        if msg_type == "ELECTION":

            # Only respond if sender has lower ID
            if sender < self.id:

                await self.send_message({
                    "type": "OK",
                    "sender": self.id,
                    "target": sender
                })

                # Start our own election
                await self.start_election()

        elif msg_type == "OK":

            self.got_ok = True

        elif msg_type == "COORDINATOR":

            self.leader = sender
            self.election_running = False

    async def become_leader(self):

        self.leader = self.id
        self.election_running = False

        await self.send_message({
            "type": "COORDINATOR",
            "sender": self.id
        })

        print(f"Player {self.id} is the new leader!")
