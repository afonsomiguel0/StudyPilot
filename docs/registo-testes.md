# Plano e registo de testes funcionais — Sprint 2

Gerado por `python scripts/test_report.py` em **03-12-2026 17:38** (resultados reais desta execução).
Testes automáticos: **116 de 116 passaram**. Relatório JUnit: `reports/junit.xml`.

| ID | US | Tipo | Descrição | Passos | Resultado esperado | Resultado obtido | N.º testes |
|---|---|---|---|---|---|---|---|
| T01 | US01 | Unitário | Extrair o texto de um PDF válido com acentos | Gerar PDF de 2 páginas com o enunciado de BD; chamar `extract_text` | 2 páginas; texto contém «Implementação em SQL» e «18/12/2026» | Passou | 1 |
| T02 | US01 | Unitário | Validar o ficheiro antes de o guardar | Enviar .docx; ficheiro vazio; ZIP com extensão .pdf; ficheiro acima do limite | Erro com mensagem específica em cada caso (extensão, vazio, assinatura %PDF, tamanho máximo) | Passou | 4 |
| T03 | US01 | Unitário | Rejeitar PDF ilegíveis com mensagem compreensível (NF01) | PDF sem texto; PDF corrompido; PDF com palavra-passe | Mensagens «não tem texto extraível», «corrompido», «protegido por palavra-passe» | Passou | 3 |
| T04 | US01 | Integração | Carregar o enunciado pela API | POST /api/projects/{id}/documents com .txt, PDF digitalizado, projeto 999 e PDF válido | 422 «O ficheiro tem de ter a extensão .pdf.»; 422; 404 «Projeto 999 não existe.»; 201 e ficheiro guardado | Passou | 4 |
| T05 | US02 | Unitário | Validar a resposta do LLM contra o esquema JSON (NF03) | Validar 1 resposta correta e 6 variantes inválidas | Aceita a correta; rejeita minutos <15 e >1200, peso >100, data não ISO, campo extra e título em falta | Passou | 7 |
| T06 | US02 | Unitário | Reconhecer datas e pesos escritos em português | 04-12-2026, 20/11/2026, 2027-01-10, «8 de janeiro de 2027», «4 dez. 2026», «1 de Março de 2027»; 31-02-2026 | Datas corretas; data impossível ignorada; percentagens [15; 12,5; 30] | Passou | 8 |
| T07 | US02 | Unitário | Não inventar prazos nem pesos (NF02) | Extração com prazo 2027-01-15 e peso 20% que não constam do enunciado | Prazo e peso passam a null com 2 avisos; valores presentes no texto mantêm-se sem avisos | Passou | 3 |
| T08 | US02 | Unitário | Cliente LLM (sem rede, com MockTransport) | Simular respostas 200, 401, 429, 500, tempo esgotado e corpo inesperado | Pedido com json_schema e temperatura 0, chave só no cabeçalho (NF06); erro claro em cada falha | Passou | 6 |
| T09 | US02 | Integração | Rejeitar resposta inválida do LLM pela API | LLM falso devolve JSON fora do esquema e texto livre | 502 «não respeita o esquema»; documento em erro_extracao; extração guardada como inválida | Passou | 2 |
| T10 | US02 | Integração | Fundamentação e reextração pela API | LLM inventa o prazo 2026-11-27; reextrair com resposta diferente | Prazo null com aviso; a nova extração substitui a anterior | Passou | 3 |
| T11 | US02 | Unitário | Extrator offline e exatidão face à anotação manual | Correr o extrator por regras nos 3 enunciados anotados (tests/fixtures/enunciados/gold.json) | Precisão 100%, cobertura ≥ 80%, prazo correto 100% | Passou | 3 |
| T12 | US03 | Unitário | Rever, corrigir e confirmar a extração | Editar título/prazo/peso; confirmar sem prazo; sem tarefas; peso 150; duração 10 min; remover última tarefa; editor de tarefas com linha sem minutos | Alterações guardadas; confirmações inválidas recusadas com mensagem; valores fora do intervalo recusados | Passou | 13 |
| T13 | US03 | Integração | Revisão pela API e plano desatualizado | POST/PATCH/DELETE de tarefas e entregáveis; PATCH com campo desconhecido; alterar uma tarefa depois de gerar o plano | 201/200/204; confirmar sem prazo → 422 «Indique o prazo»; campo desconhecido → 422; plano passa a «desatualizado» e volta a «ativo» ao gerar de novo | Passou | 3 |
| T14 | US04 | Unitário | Validar períodos de disponibilidade | Fim antes do início; duração zero; tipo desconhecido; sem dia; dia e data; dia 7 | Erro com mensagem específica em cada caso | Passou | 7 |
| T15 | US04 | Unitário | Sobreposições e janelas livres (NF05) | Aula seg 9–11 + livre seg 10:30–12; períodos encostados; exceção pontual; livre 9–20 − aula 11–13 − indisp. 15–16 | Sobreposição recusada; encostados e exceção aceites; janelas 9–11, 13–15, 16–20 | Passou | 4 |
| T16 | US04 | Integração | Horário e limite diário pela API | Criar, listar e apagar; criar sobreposto; hora de fim antes do início; mudar o horário depois do plano; guardar limite diário | 201/204; 409 «sobrepõe-se»; 422; plano «desatualizado»; limite guardado (422 se < 30) | Passou | 5 |
| T17 | US05 | Unitário | Sessões só em tempo livre e sem sobreposição, também entre projetos (NF05) | 5 entregáveis × 200 min com o horário do wireframe 4; sessão de outro projeto marcada das 14 às 16 | Todas as sessões dentro de janelas livres e sem sobreposições; nada entre as 14 e as 16 e limite diário partilhado | Passou | 3 |
| T18 | US05 | Unitário | Regras do planeador: margem, limite diário, sessões e prazo | Limite 120 min/dia; tarefa de 600 min; tarefa de 120 min; 240 min a 10 dias; prazo a 4 dias; sem prazo | ≤120 min/dia; sessões ≤90 min; 150 min (=120×1,25); 4 sessões em 4 dias; nada no dia do prazo; horizonte 28 dias | Passou | 8 |
| T19 | US05 | Unitário | Ordem do plano: prioridade e ordem das tarefas | Entregável urgente (20%, 3 dias) vs. pesado e tardio (50%, 20 dias); Analisar → Desenvolver → Rever | O urgente é agendado primeiro; tarefas do mesmo entregável pela ordem do enunciado | Passou | 2 |
| T20 | US05 | Unitário | Determinismo do plano (NF04) | Gerar duas vezes com os mesmos dados; gerar com os dados baralhados | Planos idênticos | Passou | 2 |
| T21 | US05 | Unitário | Capacidade insuficiente, prazo passado e horas já passadas | Tarefa de 900 min com 2 dias até ao prazo; prazo ontem; plano gerado hoje às 16:50 | Minutos em falta reportados com aviso; tarefa com prazo passado não agendada; nenhuma sessão antes das 17:00 do próprio dia | Passou | 4 |
| T22 | US05 | Integração | Gerar o plano pela API | Gerar sem confirmações; sem período livre; limite 5 min; gerar 2 vezes; limite 60 min | 409; 409; 422; versões 1 e 2 (v1 substituída, sessões iguais); ≤60 min por dia | Passou | 6 |
| T23 | US06 | Unitário | Justificação das prioridades | Tarefa com peso 30% e prazo a 7 dias; 3 entregáveis; peso em falta; empate | Urgência 0,125 e pontuação 0,0375 no texto; rótulos Alta/Média/Baixa; peso neutro 50% assinalado | Passou | 4 |
| T24 | US06 | Integração | Prioridade visível no plano e nas tarefas | Gerar o plano do enunciado de BD | 1.º lugar = entregável com prazo mais próximo, rótulo Alta; todas as tarefas com prioridade | Passou | 1 |
| T25 | US01–US06 | Integração | Percurso principal de ponta a ponta | PDF → extração (LLM falso e extrator por regras) → revisão → horário → plano → justificação | 3 entregáveis; plano v1 só em janelas livres; 5 justificações; projeto «planeado» | Passou | 2 |
| T26 | Modelo de dados | Integração | Cardinalidades, cascata e versões | Apagar um projeto com documento, extração, entregável e tarefa; criar planos em 2 projetos | Tudo apagado em cascata; versões numeradas por projeto | Passou | 3 |
| T27 | Qualidade | Estático | Ruff (lint + formatação) | `ruff check .` e `ruff format --check .` | 0 erros | Passou | — |
| T28 | US01–US06 | Manual (UI) | Percurso completo na interface Streamlit (Chrome) | Início → Novo projeto (upload) → Revisão (confirmar) → Horário → Plano → «Porquê esta ordem?» | Fluxo completo sem erros; plano coerente | Falhou na 1.ª execução (03-12): «Rever e submeter» ficou antes de «Desenvolver». Corrigido; passou na 2.ª execução (ver T19) | — |
| T29 | US02 | Manual | Extração com LLM real e medição da exatidão | `LLM_PROVIDER=openai python scripts/evaluate_extraction.py` com a chave do fornecedor | Precisão e cobertura ≥ linha de base do extrator por regras | Não executado: fornecedor e chave por confirmar. Reprogramado para o início do Sprint 3 | — |
| T30 | NF06 | Unitário | Sem chaves de API nem segredos no repositório | Verificar o .gitignore e o .env.example; procurar padrões de chaves (sk-…, ghp_…, api_key=…) em todos os ficheiros de texto do repositório | .env ignorado; .env.example só com replace_me; nenhum segredo encontrado | Passou | 3 |
| T31 | US05 · O meu dia | Integração | Vista «O meu dia»: aulas e sessões de todos os projetos | Aula seg 9–13, livre 14–18, dois projetos planeados; pedir GET /api/agenda para segunda e para um dia sem sessões | Aula primeiro, sessões dos dois projetos por ordem de hora, estudo ≤ limite; num dia sem sessões indica a próxima | Passou | 2 |

