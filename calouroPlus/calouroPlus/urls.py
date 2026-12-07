
"""
URL configuration for calouroPlus project.
"""

from django.contrib import admin
from django.urls import path
from django.contrib.auth import views as auth_views
from django.conf import settings
from django.conf.urls.static import static

from calouroPlusApp import views


urlpatterns = [
    path('admin/', admin.site.urls),

    # LOGIN
    path('login/', views.login_view, name='login'),

    # FEED
    path('feed/', views.feed, name='feed'),

    # MINHAS AULAS
    path('minhas-aulas/', views.minhas_aulas, name='minhas_aulas'),

    # HISTÓRICO DE AULAS DO TUTOR
    path('historico-tutor/', views.historico_tutor, name='historico_tutor'),

    # DETALHES DA AULA
    path(
        'aulas/<int:aula_id>/detalhes/',
        views.detalhes_aula,
        name='detalhes_aula'
    ),

    # DESINSCREVER-SE DA AULA
    path(
        'aulas/<int:aula_id>/desinscrever/',
        views.desinscrever_aula,
        name='desinscrever_aula'
    ),

    # AVALIAR AULA
    path('aulas/<int:aula_id>/avaliar/', views.avaliar_aula, name='avaliar_aula'),

    # INSCRIÇÃO EM AULAS
    path(
        'aula/<int:id>/inscrever/',
        views.inscrever,
        name='inscrever'
    ),

    # COMPLETAR CADASTRO
    path(
        'completar-cadastro/',
        views.completar_cadastro,
        name='completar_cadastro'
    ),

    # PERFIL
    path('perfil/', views.perfil, name='perfil'),
    path('perfil/editar/', views.editar_perfil, name='editar_perfil'),
    path('perfil/alterar-senha/', views.alterar_senha, name='alterar_senha'),
    path('perfil/foto/', views.alterar_foto, name='alterar_foto'),
    path('perfil/salvar/', views.salvar_perfil, name='salvar_perfil'),
    path('perfil/remover-materia/<int:disciplina_id>/', views.remover_materia, name='remover_materia'),
    path('perfil/adicionar-materia/', views.adicionar_materia, name='adicionar_materia'),

    # SEGUIR TUTOR
    path('tutor/<int:tutor_id>/seguir/', views.seguir_tutor, name='seguir_tutor'),

    # PERFIL DO TUTOR
    path('tutor/<int:tutor_id>/perfil/', views.perfil_tutor, name='perfil_tutor'),

    # SAIR
    path('sair/', views.sair, name='sair'),

    # ESQUECI MINHA SENHA
    path(
        'esqueci-senha/',
        views.esqueci_senha,
        name='esqueci_senha'
    ),

    # REDEFINIR SENHA
    path(
        'redefinir-senha/<uidb64>/<token>/',
        auth_views.PasswordResetConfirmView.as_view(
            template_name='esqueci-senha.html',
            success_url='/login/',
            extra_context={'redefinindo': True},
        ),
        name='password_reset_confirm'
    ),

    # CRIAR AULA
    path('criar-aula/', views.criar_aula, name='criar_aula'),

    #EDITAR/EXCLUIR AULA
    path('aulas/<int:aula_id>/editar/', views.editar_aula, name='editar_aula'),
    path('aulas/<int:aula_id>/excluir/', views.excluir_aula, name ='excluir_aula'),

    # CONVERSAS
    path('conversas/<int:aula_id>/<int:usuario_id>/', views.conversas, name='conversas'),

    # CADASTRO
    path('cadastro/', views.cadastro, name='cadastro'),

    # CHAT
    path('chat/', views.chat, name='chat'),

    # NOTIFICAÇÕES
    path('notificacoes/<int:notificacao_id>/ler/', views.ler_notificacao, name='ler_notificacao'),
    path('notificacoes/ler-todas/', views.ler_todas_notificacoes, name='ler_todas_notificacoes'),
]
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)