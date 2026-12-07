from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


class Curso(models.Model):
    nome = models.CharField(max_length=50, unique=True)

    def __str__(self):
        return self.nome


class Papel(models.Model):
    nome = models.CharField(max_length=50, unique=True) 

    class Meta:
        verbose_name_plural = 'papéis'

    def __str__(self):
        return self.nome


class Disciplina(models.Model):
    nome = models.CharField(max_length=50, unique=True)

    def __str__(self):
        return self.nome


class Usuario(AbstractUser):
    
    nome = models.CharField(max_length=150)
    email = models.EmailField(unique=True)
    curso = models.ForeignKey(Curso, on_delete=models.SET_NULL, null=True, blank=True, related_name='usuarios')
    papel = models.ForeignKey(Papel, on_delete=models.SET_NULL, null=True, blank=True, related_name='usuarios')
    preferencias = models.TextField(blank=True)
    # Tabela de ligação Usuário/Disciplina: o Django cria a tabela intermediária sozinho
    disciplinas = models.ManyToManyField(Disciplina, blank=True, related_name='usuarios')
    foto = models.ImageField(upload_to='fotos_perfil/', blank=True, null=True)
    # Tutores que o usuário segue (quem é seguido vê a lista em "seguidores")
    seguindo = models.ManyToManyField('self', symmetrical=False, blank=True, related_name='seguidores')
    notificacoes_desativadas = models.JSONField(default=list, blank=True)
    
    def recebe(self, chave):
        return chave not in self.notificacoes_desativadas    

    def __str__(self):
        return self.nome or self.username


class Aula(models.Model):
    class Modo(models.TextChoices):
        PRESENCIAL = 'presencial', 'Presencial'
        ONLINE = 'online', 'Online'

    class Duracao(models.IntegerChoices):
        MEIA_HORA = 30, '30 minutos'
        UMA_HORA = 60, '1 hora'
        UMA_HORA_E_MEIA = 90, '1 hora e meia'
        DUAS_HORAS = 120, '2 horas'
        TRES_HORAS = 180, '3 horas'

   
    tutor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='aulas_criadas')
    disciplina = models.ForeignKey(Disciplina, on_delete=models.PROTECT, related_name='aulas')

    alunos = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name='aulas_inscritas')
    data_lancamento = models.DateTimeField(auto_now_add=True)
    preco = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    horario = models.DateTimeField()
    local = models.CharField(max_length=200, blank=True)
    quantidade_alunos = models.PositiveSmallIntegerField(default=1) 
    modo = models.CharField(max_length=10, choices=Modo.choices, default=Modo.PRESENCIAL)
    descricao = models.TextField(max_length=400, default='')
    duracao = models.PositiveSmallIntegerField(choices=Duracao.choices, default=Duracao.UMA_HORA)

    @property
    def vagas_restantes(self):
        return self.quantidade_alunos - self.alunos.count()

    def __str__(self):
        return f'{self.disciplina} com {self.tutor}'


class Chat(models.Model):

    aula = models.ForeignKey(
    Aula,
    on_delete=models.SET_NULL,
    null=True,
    blank=True,
    related_name="mensagens"
)
   
    usuario_from = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='mensagens_enviadas')
    usuario_to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='mensagens_recebidas')
    mensagem = models.TextField(blank=True)
    imagem = models.ImageField(upload_to='chat/', blank=True, null=True)
    horario = models.DateTimeField(auto_now_add=True)
    lida = models.BooleanField(default=False)

    class Meta:
        ordering = ['horario']

    def __str__(self):
        return f'{self.usuario_from} → {self.usuario_to}: {self.mensagem[:30]}'


class Mensagem(models.Model):

    aula = models.ForeignKey(
        Aula,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="mensagens_conversa",
        verbose_name="Aula"
    )

    usuario_from = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='conversa_enviadas', verbose_name="Remetente")
    usuario_to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='conversa_recebidas', verbose_name="Destinatário")
    mensagem = models.TextField(verbose_name="Mensagem")
    horario = models.DateTimeField(auto_now_add=True, verbose_name="Horário")

    class Meta:
        ordering = ['horario']
        verbose_name = "Mensagem"
        verbose_name_plural = "Mensagens"

    def __str__(self):
        return f'{self.usuario_from} → {self.usuario_to}: {self.mensagem[:30]}'

class Notificacao(models.Model):

    class Tipo(models.TextChoices):
        INSCRICAO = 'inscricao', 'Nova inscrição'
        CANCELAMENTO = 'cancelamento', 'Inscrição cancelada'
        MENSAGEM = 'mensagem', 'Nova mensagem'
        ALTERACAO = 'alteracao', 'Aula atualizada'
        EXCLUSAO = 'exclusao', 'Aula excluída'
        SEGUIDOR = 'seguidor', 'Novo seguidor'

    destinatario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notificacoes'
    )

    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    mensagem = models.TextField()
    lida = models.BooleanField(default=False)
    horario = models.DateTimeField(auto_now_add=True)
    link = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ['-horario']

    def __str__(self):
        return self.mensagem

class Avaliacao(models.Model): 
    aula = models.ForeignKey (Aula, on_delete=models.CASCADE, related_name='avaliacoes')
    aluno = models.ForeignKey (settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='avaliacoes_realizadas')
    nota = models.PositiveSmallIntegerField (choices=[(i, i) for i in range (1, 6)])
    comentario = models.TextField (max_length=500, blank=True)
    horario = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields = ['aula', 'aluno'],
                name = 'avaliacao_unica_por_aluno' 
            )
        ]

    def __str__(self):
        return f'{self.aluno} avaliou {self.aula.tutor} com nota {self.nota}'

    