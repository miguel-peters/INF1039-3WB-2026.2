from django.db.models import Q, F
from .models import Notificacao, Chat


def notificacoes(request):
    if request.user.is_authenticated:
        lista = Notificacao.objects.filter(
            destinatario=request.user
        )

        return {
            'notificacoes': lista[:20],
            'notificacoes_nao_lidas': lista.filter(lida=False).count(),
            'mensagens_nao_lidas': Chat.objects.filter(
                usuario_to=request.user,
                lida=False
            ).filter(
                Q(aula__tutor=request.user, aula__alunos=F('usuario_from')) |
                Q(aula__alunos=request.user, aula__tutor=F('usuario_from'))
            ).exclude(usuario_from=request.user).exists()
        }

    return {
        'notificacoes': [],
        'notificacoes_nao_lidas': 0,
        'mensagens_nao_lidas': False
    }