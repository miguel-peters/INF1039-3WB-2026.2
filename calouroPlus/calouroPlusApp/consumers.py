import json

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.utils import timezone

from .models import Aula, Chat, Usuario

class ChatConsumer(AsyncJsonWebsocketConsumer):

    async def connect(self):
        self.eu = self.scope['user']
        aula_id = self.scope['url_route']['kwargs']['aula_id']
        usuario_id = self.scope['url_route']['kwargs']['usuario_id']

        if not self.eu.is_authenticated:
            await self.close()
            return

        self.aula_id = aula_id
        self.outro_id = usuario_id

        if not await self.conversa_permitida():
            await self.close()
            return

        menor, maior = sorted([self.eu.id, self.outro_id])
        self.sala = f'chat_{aula_id}_{menor}_{maior}'

        await self.channel_layer.group_add(self.sala, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):

        if hasattr(self, 'sala'):
            await self.channel_layer.group_discard(self.sala, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None):
        try: 
            texto = json.loads(text_data).get('mensagem', '')
        except (ValueError, AttributeError):
            return

        texto = str(texto).strip()
        if not texto:
            return

        chat = await self.salvar(texto)

        await self.channel_layer.group_send(self.sala, {
            'type' : 'nova_mensagem',
            'mensagem' : chat.mensagem,
            'de_id' : self.eu.id,
            'horario' : timezone.localtime(chat.horario).strftime('%H:%M'),
        })

    async def nova_mensagem(self, evento):
        await self.send(text_data=json.dumps({
            'mensagem' : evento['mensagem'],
            'de_id' : evento['de_id'],
            'horario' : evento['horario'],
        }))

    @database_sync_to_async
    def conversa_permitida(self):
        from .views import participa_da_aula

        try:
            outro = Usuario.objects.get(id=self.outro_id)
            aula = Aula.objects.get(id=self.aula_id)
        except (Usuario.DoesNotExist, Aula.DoesNotExist):
            return False

        return (
            outro != self.eu
            and participa_da_aula(self.eu, aula)
            and participa_da_aula(outro, aula)
        )

    @database_sync_to_async
    def salvar(self, texto):
        return Chat.objects.create(
            aula_id=self.aula_id,
            usuario_from=self.eu,
            usuario_to_id=self.outro_id,
            mensagem=texto,
        )