## Rastreabilidade dos requisitos não funcionais

| Requisito | Descrição (Sprint 1) | Testes do plano | Testes automáticos | Resultado |
|---|---|---|---|---|
| NF01 | Indicar progresso e concluir com resultado ou erro compreensível | T02–T04, T08, T09, T16, T22 (mensagens) + T28 (indicador de progresso na UI) | 21 | Passou (21/21) |
| NF02 | Não inventar datas, pesos ou entregáveis ausentes | T07, T10, T12 | 5 | Passou (5/5) |
| NF03 | Validar a resposta do LLM contra um esquema JSON | T05, T09 | 9 | Passou (9/9) |
| NF04 | Produzir o mesmo plano com os mesmos dados e regras | T20, T22 | 3 | Passou (3/3) |
| NF05 | Impedir sobreposições com aulas e indisponibilidades | T15, T17, T22, T25 | 7 | Passou (7/7) |
| NF06 | Não guardar chaves de API ou segredos no repositório | T30, T08 | 4 | Passou (4/4) |
| NF07 | Permitir eliminar os dados associados ao projeto | T26 (cascata pronta); funcionalidade US10 no Sprint 3 | 1 | Passou (1/1) |
| NF08 | Funcionar num navegador atual em computador | T28 (manual, Chrome) | 0 | Verificação manual |

