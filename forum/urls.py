from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

urlpatterns = [
    path('login/', auth_views.LoginView.as_view(template_name='forum/login.html', redirect_authenticated_user=True), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('register/', views.register, name='register'),
    path('', views.index, name='index'),
    path('sobre-nos/', views.sobre_nos, name='sobre_nos'),
    path('sobre-empresa/', views.sobre_empresa, name='sobre_empresa'),
    path('ia/', views.ia_chat, name='ia_chat'),
    path('quiz/', views.quiz, name='quiz'),
    path('quiz/enviar/', views.quiz_enviar, name='quiz_enviar'),
    path('ia/nova/', views.nova_conversa, name='nova_conversa'),
    path('ia/<int:conversa_id>/', views.abrir_conversa, name='abrir_conversa'),
    path('ia/<int:conversa_id>/apagar/', views.apagar_conversa, name='apagar_conversa'),
    # NOVO: cliques nos botões de contato (WhatsApp, Ligar, Site) e avaliação 👍👎
    path('ia/contato/', views.contato_clique, name='contato_clique'),
    path('ia/mensagem/<int:mensagem_id>/avaliar/', views.avaliar_mensagem, name='avaliar_mensagem'),
]