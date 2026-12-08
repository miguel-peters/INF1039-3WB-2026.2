# BIBLIOTECAS DO PYTHON
import unicodedata
from datetime import timedelta


# BIBLIOTECAS DO DJANGO
from django.contrib.auth import authenticate, get_user_model, login, logout, update_session_auth_hash
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.contrib.auth.forms import PasswordResetForm, PasswordChangeForm
from django.db.models import Q, Avg
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.urls import reverse
from django.core.mail import send_mail
from django.http import JsonResponse
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer


# ARQUIVOS DO PROJETO
from .forms import LoginForm, FiltroAulaForm, AulaForm, CompletarCadastroForm
from .models import Aula, Usuario, Chat, Papel, Curso, Disciplina, Mensagem, Notificacao, Avaliacao
from .consumers import nome_da_sala, dados_da_mensagem

# LOGIN

def login_view(request):
    form = LoginForm(request.POST or None)

    if form.is_valid():
        email = form.cleaned_data['email']
        senha = form.cleaned_data['senha']

        usuario = Usuario.objects.filter(email__iexact=email).first()

        user = authenticate(
            request,
            username=usuario.username,
            password=senha
        ) if usuario else None

        if user is not None:
            login(request, user)
            return redirect('feed')

        form.add_error(None, 'E-mail ou senha incorretos.')

    return render(request, 'login.html', {'form': form})


# GERAR NOTIFICAÇÕES

def criar_notificacao(destinatario, tipo, mensagem, link=''):
    if not destinatario.recebe(tipo):
        return
    Notificacao.objects.create(
        destinatario=destinatario,
        tipo=tipo,
        mensagem=mensagem,
        link=link
    )


#LIMITAR SITE

def e_tutor(usuario):
    return usuario.papel is not None and usuario.papel.nome == "Tutor"


# NORMALIZAÇÃO DE TEXTO

def normalizar(texto):
    decomposto = unicodedata.normalize('NFD', texto)

    sem_acento = ''.join(
        c for c in decomposto
        if unicodedata.category(c) != 'Mn'
    )

    return sem_acento.casefold().strip()


# FEED


@login_required
def feed(request):
    aulas = Aula.objects.select_related(
        'tutor', 'disciplina'
    ).filter(
        horario__gte=timezone.now()
    ).order_by('horario')

    form = FiltroAulaForm(request.GET or None)

    if form.is_valid():
        busca = form.cleaned_data['busca']
        disciplina = form.cleaned_data['disciplina']
        modo = form.cleaned_data['modo']

        if disciplina:
            aulas = aulas.filter(disciplina=disciplina)

        if modo:
            aulas = aulas.filter(modo=modo)

        if form.cleaned_data['so_preferencias']:
            aulas = aulas.filter(
                disciplina__in=request.user.disciplinas.all()
            )

        if form.cleaned_data['so_seguindo']:
            aulas = aulas.filter(
                tutor__in=request.user.seguindo.all()
            )

        if busca:
            termo = normalizar(busca)

            ids = [
                d.id
                for d in Disciplina.objects.all()
                if termo in normalizar(d.nome)
            ]

            aulas = aulas.filter(disciplina_id__in=ids)

    return render(request, 'feed.html', {
        'aulas': aulas,
        'form': form
    })


# INSCRIÇÃO EM AULAS

@login_required
@require_POST
def inscrever(request, id):
    aula = get_object_or_404(Aula, id=id)

    if aula.horario < timezone.now():
        messages.error(request, "Essa aula já aconteceu. Não dá mais para se inscrever.")
    elif aula.tutor == request.user:
        messages.error(request, "Você não pode se inscrever na sua própria aula.")
    elif aula.alunos.filter(id=request.user.id).exists():
        messages.error(request, "Você já está inscrito nessa aula.")
    elif aula.vagas_restantes <= 0:
        messages.error(request, "Essa aula não tem mais vagas.")
    else:
        aula.alunos.add(request.user)

        criar_notificacao(
            destinatario=aula.tutor,
            tipo=Notificacao.Tipo.INSCRICAO,
            mensagem=f"{request.user.nome or 'Um aluno'} se inscreveu na sua aula de {aula.disciplina.nome}.",
            link=reverse('detalhes_aula', args=[aula.id])
        )

        messages.success(request, "Inscrição feita com sucesso!")

    return redirect('feed')


