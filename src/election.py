import asyncio


class BullyElection:
    """Manage leader elections using the Bully algorithm
    """

    def __init__(
        self,
        peer_id,
        connections,
        send_message,
        become_leader,
        leader_selected,
    ):
        self.peer_id = int(peer_id)
        self.connections = connections
        self.send_message = send_message
        self.become_leader_callback = become_leader
        self.leader_selected_callback = leader_selected

        self.leader_id = None
        self.election_running = False
        self.got_ok = False
        self.stopped = False
        self.election_task = None

    async def start_election(self):
        if self.stopped:
            return

        if self.election_task is not None and not self.election_task.done():
            return

        self.election_running = True
        self.election_task = asyncio.create_task(self.run_election())

    async def run_election(self):
        try:
            while not self.stopped:
                self.got_ok = False

                higher = [
                    int(peer_id)
                    for peer_id in list(self.connections)
                    if int(peer_id) > self.peer_id
                ]

                if not higher:
                    await self.become_leader()
                    return

                for peer_id in higher:
                    await self.send_message(
                        peer_id,
                        {
                            "action": "ELECTION",
                            "sender": self.peer_id,
                        },
                    )

                try:
                    await asyncio.wait_for(
                        self.wait_for_ok(),
                        timeout=2,
                    )
                except asyncio.TimeoutError:
                    await self.become_leader()
                    return

                # A coordinator announcement will cancel this task.
                await asyncio.sleep(4)

                # No announcement arrived. Repeat the election.
                print(f"Peer {self.peer_id}: retrying election")

        finally:
            if self.election_task is asyncio.current_task():
                self.election_task = None
                self.election_running = False

    async def cancel_election(self):
        task = self.election_task

        if task is not None and task is not asyncio.current_task():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

        self.election_task = None
        self.election_running = False

    async def wait_for_ok(self):
        while not self.got_ok:
            await asyncio.sleep(0.05)

    async def handle_message(self, msg):
        if self.stopped:
            return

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

                await self.start_election()

        elif msg_type == "OK":

            if self.election_running and sender > self.peer_id:
                self.got_ok = True

        elif msg_type == "COORDINATOR":

            if sender > self.peer_id:
                await self.cancel_election()
                self.leader_id = sender
                await self.leader_selected_callback(sender)

            elif sender < self.peer_id:
                await self.start_election()

    async def become_leader(self):

        self.leader_id = self.peer_id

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

    async def stop(self):
        self.stopped = True
        await self.cancel_election()
