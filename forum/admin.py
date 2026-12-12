from django.contrib import admin

from .models import (
    Pergunta, Resposta, Feedback, Conversa, Mensagem, QuizResultado, CliqueContato,
)

admin.site.register(Pergunta)
admin.site.register(Resposta)
admin.site.register(Feedback)


class MensagemInline(admin.TabularInline):
    """Mostra as mensagens dentro da página de cada conversa."""
    model = Mensagem
    extra = 0
    can_delete = False
    fields = ("papel", "texto", "avaliacao", "criada_em")
    readonly_fields = fields


@admin.register(Conversa)
class ConversaAdmin(admin.ModelAdmin):
    list_display = ("titulo", "usuario", "criada_em", "atualizada_em")
    search_fields = ("titulo",)
    inlines = [MensagemInline]


@admin.register(Mensagem)
class MensagemAdmin(admin.ModelAdmin):
    """Filtre por "Avaliação" para ver as respostas que levaram 👎."""
    list_display = ("texto_curto", "papel", "avaliacao", "conversa", "criada_em")
    list_filter = ("avaliacao", "papel")
    search_fields = ("texto",)

    @admin.display(description="Texto")
    def texto_curto(self, obj):
        return obj.texto[:80]


@admin.register(CliqueContato)
class CliqueContatoAdmin(admin.ModelAdmin):
    """Métrica: quantas pessoas pediram contato e por qual canal."""
    list_display = ("acao", "usuario", "conversa", "criado_em")
    list_filter = ("acao", "criado_em")
    readonly_fields = ("conversa", "usuario", "sessao", "acao", "resumo", "criado_em")


@admin.register(QuizResultado)
class QuizResultadoAdmin(admin.ModelAdmin):
    list_display = ("perfil", "usuario", "pontuacao", "criado_em")
    list_filter = ("perfil",)