# MINHAS AULAS - FILTRO

@login_required
def minhas_aulas(request):
    agora = timezone.now()

    papel = request.GET.get('papel', 'aluno')
    if papel not in ('aluno', 'tutor'):
        papel = 'aluno'

    if not e_tutor(request.user):
        papel = 'aluno'

    aulas = Aula.objects.select_related(
        'tutor', 'disciplina'
    ).order_by('horario')

    if papel == 'tutor':
        aulas = aulas.filter(tutor=request.user)
    else:
        aulas = aulas.filter(alunos=request.user)

    total_proximas = aulas.filter(horario__gte=agora).count()
    total_passadas = aulas.filter(horario__lt=agora).count()

    filtro = request.GET.get('filtro', 'proximas')

    if papel == 'tutor':
        filtro = 'proximas'
        aulas = aulas.filter(horario__gte=agora)

    elif filtro == 'proximas':
        aulas = aulas.filter(horario__gte=agora)

    elif filtro == 'passadas':
        aulas = aulas.filter(horario__lt=agora)

    else:
        filtro = 'todas'

    contexto = {
        'aulas': aulas,
        'filtro': filtro,
        'papel_ativo': papel,
        'total_proximas': total_proximas,
        'total_passadas': total_passadas,
        'agora': agora,
    }

    return render(request, 'minhas_aulas.html', contexto)

#HISTORICO DO TUTOR

@login_required
def historico_tutor(request):
    if not e_tutor(request.user):
        messages.error(request, "Só tutores têm histórico de aulas.")
        return redirect('feed')
    
    agora = timezone.now()

    aulas_passadas = Aula.objects.filter(
        tutor=request.user,
        horario__lt=agora
    ).select_related('disciplina').order_by('-horario')

    contexto = {
        'aulas_passadas': aulas_passadas,
    }

    return render(request, 'historico_tutor.html', contexto)

# DETALHES DA AULA

@login_required
def detalhes_aula(request, aula_id):
    aula = get_object_or_404(
        Aula.objects.select_related('tutor', 'disciplina').filter(
            Q(tutor=request.user) | Q(alunos=request.user)
        ).distinct(),
        id=aula_id,

    )

    aula_passada = aula.horario < timezone.now()
    aula_finalizada = timezone.now() >= aula.horario + timedelta(minutes = aula.duracao)

    e_tutor = aula.tutor == request.user
    ja_avaliou = Avaliacao.objects.filter(aula=aula, aluno=request.user).exists()
    pode_avaliar = aula_finalizada and not e_tutor and not ja_avaliou

    alunos_inscritos = aula.alunos.all().order_by('nome') if e_tutor else []

    contexto = {
        'aula': aula,
        'aula_passada': aula_passada,
        'e_tutor': e_tutor,
        'pode_avaliar': pode_avaliar,
        'ja_avaliou': ja_avaliou,
        'alunos_inscritos': alunos_inscritos
    }

    return render(request, 'detalhes_aula.html', contexto)



# DESINSCREVER-SE DE UMA AULA

@login_required
@require_POST
def desinscrever_aula(request, aula_id):
    aula = get_object_or_404(
        Aula,
        id=aula_id,
        alunos=request.user
    )

    if aula.horario < timezone.now():
        messages.error(
            request,
            "Não é possível cancelar a inscrição em uma aula passada."
        )
        return redirect(
            f"{reverse('minhas_aulas')}?papel=aluno&filtro=passadas"
        )

    aula.alunos.remove(request.user)

    criar_notificacao(
        destinatario=aula.tutor,
        tipo=Notificacao.Tipo.CANCELAMENTO,
        mensagem=f"{request.user.nome or 'Um aluno'} cancelou a inscrição na sua aula de {aula.disciplina.nome}.",
        link=reverse('detalhes_aula', args=[aula.id])
    )

    return redirect(
        f"{reverse('minhas_aulas')}?papel=aluno"
    )

# COMPLETAR CADASTRO

