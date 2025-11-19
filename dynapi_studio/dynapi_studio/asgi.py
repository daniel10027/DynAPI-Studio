# dynapi_studio/asgi.py
import os
from django.core.asgi import get_asgi_application
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.auth import AuthMiddlewareStack

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "dynapi_studio.settings")

django_asgi_app = get_asgi_application()

import dynapi_core.routing  # noqa: E402

application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        "websocket": AuthMiddlewareStack(
            URLRouter(dynapi_core.routing.websocket_urlpatterns)
        ),
    }
)