## Lista completa dos testes automáticos

| Teste | Resultado |
|---|---|
| `test_INT_US01_guarda_o_ficheiro_em_disco` | Passou |
| `test_INT_US01_rejeita_pdf_digitalizado` | Passou |
| `test_INT_US01_rejeita_upload_para_projeto_inexistente` | Passou |
| `test_INT_US01_rejeita_upload_que_nao_e_pdf` | Passou |
| `test_INT_US02_prazo_inventado_e_removido_e_assinalado` | Passou |
| `test_INT_US02_reextrair_marca_o_plano_como_desatualizado` | Passou |
| `test_INT_US02_reextrair_substitui_a_extracao_anterior` | Passou |
| `test_INT_US02_resposta_fora_do_esquema_e_rejeitada_e_guardada_como_invalida` | Passou |
| `test_INT_US02_resposta_que_nao_e_json_e_rejeitada` | Passou |
| `test_INT_US03_alterar_a_revisao_marca_o_plano_como_desatualizado` | Passou |
| `test_INT_US03_rejeita_campos_desconhecidos_no_pedido` | Passou |
| `test_INT_US03_revisao_completa_por_api` | Passou |
| `test_INT_US04_limite_diario_fica_guardado_no_perfil` | Passou |
| `test_INT_US04_mudar_o_horario_marca_o_plano_como_desatualizado` | Passou |
| `test_INT_US04_periodo_invalido_devolve_422` | Passou |
| `test_INT_US04_regista_lista_e_remove_periodos` | Passou |
| `test_INT_US04_sobreposicao_devolve_409` | Passou |
| `test_INT_US05_dois_projetos_nunca_ficam_a_mesma_hora_nem_passam_o_limite` | Passou |
| `test_INT_US05_limite_diario_fora_do_intervalo_devolve_422` | Passou |
| `test_INT_US05_novo_plano_cria_versao_e_substitui_a_anterior` | Passou |
| `test_INT_US05_plano_respeita_limite_diario_pedido` | Passou |
| `test_INT_US05_sem_entregaveis_confirmados_devolve_409` | Passou |
| `test_INT_US05_sem_periodos_livres_devolve_409` | Passou |
| `test_INT_US06_prioridade_fica_registada_em_cada_tarefa` | Passou |
| `test_INT_meu_dia_junta_aulas_e_sessoes_de_todos_os_projetos` | Passou |
| `test_INT_meu_dia_sem_sessoes_indica_a_proxima` | Passou |
| `test_INT_percurso_completo_com_extrator_por_regras_sem_chave_de_api` | Passou |
| `test_INT_percurso_completo_pdf_extracao_revisao_horario_plano` | Passou |
| `test_INT_repositorio_cria_utilizador_por_omissao_uma_unica_vez` | Passou |
| `test_INT_repositorio_elimina_em_cascata_do_projeto_ate_as_tarefas` | Passou |
| `test_INT_repositorio_numera_versoes_do_plano_por_projeto` | Passou |
| `test_NF06_env_example_nao_tem_chave_real` | Passou |
| `test_NF06_ficheiro_env_esta_no_gitignore` | Passou |
| `test_NF06_nenhum_ficheiro_do_repositorio_contem_segredos` | Passou |
| `test_US01_extrai_texto_de_pdf_valido_com_acentos` | Passou |
| `test_US01_rejeita_ficheiro_acima_do_limite_de_tamanho` | Passou |
| `test_US01_rejeita_ficheiro_que_nao_e_pdf_apesar_da_extensao` | Passou |
| `test_US01_rejeita_ficheiro_sem_extensao_pdf` | Passou |
| `test_US01_rejeita_ficheiro_vazio` | Passou |
| `test_US01_rejeita_pdf_corrompido_com_mensagem_compreensivel` | Passou |
| `test_US01_rejeita_pdf_digitalizado_sem_texto` | Passou |
| `test_US01_rejeita_pdf_protegido_por_palavra_passe` | Passou |
| `test_US02_anula_prazo_e_peso_inventados_pelo_llm` | Passou |
| `test_US02_avisa_quando_nao_ha_entregaveis` | Passou |
| `test_US02_cliente_llm_converte_erros_http_em_mensagens_claras[401-chave do servi\xe7o de IA \xe9 inv\xe1lida]` | Passou |
| `test_US02_cliente_llm_converte_erros_http_em_mensagens_claras[429-excesso de utiliza\xe7\xe3o]` | Passou |
| `test_US02_cliente_llm_converte_erros_http_em_mensagens_claras[500-HTTP 500]` | Passou |
| `test_US02_cliente_llm_envia_esquema_json_e_temperatura_zero` | Passou |
| `test_US02_cliente_llm_trata_resposta_com_formato_inesperado` | Passou |
| `test_US02_cliente_llm_trata_tempo_esgotado` | Passou |
| `test_US02_esquema_aceita_extracao_valida` | Passou |
| `test_US02_esquema_rejeita_resposta_invalida[campo_extra]` | Passou |
| `test_US02_esquema_rejeita_resposta_invalida[data_nao_iso]` | Passou |
| `test_US02_esquema_rejeita_resposta_invalida[minutos_abaixo_de_15]` | Passou |
| `test_US02_esquema_rejeita_resposta_invalida[minutos_acima_de_1200]` | Passou |
| `test_US02_esquema_rejeita_resposta_invalida[peso_acima_de_100]` | Passou |
| `test_US02_esquema_rejeita_resposta_invalida[titulo_em_falta]` | Passou |
| `test_US02_extrator_por_regras_atinge_linha_de_base_nas_anotacoes_manuais` | Passou |
| `test_US02_extrator_por_regras_encontra_os_tres_entregaveis_de_bd` | Passou |
| `test_US02_extrator_por_regras_usa_linha_anterior_quando_linha_so_tem_a_data` | Passou |
| `test_US02_ignora_datas_impossiveis` | Passou |
| `test_US02_mantem_prazos_e_pesos_presentes_no_enunciado` | Passou |
| `test_US02_reconhece_formatos_de_data_portugueses[Sexta, 4 dez. 2026-expected4]` | Passou |
| `test_US02_reconhece_formatos_de_data_portugueses[at\xe9 1 de Mar\xe7o de 2027-expected5]` | Passou |
| `test_US02_reconhece_formatos_de_data_portugueses[at\xe9 20/11/2026-expected1]` | Passou |
| `test_US02_reconhece_formatos_de_data_portugueses[at\xe9 2027-01-10-expected2]` | Passou |
| `test_US02_reconhece_formatos_de_data_portugueses[em 8 de janeiro de 2027-expected3]` | Passou |
| `test_US02_reconhece_formatos_de_data_portugueses[entrega a 04-12-2026-expected0]` | Passou |
| `test_US02_reconhece_percentagens` | Passou |
| `test_US03_adiciona_entregavel_esquecido_e_remove_falso_positivo` | Passou |
| `test_US03_confirma_entregavel_completo` | Passou |
| `test_US03_corrige_titulo_prazo_e_peso` | Passou |
| `test_US03_edita_duracao_da_tarefa_dentro_dos_limites` | Passou |
| `test_US03_entregaveis_extraidos_comecam_por_confirmar` | Passou |
| `test_US03_impede_remover_ultima_tarefa_de_entregavel_confirmado` | Passou |
| `test_US03_nao_confirma_entregavel_sem_prazo` | Passou |
| `test_US03_nao_confirma_entregavel_sem_tarefas` | Passou |
| `test_US03_rejeita_peso_fora_do_intervalo` | Passou |
| `test_US03_ui_deteta_edicao_e_remocao` | Passou |
| `test_US03_ui_linha_nova_sem_minutos_usa_60_em_vez_de_rebentar` | Passou |
| `test_US03_ui_linha_nova_vazia_e_ignorada` | Passou |
| `test_US03_ui_tarefa_existente_sem_titulo_nao_e_apagada_por_engano` | Passou |
| `test_US04_aceita_excecao_pontual_sobre_periodo_semanal` | Passou |
| `test_US04_aceita_periodo_valido` | Passou |
| `test_US04_aceita_periodos_encostados_e_noutros_dias` | Passou |
| `test_US04_janelas_livres_descontam_aulas_e_indisponibilidades` | Passou |
| `test_US04_rejeita_periodo_invalido[dia_7]` | Passou |
| `test_US04_rejeita_periodo_invalido[dia_e_data]` | Passou |
| `test_US04_rejeita_periodo_invalido[duracao_zero]` | Passou |
| `test_US04_rejeita_periodo_invalido[fim_antes_do_inicio]` | Passou |
| `test_US04_rejeita_periodo_invalido[sem_dia]` | Passou |
| `test_US04_rejeita_periodo_invalido[tipo_desconhecido]` | Passou |
| `test_US04_rejeita_sobreposicao_no_mesmo_dia_da_semana` | Passou |
| `test_US05_agenda_primeiro_o_entregavel_com_maior_prioridade` | Passou |
| `test_US05_aplica_margem_de_25_por_cento_a_estimativa` | Passou |
| `test_US05_avisa_quando_nao_ha_tempo_suficiente_antes_do_prazo` | Passou |
| `test_US05_entregavel_sem_prazo_usa_horizonte_de_28_dias` | Passou |
| `test_US05_nao_agenda_sessoes_no_passado_no_primeiro_dia` | Passou |
| `test_US05_nao_agenda_tarefas_com_prazo_ja_passado` | Passou |
| `test_US05_plano_e_deterministico_para_os_mesmos_dados` | Passou |
| `test_US05_plano_nao_depende_da_ordem_dos_dados_de_entrada` | Passou |
| `test_US05_rejeita_limite_diario_inferior_a_uma_sessao` | Passou |
| `test_US05_reparte_a_mesma_tarefa_por_dias_diferentes` | Passou |
| `test_US05_respeita_a_ordem_das_tarefas_do_mesmo_entregavel` | Passou |
| `test_US05_respeita_o_limite_diario` | Passou |
| `test_US05_respeita_sessoes_ja_marcadas_noutros_projetos` | Passou |
| `test_US05_round_up_e_divisao_em_sessoes_equilibradas` | Passou |
| `test_US05_sem_not_before_o_primeiro_dia_comeca_no_inicio_da_janela` | Passou |
| `test_US05_sessoes_ficam_sempre_dentro_dos_periodos_livres` | Passou |
| `test_US05_sessoes_nunca_se_sobrepoem_entre_si` | Passou |
| `test_US05_sessoes_tem_no_maximo_90_minutos` | Passou |
| `test_US05_termina_antes_do_dia_do_prazo` | Passou |
| `test_US06_assinala_peso_em_falta_e_usa_valor_neutro` | Passou |
| `test_US06_explicacao_contem_todos_os_fatores_da_prioridade` | Passou |
| `test_US06_ranking_desempata_pelo_prazo_mais_proximo` | Passou |
| `test_US06_rotula_prioridades_alta_media_baixa_por_comparacao` | Passou |