@login_required
def completar_cadastro(request):
    contexto = {
        "cursos": list(Curso.objects.values("nome")),
        "disciplinas": list(Disciplina.objects.values("nome")),
    }

    if request.method == "POST":
        usuario = request.user
        nome = request.POST.get("nome", "").strip()
        nome_curso = request.POST.get("curso", "").strip()
        materias_texto = request.POST.get("materias", "")

        erros = []
        curso = None

        if nome_curso:
            curso = Curso.objects.filter(nome__iexact=nome_curso).first()
            if curso is None:
                erros.append(f'Curso não cadastrado: "{nome_curso}".')

        materias = []

        for nome_materia in materias_texto.split(","):
            nome_materia = nome_materia.strip()
            if not nome_materia:
                continue

            disciplina = Disciplina.objects.filter(
                nome__iexact=nome_materia
            ).first()

            if disciplina is None:
                erros.append(f'Matéria não cadastrada: "{nome_materia}".')
            else:
                materias.append(disciplina)

        if erros:
            contexto["erros"] = erros
            return render(request, "completar_cadastro.html", contexto)

        usuario.nome = nome
        if curso is not None:
            usuario.curso = curso

        usuario.save()
        usuario.disciplinas.set(materias)
        
        return redirect("feed")

    return render(request, "completar_cadastro.html", contexto)

# AVISOS QUE A PESSOA PODE LIGAR/DESLIGAR NO PERFIL
# (chave, título, explicação)

AVISOS_COMUNS = [
    ('resumo_semanal', 'Resumo semanal por e-mail', 'Toda segunda-feira, um e-mail com as suas aulas marcadas.'),
    ('email_mensagem', 'Nova mensagem por e-mail', 'Um e-mail quando alguém te mandar mensagem no chat.'),
    ('mensagem', 'Nova mensagem no site', 'Um aviso nas notificações quando alguém te mandar mensagem.'),
]

AVISOS_ALUNO = [
    ('alteracao', 'Aula alterada', 'Um aviso quando um tutor mudar uma aula em que você está inscrito.'),
    ('exclusao', 'Aula excluída', 'Um aviso quando um tutor excluir uma aula em que você está inscrito.'),
]

AVISOS_TUTOR = [
    ('inscricao', 'Novo aluno na aula', 'Um aviso quando um aluno se inscrever em uma aula sua.'),
    ('cancelamento', 'Inscrição cancelada', 'Um aviso quando um aluno cancelar a inscrição em uma aula sua.'),
    ('seguidor', 'Novo seguidor', 'Um aviso quando alguém começar a seguir você.'),
]


def avisos_do_usuario(usuario):
    if usuario.papel and usuario.papel.nome == 'Tutor':
        return AVISOS_COMUNS + AVISOS_TUTOR
    return AVISOS_COMUNS + AVISOS_ALUNO


# PERFIL

@login_required
def perfil(request):
    usuario = request.user
    media_avaliacoes = Avaliacao.objects.filter(aula__tutor=usuario).aggregate(Avg('nota'))
    media = media_avaliacoes['nota__avg']
    total_avaliacoes = Avaliacao.objects.filter(aula__tutor=usuario).count()
    avaliacoes = Avaliacao.objects.filter(aula__tutor=usuario).order_by('-horario')

    contexto = {
        "usuario": usuario,
        "disciplinas_disponiveis": Disciplina.objects.exclude(
            id__in=usuario.disciplinas.all()
        ),
        "media": media,
        "total_avaliacoes": total_avaliacoes,
        "avaliacoes": avaliacoes,
        "avisos": [
            {"chave": c, "titulo": t, "texto": x, "ativo": usuario.recebe(c)}
            for c, t, x in avisos_do_usuario(usuario)
        ],
    }

    return render(request, "perfil.html", contexto)

# ALTERAR FOTO DE PERFIL

@login_required
@require_POST
def alterar_foto(request):
    foto = request.FILES.get('foto')

    if foto and foto.content_type in ('image/jpeg', 'image/png') and foto.size <= 5 * 1024 * 1024:
        request.user.foto = foto
        request.user.save()

    return redirect('perfil')

# SEGUIR TUTOR

