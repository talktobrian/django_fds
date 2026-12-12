"""
Testes de sistema do BrIAn (chat com IA da BZU Tech).

Rodam sem internet e sem gastar créditos da API: a chamada ao Claude é simulada.
Para rodar só estes testes:  python manage.py test forum.tests_brian
"""
from io import StringIO
from unittest import mock
from urllib.parse import unquote

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, Client
from django.urls import reverse, NoReverseMatch

from . import services
from .models import Conversa, Mensagem, QuizResultado, CliqueContato


class _Bloco:
    def __init__(self, texto):
        self.type = "text"
        self.text = texto


class _Resposta:
    def __init__(self, texto):
        self.content = [_Bloco(texto)]


def claude_responde(*textos):
    """Simula o Claude respondendo os textos na ordem."""
    return mock.patch.object(
        services.client.messages, "create",
        side_effect=[_Resposta(t) for t in textos],
    )


class BrianTestBase(TestCase):
    def setUp(self):
        # Chave falsa: a chamada ao Claude é sempre simulada nos testes
        patcher = mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": "chave-de-teste"})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = Client()
        self.url_chat = reverse("ia_chat")

    def mandar(self, texto, client=None):
        return (client or self.client).post(self.url_chat, {"message": texto})

    def logar(self, nome="ana"):
        user = User.objects.create_user(nome, password="senha-forte-123")
        self.client.force_login(user)
        return user

    def fazer_quiz(self, segmento="Alimentos e cadeia fria", opcao="0"):
        dados = {f"q{i}": opcao for i in range(1, 7)}
        dados["segmento"] = segmento
        return self.client.post(reverse("quiz_enviar"), dados)


# ---------------------------------------------------------------- códigos escondidos

class MarcadoresTests(TestCase):
    def test_tira_codigo_de_contato(self):
        texto, m = services.separar_marcadores("Resposta.\n[OFERECER_CONTATO]")
        self.assertEqual(texto, "Resposta.")
        self.assertTrue(m["contato"])
        self.assertFalse(m["explicacao"])

    def test_tira_codigo_de_explicacao(self):
        texto, m = services.separar_marcadores("Um sensor mede.\n[OFERECER_EXPLICACAO]")
        self.assertEqual(texto, "Um sensor mede.")
        self.assertTrue(m["explicacao"])

    def test_contato_tem_prioridade_sobre_explicacao(self):
        _, m = services.separar_marcadores("Oi\n[OFERECER_EXPLICACAO]\n[OFERECER_CONTATO]")
        self.assertTrue(m["contato"])
        self.assertFalse(m["explicacao"])

    def test_aceita_espacos_e_minusculas(self):
        texto, m = services.separar_marcadores("Ok [ oferecer_contato ]")
        self.assertEqual(texto, "Ok")
        self.assertTrue(m["contato"])

    def test_resposta_so_com_codigo_ganha_texto_padrao(self):
        texto, _ = services.separar_marcadores("[OFERECER_CONTATO]")
        self.assertTrue(texto)

    def test_texto_sem_codigo_fica_igual(self):
        texto, m = services.separar_marcadores("Olá!")
        self.assertEqual(texto, "Olá!")
        self.assertFalse(m["contato"] or m["explicacao"])

    def test_link_do_whatsapp_leva_a_mensagem(self):
        link = services.link_whatsapp("Olá! Tenho uma padaria.")
        self.assertIn("phone=5581992259287", link)
        self.assertIn("Olá! Tenho uma padaria.", unquote(link))


# ---------------------------------------------------------------- página do chat

class PaginaChatTests(BrianTestBase):
    def test_visitante_abre_o_chat(self):
        r = self.client.get(self.url_chat)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'class="btn-new-chat"')
        self.assertContains(r, 'id="brian-sugestoes"')
        self.assertContains(r, 'id="btn-mic"')

    def test_usuario_logado_abre_o_chat(self):
        self.logar()
        r = self.client.get(self.url_chat)
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, 'id="bzu-popup"')  # popup de login só para visitante

    def test_todas_as_rotas_do_chat_existem(self):
        # Se faltar uma rota no urls.py, a página do chat inteira quebra (NoReverseMatch)
        for nome, args in [
            ("ia_chat", []), ("quiz_enviar", []), ("nova_conversa", []),
            ("contato_clique", []), ("abrir_conversa", [1]),
            ("apagar_conversa", [1]), ("avaliar_mensagem", [1]),
        ]:
            with self.subTest(rota=nome):
                reverse(nome, args=args)

    def test_historico_aparece_sem_os_codigos(self):
        with claude_responde("Explico.\n[OFERECER_EXPLICACAO]"):
            self.mandar("o que é IoT?")
        r = self.client.get(self.url_chat)
        self.assertContains(r, "Explico.")
        self.assertNotContains(r, "OFERECER_")
        self.assertContains(r, "data-mensagem-id=")


