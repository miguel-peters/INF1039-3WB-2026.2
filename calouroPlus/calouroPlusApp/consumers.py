import json

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.utils import timezone

from .models import Aula, Chat, Usuario


def nome_da_sala(aula_id, usuario_a, usuario_b):
    menor, maior = sorted([usuario_a, usuario_b])
    return f'chat_{aula_id}_{menor}_{maior}'


def dados_da_mensagem(chat):
    return {
        'id': chat.id,
        'mensagem': chat.mensagem,
        'imagem': chat.imagem.url if chat.imagem else '',
        'de_id': chat.usuario_from_id,
        'horario': timezone.localtime(chat.horario).strftime('%H:%M'),
    }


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

        self.sala = nome_da_sala(aula_id, self.eu.id, self.outro_id)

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

        dados = await self.salvar(texto)

        await self.channel_layer.group_send(self.sala, {
            'type': 'nova_mensagem',
            **dados,
        })

    async def nova_mensagem(self, evento):
        dados = {chave: valor for chave, valor in evento.items() if chave != 'type'}
        await self.send(text_data=json.dumps(dados))

        if dados['de_id'] != self.eu.id:
            await self.marcar_como_lida(dados['id'])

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
        from .views import avisar_mensagem

        chat = Chat.objects.create(
            aula_id=self.aula_id,
            usuario_from=self.eu,
            usuario_to_id=self.outro_id,
            mensagem=texto,
        )

        avisar_mensagem(chat, self.endereco_do_site())

        return dados_da_mensagem(chat)

    def endereco_do_site(self):
        cabecalhos = dict(self.scope['headers'])
        host = cabecalhos.get(b'host', b'127.0.0.1:8000').decode()
        esquema = 'https' if self.scope.get('scheme') == 'wss' else 'http'
        return f'{esquema}://{host}'

    @database_sync_to_async
    def marcar_como_lida(self, chat_id):
        Chat.objects.filter(id=chat_id, usuario_to=self.eu).update(lida=True)