@login_required
@require_POST
def seguir_tutor(request, tutor_id):
    tutor = get_object_or_404(Usuario, id=tutor_id)
    nome = tutor.nome or tutor.username

    if tutor == request.user:
        messages.error(request, "Você não pode seguir você mesmo.")
    elif request.user.seguindo.filter(id=tutor.id).exists():
        request.user.seguindo.remove(tutor)
        messages.success(request, f"Você deixou de seguir {nome}.")
    else:
        request.user.seguindo.add(tutor)
        criar_notificacao(
            destinatario=tutor,
            tipo=Notificacao.Tipo.SEGUIDOR,
            mensagem=f"{request.user.nome or 'Um usuário'} começou a seguir você."
        )
        messages.success(request, f"Agora você segue {nome}!")

    voltar = request.POST.get('voltar', '')
    if voltar.startswith('/'):
        return redirect(voltar)
    return redirect('feed')

# SALVAR ALTERAÇÕES DO PERFIL
# (as matérias e tutores marcados com X só saem quando a pessoa clica em salvar)

@login_required
@require_POST
def salvar_perfil(request):
    materias = request.POST.getlist('remover_materias')
    tutores = request.POST.getlist('remover_tutores')
    salvou = False

    if materias or tutores:
        request.user.disciplinas.remove(*Disciplina.objects.filter(id__in=materias))
        request.user.seguindo.remove(*Usuario.objects.filter(id__in=tutores))
        salvou = True

    # O que estiver marcado fica ligado; o que não estiver marcado é desligado.
    # Avisos que não aparecem para o papel da pessoa continuam como estavam.
    marcados = request.POST.getlist('avisos')
    mostrados = [chave for chave, _, _ in avisos_do_usuario(request.user)]
    desativados = [c for c in request.user.notificacoes_desativadas if c not in mostrados]
    desativados += [c for c in mostrados if c not in marcados]
    if sorted(desativados) != sorted(request.user.notificacoes_desativadas):
        request.user.notificacoes_desativadas = desativados
        request.user.save(update_fields=['notificacoes_desativadas'])
        salvou = True

    if salvou:
        messages.success(request, "Alterações salvas com sucesso!")

    return redirect('perfil')


# ADICIONAR MATÉRIA AO PERFIL

@login_required
@require_POST
def adicionar_materia(request):
    nome = normalizar(request.POST.get('nome', '').strip())
    todas = Disciplina.objects.all()

    # 1º tenta o nome exato (sem diferenciar maiúscula nem acento);
    # 2º se não achar, aceita um pedaço do nome desde que só uma matéria combine.
    exatas = [d for d in todas if normalizar(d.nome).lower() == nome.lower()]
    parecidas = [d for d in todas if nome and nome.lower() in normalizar(d.nome).lower()]

    if len(exatas) == 1:
        disciplina = exatas[0]
    elif len(parecidas) == 1:
        disciplina = parecidas[0]
    else:
        if nome:
            messages.error(request, "Não achei essa matéria. Escolha uma das opções que aparecem ao digitar.")
        return redirect('perfil')

    if request.user.disciplinas.filter(id=disciplina.id).exists():
        messages.error(request, f"Você já tem {disciplina.nome} no seu perfil.")
    else:
        request.user.disciplinas.add(disciplina)
        messages.success(request, f"{disciplina.nome} adicionada ao seu perfil!")

    return redirect('perfil')

# EDITAR PERFIL

@login_required
def editar_perfil(request):
    form = CompletarCadastroForm(request.POST or None, usuario=request.user)

    if form.is_valid():
        form.save()
        messages.success(request, "Perfil atualizado com sucesso!")
        return redirect("perfil")

    return render(request, "editar-perfil.html", {
    "form": form,
    "cursos": list(Curso.objects.values("nome")),
    "disciplinas": list(Disciplina.objects.values("nome")),
})


# ALTERAR SENHA

@login_required
def alterar_senha(request):
    form = PasswordChangeForm(request.user, request.POST or None)

    if form.is_valid():
        usuario = form.save()
        # sem isso o Django desloga o usuário depois de trocar a senha
        update_session_auth_hash(request, usuario)
        return redirect("perfil")

    return render(request, "alterar-senha.html", {"form": form})


# SAIR

def sair(request):
    logout(request)
    return redirect("login")

# RECUPERAÇÃO DE SENHA