# ---------------------------------------------------------------- conversa com o Brian

class ConversaComBrianTests(BrianTestBase):
    def test_primeira_mensagem_cria_conversa(self):
        with claude_responde("IoT é a internet das coisas."):
            r = self.mandar("o que é IoT?")
        dados = r.json()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(dados["reply"], "IoT é a internet das coisas.")
        self.assertTrue(dados["nova_conversa"])
        self.assertEqual(dados["conversa"]["titulo"], "o que é IoT?")
        self.assertEqual(Conversa.objects.count(), 1)
        self.assertEqual(Mensagem.objects.count(), 2)

    def test_segunda_mensagem_continua_a_mesma_conversa(self):
        with claude_responde("Primeira.", "Segunda."):
            id1 = self.mandar("oi").json()["conversa"]["id"]
            dados = self.mandar("e agora?").json()
        self.assertFalse(dados["nova_conversa"])
        self.assertEqual(dados["conversa"]["id"], id1)
        self.assertEqual(Conversa.objects.count(), 1)
        self.assertEqual(Mensagem.objects.count(), 4)

    def test_codigo_de_contato_vira_botao_e_fica_salvo(self):
        with claude_responde("A equipe detalha isso.\n[OFERECER_CONTATO]"):
            dados = self.mandar("quanto custa?").json()
        self.assertEqual(dados["reply"], "A equipe detalha isso.")
        self.assertTrue(dados["oferecer_contato"])
        self.assertFalse(dados["oferecer_explicacao"])
        # No banco o código fica, para o Brian saber que já ofereceu contato
        self.assertIn("[OFERECER_CONTATO]", Mensagem.objects.get(id=dados["mensagem_id"]).texto)

    def test_codigo_de_explicacao_vira_botao(self):
        with claude_responde("Sensor é...\n[OFERECER_EXPLICACAO]"):
            dados = self.mandar("o que é sensor?").json()
        self.assertTrue(dados["oferecer_explicacao"])
        self.assertFalse(dados["oferecer_contato"])

    def test_brian_recebe_o_historico_e_o_quiz(self):
        self.fazer_quiz("Indústria")
        with claude_responde("Primeira.\n[OFERECER_EXPLICACAO]", "Segunda.") as api:
            self.mandar("oi")
            self.mandar("e as máquinas?")
        chamada = api.call_args_list[1].kwargs
        textos = [m["content"] for m in chamada["messages"][:-1]]
        self.assertEqual(textos[0], "oi")
        self.assertIn("[OFERECER_EXPLICACAO]", textos[1])  # o Brian vê o que já ofereceu
        self.assertIn("Indústria", chamada["system"])
        self.assertIn("BEGINNER", chamada["system"])

    def test_mensagem_vazia_nao_chama_o_claude(self):
        with claude_responde() as api:
            r = self.mandar("")
        self.assertIn("Envie uma mensagem", r.json()["reply"])
        api.assert_not_called()
        self.assertEqual(Conversa.objects.count(), 0)

    def test_falha_da_api_avisa_e_nao_salva_nada(self):
        with mock.patch.object(services.client.messages, "create", side_effect=Exception("fora do ar")):
            r = self.mandar("oi")
        self.assertEqual(r.status_code, 200)
        self.assertIn("erro técnico", r.json()["reply"])
        self.assertNotIn("mensagem_id", r.json())
        self.assertEqual(Mensagem.objects.count(), 0)

    def test_sem_chave_da_api_avisa(self):
        with mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": ""}):
            r = self.mandar("oi")
        self.assertIn("ANTHROPIC_API_KEY", r.json()["reply"])


# ---------------------------------------------------------------- quiz e sugestões

class QuizTests(BrianTestBase):
    def test_quiz_salva_perfil_e_area(self):
        r = self.fazer_quiz("Agronegócio", opcao="3")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["perfil"], "usuario")
        q = QuizResultado.objects.get()
        self.assertEqual(q.contexto["segmento"], "Agronegócio")

    def test_quiz_incompleto_da_erro(self):
        r = self.client.post(reverse("quiz_enviar"), {"q1": "0"})
        self.assertEqual(r.status_code, 400)

    def test_pagina_traz_a_area_para_as_sugestoes(self):
        self.fazer_quiz("Comércio e varejo")
        r = self.client.get(self.url_chat)
        self.assertContains(r, 'const SEGMENTO_ATUAL = "Com')
        self.assertContains(r, "Como monitorar a geladeira e o freezer da minha loja?")

    def test_toda_area_do_quiz_tem_sugestoes(self):
        from .quiz import PERGUNTAS_CONTEXTO
        from .views import SUGESTOES_INICIAIS
        for area in PERGUNTAS_CONTEXTO[0]["opcoes"]:
            with self.subTest(area=area):
                self.assertEqual(len(SUGESTOES_INICIAIS[area]), 3)


