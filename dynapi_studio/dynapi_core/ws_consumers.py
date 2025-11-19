from channels.generic.websocket import AsyncJsonWebsocketConsumer


class DynAPITableConsumer(AsyncJsonWebsocketConsumer):
    """
    WebSocket pour suivre les événements CRUD sur une table dynamique.
    URL: ws://.../ws/dynapi/<table_name>/
    """

    async def connect(self):
        self.table_name = self.scope["url_route"]["kwargs"]["table_name"]
        self.group_name = f"dynapi_{self.table_name}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def dynapi_event(self, event):
        """
        Reçoit les events depuis group_send (generation.py).
        """
        await self.send_json(
            {
                "event": event.get("event"),
                "table": event.get("table"),
                "pk": event.get("pk"),
            }
        )