def esqueci_senha(request):
    mensagem = None

    if request.method == 'POST':
        form = PasswordResetForm(request.POST)

        if form.is_valid():
            email = form.cleaned_data['email']
            Usuario = get_user_model()

            usuario = Usuario.objects.filter(
                email__iexact=email
            ).first()

            if usuario:
                try:
                    form.save(
                        request=request,
                        use_https=request.is_secure(),
                        email_template_name='password_reset_email.html',
                    )
                    mensagem = f'Enviamos um link de redefinição para {email}.'

                except Exception:
                    mensagem = 'Não foi possível enviar o e-mail agora. Tente novamente mais tarde.'

            else:
                mensagem = (
                    'Não encontramos nenhuma conta cadastrada '
                    'com esse e-mail.'
                )

        else:
            mensagem = 'Digite um e-mail válido.'

    return render(request, 'esqueci-senha.html', {
        'mensagem': mensagem
    })

def email_institucional(email):
    dominio = email.lower().split("@")[-1]
    return dominio == "puc-rio.br" or dominio.endswith(".puc-rio.br")

# CADASTRO

def cadastro(request):
    papeis = Papel.objects.all()

    if request.method == "POST":
        email = request.POST.get("email", "").strip()
        senha = request.POST.get("senha", "")
        confirmar_senha = request.POST.get("confirmar_senha", "")
        nome_papel = request.POST.get("papel", "")

        if not email or not senha:
            erro = "Preencha o e-mail e a senha."

        elif Usuario.objects.filter(email__iexact=email).exists():
            erro = "Este e-mail já está cadastrado."

        elif senha != confirmar_senha:
            erro = "As senhas não coincidem."

        elif len(senha) < 8:
            erro = "A senha deve ter pelo menos 8 caracteres."

        elif nome_papel == "Tutor" and not email_institucional(email):
            erro = "Para se cadastrar como tutor, use seu e-mail institucional da PUC-Rio."

        else:
            papel = Papel.objects.filter(nome=nome_papel).first()

            usuario = Usuario.objects.create_user(
                username=email,
                email=email,
                password=senha,
                papel=papel
            )

            login(request, usuario)
            return redirect("completar_cadastro")

        return render(request, "cadastro.html", {
            "papeis": papeis,
            "erro": erro
        })

    return render(request, "cadastro.html", {
        "papeis": papeis
    })


# CHAT

@login_required
def chat(request):
    usuario = request.user
    busca = request.GET.get("busca", "").strip()

    papel = request.GET.get("papel", "aluno")
    if papel not in ("aluno", "tutor"):
        papel = "aluno"

    if not e_tutor(request.user):
        papel = 'aluno'

    if papel == "tutor":
        aulas = Aula.objects.filter(tutor=usuario).select_related("disciplina")
    else:
        aulas = Aula.objects.filter(alunos=usuario).select_related("disciplina", "tutor")

    conversas = []

    for aula in aulas:

        if papel == "tutor":
            pessoas = aula.alunos.all()
        else:
            pessoas = [aula.tutor]

        for outro in pessoas:
            if outro == usuario:
                continue

            nome = outro.nome or outro.username

            if busca:
                onde_procurar = normalizar(f"{nome} {outro.username} {aula.disciplina.nome}")
                if normalizar(busca) not in onde_procurar:
                    continue

            ultima = Chat.objects.filter(aula=aula).filter(
                Q(usuario_from=usuario, usuario_to=outro) |
                Q(usuario_from=outro, usuario_to=usuario)
            ).order_by("-horario").first()

            tem_nao_lidas = Chat.objects.filter(aula=aula, usuario_from=outro, usuario_to=usuario, lida=False).exists()

            if ultima:
                texto = ultima.mensagem or "📷 Imagem"
                horario = ultima.horario
            else:
                texto = "Nenhuma mensagem ainda"
                horario = None

            conversas.append({
                "usuario": outro,
                "disciplina": aula.disciplina.nome,
                "ultima_mensagem": texto,
                "horario": horario,
                "aula_id": aula.id,
                "tem_nao_lidas": tem_nao_lidas,
            })

    conversas.sort(
        key=lambda c: c["horario"].timestamp() if c["horario"] else 0,
        reverse=True
    )

    return render(request, "chat.html", {
        "conversas": conversas,
        "papel_ativo": papel,
        "busca": busca,
    })


# CRIAR AULA
@login_required
def criar_aula(request):
    if not e_tutor(request.user):
        messages.error(request, "Só tutores podem criar aulas.")
        return redirect('feed')

    form = AulaForm(request.POST or None)

    if form.is_valid():
        aula = form.save(commit=False)
        aula.tutor = request.user
        aula.save()
        messages.success(request, "Aula criada com sucesso!")
        return redirect('feed')

    return render(request, 'criar-aula.html', {'form': form})