# ---------------------------------------------------------------- barra lateral

class ConversasLateralTests(BrianTestBase):
    def criar_conversa(self, texto="o que é IoT?"):
        with claude_responde("Resposta."):
            return self.mandar(texto).json()["conversa"]["id"]

    def test_conversa_de_usuario_logado_aparece_na_lateral(self):
        self.logar()
        cid = self.criar_conversa()
        r = self.client.get(self.url_chat)
        self.assertContains(r, f'data-conversa-id="{cid}"')

    def test_nova_conversa_limpa_o_chat(self):
        self.logar()
        self.criar_conversa()
        r = self.client.post(reverse("nova_conversa"), follow=True)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context["mensagens"], [])
        self.assertEqual(len(r.context["conversas"]), 1)  # a antiga continua na lateral

    def test_nova_conversa_para_visitante(self):
        self.criar_conversa()
        r = self.client.post(reverse("nova_conversa"), follow=True)
        self.assertEqual(r.context["mensagens"], [])

    def test_abrir_conversa_antiga(self):
        self.logar()
        cid = self.criar_conversa("primeira")
        self.client.post(reverse("nova_conversa"))
        self.criar_conversa("segunda")
        r = self.client.get(reverse("abrir_conversa", args=[cid]), follow=True)
        self.assertEqual(r.context["conversa_atual_id"], cid)
        self.assertEqual(r.context["mensagens"][0]["texto"], "primeira")

    def test_apagar_conversa(self):
        self.logar()
        cid = self.criar_conversa()
        r = self.client.post(reverse("apagar_conversa", args=[cid]), follow=True)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Conversa.objects.filter(id=cid).exists())
        self.assertEqual(r.context["mensagens"], [])

    def test_apagar_duas_vezes_nao_da_erro(self):
        self.logar()
        cid = self.criar_conversa()
        self.client.post(reverse("apagar_conversa", args=[cid]))
        r = self.client.post(reverse("apagar_conversa", args=[cid]))
        self.assertEqual(r.status_code, 302)

    def test_abrir_conversa_que_nao_existe_volta_pro_chat(self):
        self.logar()
        r = self.client.get(reverse("abrir_conversa", args=[999]))
        self.assertRedirects(r, self.url_chat, fetch_redirect_response=False)

    def test_ninguem_abre_nem_apaga_conversa_de_outra_pessoa(self):
        self.logar("dona")
        cid = self.criar_conversa()
        intrusa = Client()
        intrusa.force_login(User.objects.create_user("intrusa", password="x"))
        intrusa.get(reverse("abrir_conversa", args=[cid]))
        r = intrusa.get(self.url_chat)
        self.assertIsNone(r.context["conversa_atual_id"])
        intrusa.post(reverse("apagar_conversa", args=[cid]))
        self.assertTrue(Conversa.objects.filter(id=cid).exists())

    def test_apagar_exige_login(self):
        cid = self.criar_conversa()
        r = self.client.post(reverse("apagar_conversa", args=[cid]))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("login"), r["Location"])
        self.assertTrue(Conversa.objects.filter(id=cid).exists())


# ---------------------------------------------------------------- 👍 👎

class AvaliacaoTests(BrianTestBase):
    def setUp(self):
        super().setUp()
        with claude_responde("Resposta."):
            self.msg_id = self.mandar("oi").json()["mensagem_id"]
        self.url = reverse("avaliar_mensagem", args=[self.msg_id])

    def test_gostei_nao_gostei_e_tirar(self):
        for valor, esperado in [("1", 1), ("-1", -1), ("0", None)]:
            with self.subTest(valor=valor):
                self.assertEqual(self.client.post(self.url, {"valor": valor}).status_code, 200)
                self.assertEqual(Mensagem.objects.get(id=self.msg_id).avaliacao, esperado)

    def test_valor_invalido(self):
        self.assertEqual(self.client.post(self.url, {"valor": "5"}).status_code, 400)

    def test_nao_avalia_mensagem_do_usuario(self):
        msg_usuario = Mensagem.objects.get(papel="user")
        r = self.client.post(reverse("avaliar_mensagem", args=[msg_usuario.id]), {"valor": "1"})
        self.assertEqual(r.status_code, 404)

    def test_outra_pessoa_nao_avalia(self):
        r = Client().post(self.url, {"valor": "1"})
        self.assertEqual(r.status_code, 404)
        self.assertIsNone(Mensagem.objects.get(id=self.msg_id).avaliacao)

    def test_avaliacao_aparece_ao_recarregar(self):
        self.client.post(self.url, {"valor": "-1"})
        self.assertContains(self.client.get(self.url_chat), 'data-avaliacao="-1"')


