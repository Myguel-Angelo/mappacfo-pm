from datetime import date, datetime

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