def participa_da_aula(usuario, aula):
    e_tutor = aula.tutor == usuario
    e_aluno = aula.alunos.filter(id=usuario.id).exists()
    return e_tutor or e_aluno

#AVISAR QUEM RECEBEU A MENSAGEM (notifcação + email)

def avisar_mensagem(chat, url_base):
    quem_enviou = chat.usuario_from
    quem_recebeu = chat.usuario_to
    aula = chat.aula
    nome = quem_enviou.nome or quem_enviou.username
    caminho = reverse('conversas', args=[aula.id, quem_enviou.id])


    if chat.mensagem:
        aviso = "enviou uma mensagem."
        conteudo = f"{chat.mensagem}"
    else:
        aviso = "enviou uma imagem"
        conteudo = "(uma imagem)"

    criar_notificacao(
        destinatario=quem_recebeu,
        tipo=Notificacao.Tipo.MENSAGEM,
        mensagem=f"{quem_enviou.nome or 'Um usuário'} {aviso}",
        link=caminho
    )

    send_mail(
        f"Nova mensagem de {nome} no Calouro+",
        f"Olá, {quem_recebeu.nome or quem_recebeu.username}!\n\n"
        f"{nome} te mandou uma mensagem sobre a aula de {aula.disciplina.nome}:\n\n"
        f"{conteudo}\n\n"
        f"Para responder, acesse: {url_base}{caminho}",
        None,
        [quem_recebeu.email],
        fail_silently=True,
    )

    if not quem_recebeu.recebe('email_mensagem'):
        return

# MANDAR A MENSAGEM AO VIVO PARA QUEM TA COM A CONVERSA ABERTA

def transmitir_mensagem(chat):
    sala = nome_da_sala(chat.aula_id, chat.usuario_from_id, chat.usuario_to_id)
    async_to_sync(get_channel_layer().group_send)(
        sala,
        {'type': 'nova_mensagem', **dados_da_mensagem(chat)}
    )

#FUNÇÃO CONVERSAS

@login_required
def conversas(request, aula_id, usuario_id):
    eu = request.user
    outro = get_object_or_404(Usuario, id=usuario_id)
    aula = get_object_or_404(Aula, id=aula_id)
    if outro == eu or not participa_da_aula(eu, aula) or not participa_da_aula(outro, aula):
        return redirect('chat')

    mensagens = Chat.objects.filter(aula=aula).filter(
        Q(usuario_from=eu, usuario_to=outro) |
        Q(usuario_from=outro, usuario_to=eu)
    ).order_by('horario')

    mensagens.filter(usuario_to=eu, lida=False).update(lida=True)

    if request.method == 'POST':
        texto = request.POST.get('mensagem', '').strip()
        imagem = request.FILES.get('imagem')
        e_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest'

        if imagem and (imagem.content_type not in ('image/jpeg', 'image/png') or imagem.size > 5 * 1024 * 1024):
            erro = "A imagem tem que ser JPG ou PNG de até 5MB."
            if e_ajax:
                return JsonResponse({'erro': erro}, status=400)
            messages.error(request, erro)

        elif texto or imagem:
            chat = Chat.objects.create(
                aula=aula,
                usuario_from=eu,
                usuario_to=outro,
                mensagem=texto,
                imagem=imagem,
            )

            avisar_mensagem(chat, request.build_absolute_uri('/').rstrip('/'))
            transmitir_mensagem(chat)

        if e_ajax:
            return JsonResponse({'ok': True})

        return redirect('conversas', aula_id=aula.id, usuario_id=outro.id)

    return render(request, 'conversas.html', {
        'mensagens': mensagens,
        'outro': outro,
        'aula': aula,
    })

#FUNÇÃO EDITAR AULAS

