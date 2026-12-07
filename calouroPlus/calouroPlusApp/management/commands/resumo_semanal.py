import datetime
from django.core.mail import send_mail
from django.core.management.base import BaseCommand

from calouroPlusApp.models import Usuario, Aula


class Command(BaseCommand):

    def handle(self, *args, **options):

        today = datetime.date.today()
        weekday = today.weekday()

        subject = 'Resumo semanal do Calouro+'

        if weekday == 0:
            for usuario in Usuario.objects.all():
                if not usuario.email or not usuario.recebe('resumo_semanal'):
                    continue
                aulas = Aula.objects.filter(alunos=usuario, horario__date__gte=today)
                message = (
                    f'Olá! Você tem {aulas.count()} aula(s) marcada(s) no Calouro+.\n\n'
                    f'Veja a seguir: http://127.0.0.1:8000/minhas-aulas/'
                )

                send_mail(
                    subject,
                    message,
                    None,
                    [usuario.email],
                    fail_silently=False,
                )
            print('Segunda-feira, e-mails enviados')

        else:
            print('Não é segunda-feira')