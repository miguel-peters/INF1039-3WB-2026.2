from django.urls import path

from . import consumers

websocket_urlpatterns = [
    path('ws/conversas/<int:aula_id>/<int:usuario_id>/', consumers.ChatConsumer.as_asgi())
]
    