# ---------------------------------------------------------------- botões de contato

class ContatoTests(BrianTestBase):
    def setUp(self):
        super().setUp()
        self.fazer_quiz("Alimentos e cadeia fria")
        with claude_responde("A equipe detalha.\n[OFERECER_CONTATO]"):
            self.mandar("Tenho uma padaria, quanto custa?")
        self.url = reverse("contato_clique")

    def test_sim_gera_whatsapp_com_resumo(self):
        resumo = "Olá! Vim pelo BrIAn, o assistente do site. Tenho uma padaria."
        with claude_responde(resumo) as api:
            r = self.client.post(self.url, {"acao": "sim"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("Tenho uma padaria", unquote(r.json()["whatsapp"]))
        # O resumo recebe a conversa (sem códigos) e a área do quiz
        enviado = api.call_args.kwargs["messages"][0]["content"]
        self.assertIn("padaria", enviado)
        self.assertIn("Alimentos e cadeia fria", enviado)
        self.assertNotIn("OFERECER_", enviado)
        clique = CliqueContato.objects.get()
        self.assertEqual(clique.acao, "sim")
        self.assertEqual(clique.resumo, resumo)

    def test_se_o_resumo_falhar_vai_pelo_menos_a_area(self):
        with mock.patch.object(services.client.messages, "create", side_effect=Exception("fora do ar")):
            r = self.client.post(self.url, {"acao": "sim"})
        self.assertIn("Alimentos e cadeia fria", unquote(r.json()["whatsapp"]))

    def test_cliques_nos_canais_sao_salvos(self):
        for acao in ["nao", "whatsapp", "ligar", "site"]:
            with self.subTest(acao=acao):
                self.assertEqual(self.client.post(self.url, {"acao": acao}).status_code, 200)
        self.assertEqual(CliqueContato.objects.count(), 4)
        self.assertTrue(all(c.conversa_id for c in CliqueContato.objects.all()))

    def test_acao_invalida(self):
        self.assertEqual(self.client.post(self.url, {"acao": "hackear"}).status_code, 400)
        self.assertEqual(CliqueContato.objects.count(), 0)


# ---------------------------------------------------------------- segurança e banco

class SegurancaEBancoTests(BrianTestBase):
    def test_pedidos_sem_token_csrf_sao_bloqueados(self):
        sem_token = Client(enforce_csrf_checks=True)
        for nome, args in [("ia_chat", []), ("contato_clique", []),
                           ("avaliar_mensagem", [1]), ("quiz_enviar", [])]:
            with self.subTest(rota=nome):
                r = sem_token.post(reverse(nome, args=args), {"message": "oi", "acao": "sim", "valor": "1"})
                self.assertEqual(r.status_code, 403)

    def test_migracoes_estao_em_dia(self):
        # Falha se alguém mudar o models.py e esquecer de rodar makemigrations
        try:
            call_command("makemigrations", "forum", "--check", "--dry-run", stdout=StringIO())
        except SystemExit:
            self.fail("Faltou rodar 'python manage.py makemigrations forum' e subir o arquivo novo.")

    def test_paginas_do_admin_abrem(self):
        admin = User.objects.create_superuser("admin", "a@a.com", "x")
        self.client.force_login(admin)
        with claude_responde("Resposta."):
            self.mandar("oi")
        self.client.post(reverse("contato_clique"), {"acao": "nao"})
        try:
            urls = [
                reverse("admin:forum_conversa_changelist"),
                reverse("admin:forum_mensagem_changelist"),
                reverse("admin:forum_mensagem_changelist") + "?avaliacao__exact=-1",
                reverse("admin:forum_cliquecontato_changelist"),
                reverse("admin:forum_quizresultado_changelist"),
                reverse("admin:forum_conversa_change", args=[Conversa.objects.get().id]),
            ]
        except NoReverseMatch:
            self.skipTest("O admin do Django não está no urls.py do projeto.")
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)