@login_required
def editar_aula(request, aula_id):
    aula = get_object_or_404(
        Aula,
        id=aula_id,
        tutor=request.user
    )

    if aula.horario < timezone.now():
        messages.error(
            request,
            "Não é possível editar uma aula que já aconteceu."
        )
        return redirect('historico_tutor')

    form = AulaForm(
        request.POST or None,
        instance=aula,
        initial={'disciplina': aula.disciplina.nome}
    )

    if request.method == 'POST' and form.is_valid():
        form.save()
        for aluno in aula.alunos.all():
            criar_notificacao(
                destinatario=aluno,
                tipo=Notificacao.Tipo.ALTERACAO,
                mensagem=f"A sua aula de {aula.disciplina.nome} foi atualizada.",
                link=reverse('detalhes_aula', args=[aula.id])
            )
        return redirect(
            f"{reverse('minhas_aulas')}?papel=tutor"
        )

    return render(
        request,
        'criar-aula.html',
        {'form': form, 'aula': aula, 'editando': True}
    )

#FUNÇÃO EXCLUIR AULA

@login_required
@require_POST
def excluir_aula(request, aula_id):
    aula = get_object_or_404(
        Aula,
        id=aula_id,
        tutor=request.user
    )

    if aula.horario < timezone.now():
        messages.error(
            request,
            "Não é possível excluir uma aula que já aconteceu."
        )
        return redirect('historico_tutor')

    for aluno in aula.alunos.all():
        criar_notificacao(
            destinatario=aluno,
            tipo=Notificacao.Tipo.EXCLUSAO,
            mensagem=f"A sua aula de {aula.disciplina.nome} foi cancelada.",
            link=reverse('minhas_aulas')
        )
    aula.delete()

    return redirect(
        f"{reverse('minhas_aulas')}?papel=tutor"
    )

#MARCAR NOTIFICAÇÃO INDIVIDUAL COMO LIDA

@login_required
@require_POST
def ler_notificacao(request, notificacao_id):
    notificacao = get_object_or_404(
        Notificacao,
        id=notificacao_id,
        destinatario=request.user
    )

    notificacao.lida = True
    notificacao.save()

    return redirect(notificacao.link or 'feed')

#MARCAR TODAS AS NOTIFICAÇÕES COMO LIDA

@login_required
@require_POST
def ler_todas_notificacoes(request):
    Notificacao.objects.filter(
        destinatario=request.user,
        lida=False
    ).update(lida=True)

    return redirect('feed')


# AVALIAR AULA

@login_required
@require_POST
def avaliar_aula(request, aula_id):
    aula = get_object_or_404(Aula, id = aula_id)

    if aula.tutor == request.user or not aula.alunos.filter(id = request.user.id).exists():
        messages.error(request, 'Você não pode avaliar esta aula.')
        return redirect('minhas_aulas')

    fim_aula = aula.horario + timedelta(minutes = aula.duracao)

    if timezone.now() < fim_aula:
        messages.error(request, "Você só pode avaliar a aula após o seu término.")
        return redirect('detalhes_aula', aula_id = aula.id)

    if Avaliacao.objects.filter(aula = aula, aluno = request.user).exists():
        messages.error(request, "Você já avaliou esta aula.")
        return redirect('detalhes_aula', aula_id = aula.id)

    nota = request.POST.get('nota', '')
    comentario = request.POST.get('comentario', '').strip()

    if nota not in ('1', '2', '3', '4', '5'):
        messages.error(request, "A nota deve estar entre 1 a 5.")
        return redirect('detalhes_aula', aula_id=aula.id)

    if len (comentario) > 500:
        messages.error(request, 'O comentário deve ter no máximo 500 caracteres.')
        return redirect('detalhes_aula', aula_id=aula.id)

    avaliacao, criada = Avaliacao.objects.get_or_create(
        aula = aula,
        aluno = request.user,
        defaults={'nota': int(nota), 'comentario': comentario }
    )

    if criada:
        messages.success(request, "Avaliação enviada com sucesso!")
    else:
        messages.error(request, "Você já avaliou esta aula.")

    return redirect('detalhes_aula', aula_id=aula.id)


# PERFIL DO TUTOR

@login_required

def perfil_tutor(request, tutor_id):
    tutor = get_object_or_404(Usuario, id=tutor_id)
    avaliacoes = Avaliacao.objects.filter(aula__tutor=tutor).order_by('-horario')
    media = avaliacoes.aggregate(Avg('nota'))['nota__avg']
    total_avaliacoes = avaliacoes.count()

    contexto = {
        "tutor": tutor,
        "media": media,
        "total_avaliacoes": total_avaliacoes,
        "avaliacoes": avaliacoes,
    }

    return render(request, 'perfil_tutor.html', contexto)




    
