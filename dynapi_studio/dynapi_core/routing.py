from django.urls import path
from .ws_consumers import DynAPITableConsumer

websocket_urlpatterns = [
    path("ws/dynapi/<str:table_name>/", DynAPITableConsumer.as_asgi()),
]
