from .models import Notificacao


def notificacoes(request):
    if request.user.is_authenticated:
        lista = Notificacao.objects.filter(
            destinatario=request.user
        )

        return {
            'notificacoes': lista[:20],
            'notificacoes_nao_lidas': lista.filter(lida=False).count()
        }

    return {
        'notificacoes': [],
        'notificacoes_nao_lidas': 0
    }
