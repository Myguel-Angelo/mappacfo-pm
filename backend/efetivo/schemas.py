from datetime import date, datetime
from typing import Literal
from uuid import UUID

from ninja import Field, Schema

from efetivo.models import ControleEfetivo, Turno


class TurmaCurtaOut(Schema):
    id: int
    nome: str


class CadeteEfetivoOut(Schema):
    id: int
    numerica: str
    nome: str
    nome_guerra: str
    turma: TurmaCurtaOut


class PessoaCurtaOut(Schema):
    id: int
    numerica: str
    nome_guerra: str


class MotivoOut(Schema):
    id: int
    nome: str


class AusenciaOut(Schema):
    cadete: CadeteEfetivoOut
    motivo: MotivoOut
    local: str
    retorno: date | None


class TurmaEfetivoOut(Schema):
    id: int
    nome: str
    efetivo: int
    presentes: int
    ausentes: list[AusenciaOut]


class TotalOut(Schema):
    efetivo: int
    presentes: int
    ausentes: int


class EscaladoOut(Schema):
    cadete: PessoaCurtaOut
    funcao: str
    turno: Turno


class SituacaoOut(Schema):
    atualizado_em: datetime | None
    turmas: list[TurmaEfetivoOut]
    total: TotalOut
    dia_servico: date
    pode_direto: bool  # escalado agora numa função que faz o controle direto
    pode_decidir: bool  # confirma ou rejeita indiretos
    pendentes: int  # indiretos esperando decisão (só para quem pode decidir; senão 0)
    escalados: list[EscaladoOut]


class AusenciaIn(Schema):
    cadete_id: int
    motivo_id: int
    local: str = Field(max_length=120)
    retorno: date | None = None


class ControleIn(Schema):
    tipo: ControleEfetivo.Tipo
    ausencias: list[AusenciaIn] = Field(max_length=500)


class ControleOut(Schema):
    id: int
    tipo: ControleEfetivo.Tipo
    status: ControleEfetivo.Status
    feito_por: PessoaCurtaOut
    feito_em: datetime
    dia_servico: date
    decidido_por: PessoaCurtaOut | None
    decidido_em: datetime | None
    motivo_rejeicao: str
    aplicado_em: datetime | None
    ausencias: list[AusenciaOut]


class ControleFiltros(Schema):
    status: ControleEfetivo.Status | None = None


class RejeitarIn(Schema):
    motivo: str = Field(min_length=3, max_length=500)


# Gestão (painel)


class MotivoGestaoOut(Schema):
    id: int
    nome: str
    ativo: bool
    total_ausencias: int


class MotivoIn(Schema):
    nome: str = Field(min_length=1, max_length=60)


class MotivoEditarIn(Schema):
    nome: str | None = Field(default=None, min_length=1, max_length=60)
    ativo: bool | None = None


class EscalaOut(Schema):
    id: int
    data: date
    funcao: str
    turno: Turno
    cadete: CadeteEfetivoOut
    importada: bool  # veio do PDF (False = lançada à mão)

    @staticmethod
    def resolve_importada(obj):
        return obj.importacao_id is not None


class EscalaFiltros(Schema):
    inicio: date | None = None  # padrão: o dia de serviço atual
    dias: int = Field(default=7, ge=1, le=31)


class EscalaIn(Schema):
    data: date
    cadete_id: int
    funcao: str = Field(min_length=1, max_length=60)
    turno: Turno = Turno.VINTE_QUATRO


class EscalaEditarIn(Schema):
    cadete_id: int | None = None
    funcao: str | None = Field(default=None, min_length=1, max_length=60)
    turno: Turno | None = None


class PainelTvOut(Schema):
    id: int
    nome: str
    ativo: bool
    criado_por: PessoaCurtaOut
    criado_em: datetime
    ultimo_acesso: datetime | None


class PainelTvIn(Schema):
    nome: str = Field(min_length=1, max_length=80)


class PainelTvCriadoOut(Schema):
    painel: PainelTvOut
    chave: str  # só nesta resposta; o link da TV é /tv/<chave>


class LinhaCadeteOut(Schema):
    id: int
    numerica: str
    nome_guerra: str
    turma: str


class LinhaEscalaOut(Schema):
    linha: int
    data: date | None
    funcao: str | None = None
    numerica: str | None = None
    nome: str | None = None  # como está na escala
    turno: Turno | None = None
    texto: str
    origem: Literal["pdf", "manual"] = "pdf"
    editada: bool = False
    cadete: LinhaCadeteOut | None  # com quem casou no cadastro
    acao: Literal["ok", "aviso", "erro", "removida"]
    erros: list[str]
    avisos: list[str]


class TotaisEscalaOut(Schema):
    ok: int
    aviso: int
    erro: int
    removida: int


class DiaEscalaOut(TotaisEscalaOut):
    data: date
    avisos: list[str]  # o que falta no dia inteiro (ninguém para o controle direto, etc.)


class ImportacaoEscalaOut(Schema):
    id: UUID
    nome_arquivo: str
    data_inicio: date
    data_fim: date
    expira_em: datetime
    linhas: list[LinhaEscalaOut]
    totais: TotaisEscalaOut
    dias: list[DiaEscalaOut]
    existentes: int  # linhas de escala já gravadas no período (serão substituídas)


class ResultadoImportacaoEscalaOut(Schema):
    gravadas: int
    ignoradas: int
    substituidas: int


class LinhaEditarIn(Schema):
    """Correção de uma linha da prévia. Só os campos enviados mudam."""

    cadete_id: int | None = None
    funcao: str | None = Field(default=None, max_length=60)
    turno: Turno | None = None
    data: date | None = None
    removida: bool | None = None


class LinhaIncluirIn(Schema):
    data: date
    cadete_id: int
    funcao: str = Field(min_length=1, max_length=60)
    turno: Turno = Turno.VINTE_QUATRO
