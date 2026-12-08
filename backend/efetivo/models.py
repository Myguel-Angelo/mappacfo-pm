"""Controle do efetivo: quem está fora da unidade, por quê e até quando.

Todo cadete conta como presente. Cada controle é uma conferência completa (a lista de todos
os ausentes naquele momento), e a situação vigente sai do último controle aplicado. Nada é
guardado no cadete: ver efetivo/services.py.
"""

import uuid
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone
from simple_history.models import HistoricalRecords

# Uma prévia de importação da escala vale tanto quanto a de cadetes.
VALIDADE_PREVIA = timedelta(minutes=30)


class MotivoAusencia(models.Model):
    """Hospitalar, Doença, Atestado médico... O administrador cadastra outros."""

    nome = models.CharField(max_length=60, unique=True)
    ativo = models.BooleanField(default=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ["nome"]
        verbose_name = "motivo de ausência"
        verbose_name_plural = "motivos de ausência"

    def __str__(self):
        return self.nome


# Escala de serviço


class Turno(models.TextChoices):
    VINTE_QUATRO = "24h", "24H"
    PRIMEIRO_QTU = "1qtu", "1º QTU"
    SEGUNDO_QTU = "2qtu", "2º QTU"
    SOBREAVISO = "sobreaviso", "Sobreaviso"
    OUTRO = "outro", "Outro"


class ImportacaoEscala(models.Model):
    """Prévia da importação do PDF semanal da escala. Nada vai para a Escala até a
    confirmação."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    criada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="importacoes_escala"
    )
    criada_em = models.DateTimeField(auto_now_add=True)
    # Cada correção na prévia renova a validade: corrigir a semana pode levar mais de 30 min.
    atualizada_em = models.DateTimeField(auto_now=True)
    nome_arquivo = models.CharField(max_length=255)
    data_inicio = models.DateField()
    data_fim = models.DateField()
    linhas = models.JSONField(default=list)
    confirmada_em = models.DateTimeField(null=True, blank=True)
    resumo = models.JSONField(null=True, blank=True)

    class Meta:
        ordering = ["-criada_em"]
        verbose_name = "importação de escala"
        verbose_name_plural = "importações de escala"
        constraints = [
            models.CheckConstraint(
                condition=Q(data_fim__gte=F("data_inicio")), name="importacao_escala_periodo"
            ),
        ]

    def __str__(self):
        return f"{self.nome_arquivo} ({self.data_inicio:%d/%m} a {self.data_fim:%d/%m/%Y})"

    @property
    def expira_em(self):
        return (self.atualizada_em or self.criada_em) + VALIDADE_PREVIA

    @property
    def expirada(self):
        return timezone.now() >= self.expira_em


class Escala(models.Model):
    """Um cadete de serviço num dia. O dia é o do serviço (de uma passagem à seguinte),
    não o do calendário."""

    data = models.DateField()
    cadete = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="escalas"
    )
    funcao = models.CharField("função", max_length=60)
    turno = models.CharField(max_length=10, choices=Turno, default=Turno.VINTE_QUATRO)
    # Vazia quando lançada à mão no painel.
    importacao = models.ForeignKey(
        ImportacaoEscala,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="escalas",
    )
    history = HistoricalRecords()

    class Meta:
        ordering = ["data", "funcao"]
        verbose_name = "escala"
        verbose_name_plural = "escalas"
        constraints = [
            models.UniqueConstraint(fields=["data", "cadete"], name="escala_cadete_uma_vez_no_dia"),
            models.CheckConstraint(condition=Q(turno__in=Turno.values), name="escala_turno_valido"),
        ]

    def __str__(self):
        return f"{self.data:%d/%m/%Y} — {self.funcao} — {self.cadete}"


# Controles


class TipoControle(models.TextChoices):
    DIRETO = "direto", "Direto"
    INDIRETO = "indireto", "Indireto"


class StatusControle(models.TextChoices):
    APLICADO = "aplicado", "Aplicado"
    PENDENTE = "pendente", "Pendente"
    REJEITADO = "rejeitado", "Rejeitado"
    SUPERADO = "superado", "Superado"


class ControleEfetivo(models.Model):
    """Uma conferência completa do efetivo: a lista de todos os ausentes naquele momento.

    Direto vale na hora. Indireto fica pendente até o administrador ou um escalado do dia
    confirmar.
    """

    Tipo = TipoControle
    Status = StatusControle

    feito_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="controles_feitos"
    )
    feito_em = models.DateTimeField(auto_now_add=True)
    # Dia de serviço em que foi feito: quem estava escalado nele pode confirmar o indireto.
    dia_servico = models.DateField()
    tipo = models.CharField(max_length=10, choices=Tipo)
    status = models.CharField(max_length=10, choices=Status)
    decidido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="controles_decididos",
    )
    decidido_em = models.DateTimeField(null=True, blank=True)
    motivo_rejeicao = models.TextField(blank=True)
    # Quando passou a valer. A situação vigente é a do último aplicado por esta data.
    aplicado_em = models.DateTimeField(null=True, blank=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ["-feito_em"]
        verbose_name = "controle do efetivo"
        verbose_name_plural = "controles do efetivo"
        permissions = [
            ("controlar_efetivo", "Pode fazer o controle do efetivo"),
            ("gerenciar_efetivo", "Pode gerenciar motivos, escala, TVs e confirmar controles"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(tipo__in=TipoControle.values), name="controle_tipo"),
            models.CheckConstraint(
                condition=Q(status__in=StatusControle.values), name="controle_status"
            ),
            # Ninguém confirma nem rejeita o próprio indireto.
            models.CheckConstraint(
                condition=Q(decidido_por__isnull=True) | ~Q(decidido_por=F("feito_por")),
                name="controle_decidido_por_outro",
            ),
            # Aplicado <=> tem a hora em que passou a valer.
            models.CheckConstraint(
                condition=Q(status="aplicado", aplicado_em__isnull=False)
                | (~Q(status="aplicado") & Q(aplicado_em__isnull=True)),
                name="controle_aplicado_em",
            ),
            # Direto nasce aplicado, sem decisão de ninguém.
            models.CheckConstraint(
                condition=~Q(tipo="direto") | Q(status="aplicado", decidido_por__isnull=True),
                name="controle_direto_aplicado",
            ),
            # Rejeitado tem motivo.
            models.CheckConstraint(
                condition=~Q(status="rejeitado") | ~Q(motivo_rejeicao=""),
                name="controle_rejeicao_com_motivo",
            ),
        ]
        indexes = [models.Index(fields=["status", "aplicado_em"])]

    def __str__(self):
        return f"Controle {self.get_tipo_display().lower()} #{self.pk} ({self.status})"


class Ausencia(models.Model):
    controle = models.ForeignKey(
        ControleEfetivo, on_delete=models.PROTECT, related_name="ausencias"
    )
    cadete = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="ausencias"
    )
    motivo = models.ForeignKey(MotivoAusencia, on_delete=models.PROTECT, related_name="ausencias")
    local = models.CharField(max_length=120)
    # Vazio: vale até alguém tirar o cadete da lista (internação sem previsão, por exemplo).
    retorno = models.DateField(null=True, blank=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ["cadete__turma__nome", "cadete__numerica"]
        verbose_name = "ausência"
        verbose_name_plural = "ausências"
        constraints = [
            models.UniqueConstraint(
                fields=["controle", "cadete"], name="ausencia_cadete_uma_vez_no_controle"
            ),
            models.CheckConstraint(condition=~Q(local=""), name="ausencia_local_preenchido"),
        ]

    def __str__(self):
        return f"{self.cadete} — {self.motivo}"


# TV


class PainelTV(models.Model):
    """Uma TV que mostra o efetivo sem login. Só o hash da chave fica guardado."""

    nome = models.CharField(max_length=80)
    chave_hash = models.CharField(max_length=64, unique=True, editable=False)
    ativo = models.BooleanField(default=True)
    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="paineis_tv"
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    ultimo_acesso = models.DateTimeField(null=True, blank=True)
    history = HistoricalRecords(excluded_fields=["ultimo_acesso", "chave_hash"])

    class Meta:
        ordering = ["-ativo", "nome"]
        verbose_name = "painel de TV"
        verbose_name_plural = "painéis de TV"

    def __str__(self):
        return self.nome
