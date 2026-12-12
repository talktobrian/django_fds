from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
import datetime


class Pergunta(models.Model):
    titulo = models.CharField(max_length=200, null=False)
    detalhe = models.TextField(null=False)
    tentativa = models.TextField()
    data_criacao = models.DateTimeField("Criado em ")
    usuario = models.CharField(max_length=200, null=False, default="anônimo")

    def __str__(self):
        return "[" + str(self.id) + "] " + self.titulo

    def foi_publicado_recentemente(self):
        return self.data_criacao >= timezone.now() - datetime.timedelta(days=1)

    def string_detalhada(self):
        return "id: " + str(self.id) + "; titulo: " + self.titulo + "; detalhe: " + self.detalhe + "; tentativa: " + self.tentativa + "; data criação: " + str(self.data_criacao) + "; usuario: " + self.usuario


class Resposta(models.Model):
    pergunta = models.ForeignKey(Pergunta, on_delete=models.CASCADE)
    texto = models.TextField(null=False)
    votos = models.IntegerField(default=0)
    data_criacao = models.DateTimeField("Criado em ")
    usuario = models.CharField(max_length=200, null=False, default="anônimo")

    def __str__(self):
        return "[" + str(self.id) + "] " + self.texto

    def foi_publicado_recentemente(self):
        return self.data_criacao >= timezone.now() - datetime.timedelta(days=1)


class Feedback(models.Model):
    usuario = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )
    mensagem = models.TextField()
    data_criacao = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        if self.usuario:
            return f"Feedback de {self.usuario.username}"
        return "Feedback anônimo"


class Conversa(models.Model):
    usuario = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    titulo = models.CharField(max_length=100, blank=True)
    criada_em = models.DateTimeField(auto_now_add=True)
    atualizada_em = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.titulo or f"Conversa {self.id}"


class Mensagem(models.Model):
    PAPEIS = [("user", "Usuário"), ("assistant", "Brian")]
    AVALIACOES = [(1, "👍 Gostei"), (-1, "👎 Não gostei")]

    conversa = models.ForeignKey(Conversa, related_name="mensagens", on_delete=models.CASCADE)
    papel = models.CharField(max_length=10, choices=PAPEIS)
    texto = models.TextField()
    criada_em = models.DateTimeField(auto_now_add=True)
    # NOVO: avaliação da resposta do Brian (vazio = ninguém avaliou)
    avaliacao = models.SmallIntegerField(choices=AVALIACOES, null=True, blank=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.get_papel_display()}: {self.texto[:60]}"


class QuizResultado(models.Model):
    PERFIS = [
        ("iniciante", "Não conhece IoT"),
        ("curioso", "Conhece, mas não usa"),
        ("usuario", "Já usa IoT"),
    ]

    usuario = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    sessao = models.CharField(max_length=40, blank=True)
    pontuacao = models.PositiveIntegerField()
    perfil = models.CharField(max_length=20, choices=PERFIS)
    criado_em = models.DateTimeField(auto_now_add=True)
    contexto = models.JSONField(default=dict, blank=True)
    respostas = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-criado_em"]

    def __str__(self):
        dono = self.usuario.username if self.usuario else "visitante"
        return f"{dono} - {self.perfil}"


# NOVO: cada clique nos botões de contato (métrica de quantos clientes o BrIAn gerou)
class CliqueContato(models.Model):
    ACOES = [
        ("sim", "Sim, quero falar"),
        ("nao", "Agora não"),
        ("whatsapp", "WhatsApp"),
        ("ligar", "Ligar"),
        ("site", "Visitar o site"),
    ]

    conversa = models.ForeignKey(
        Conversa, related_name="cliques_contato",
        on_delete=models.SET_NULL, null=True, blank=True
    )
    usuario = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    sessao = models.CharField(max_length=40, blank=True)
    acao = models.CharField(max_length=10, choices=ACOES)
    resumo = models.TextField(blank=True)  # mensagem que foi para o WhatsApp (no clique em "Sim")
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-criado_em"]
        verbose_name = "clique de contato"
        verbose_name_plural = "cliques de contato"

    def __str__(self):
        dono = self.usuario.username if self.usuario else "visitante"
        return f"{self.get_acao_display()} - {dono}"