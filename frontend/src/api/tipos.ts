import type { components } from "@/api/schema";

// Nomes curtos para os schemas gerados da API (src/api/schema.d.ts, `just api-types`).
type S = components["schemas"];

export type Me = S["MeOut"];
export type Turma = S["TurmaOut"];
export type TurmaResumo = S["TurmaResumoOut"];
export type Cadete = S["CadeteOut"];
export type Punicao = S["PunicaoOut"];
export type Anotacao = S["AnotacaoOut"];
export type PaginaAnotacoes = S["PagedAnotacaoOut"];
export type Estatisticas = S["EstatisticasOut"];
export type Mappa = S["MappaOut"];

export type AdminUsuario = S["AdminUsuarioOut"];
export type AdminTurma = S["AdminTurmaOut"];
export type AdminPunicao = S["AdminPunicaoOut"];
export type AdminImportacao = S["AdminImportacaoOut"];
export type AdminLinhaImportacao = S["AdminLinhaImportacaoOut"];
export type AdminResultadoImportacao = S["AdminResultadoImportacaoOut"];
export type AdminAuditoriaItem = S["AdminAuditoriaItemOut"];
export type AdminAuditoriaPagina = S["AdminAuditoriaPaginaOut"];
export type AdminAcesso = S["AdminAcessoOut"];
export type AdminTentativa = S["AdminTentativaOut"];
export type Painel = S["PainelOut"];
export type MeuServico = S["MeuServicoOut"];
export type Escalado = S["EscaladoOut"];
export type TurmaPainel = S["TurmaPainelOut"];
export type CadetePainel = S["CadetePainelOut"];
export type EstadoDia = S["CadetePainelOut"]["historico"][number];
export type Ausente = S["AusenteOut"];
export type CadeteEfetivo = S["CadeteEfetivoOut"];
export type MotivoAusencia = S["MotivoOut"];
export type Controle = S["ControleOut"];
export type StatusControle = S["StatusControle"];
export type Turno = S["Turno"];
export type MotivoGestao = S["MotivoGestaoOut"];
export type EscalaItem = S["EscalaOut"];
export type PainelTv = S["PainelTvOut"];
export type PainelTvCriado = S["PainelTvCriadoOut"];
export type TvEfetivo = S["TvEfetivoOut"];
export type ImportacaoEscala = S["ImportacaoEscalaOut"];
export type LinhaEscala = S["LinhaEscalaOut"];
export type DiaEscala = S["DiaEscalaOut"];
export type ResultadoImportacaoEscala = S["ResultadoImportacaoEscalaOut"];

export type TipoAnotacao = S["TipoAnotacao"];
export type StatusAnotacao = S["StatusAnotacao"];

export type Permissao =
  | "anotacoes.anotar"
  | "anotacoes.ver_anotacoes"
  | "anotacoes.despachar"
  | "anotacoes.exportar"
  | "contas.gerenciar_usuarios"
  | "efetivo.controlar_efetivo"
  | "efetivo.gerenciar_efetivo"
  | "efetivo.acompanhar_efetivo";
