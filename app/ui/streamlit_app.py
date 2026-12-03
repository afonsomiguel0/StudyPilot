"""Interface Streamlit do StudyPilot.

Arranque (com a API já a correr):  streamlit run app/ui/streamlit_app.py

Segue o mapa de navegação do Sprint 1 (secção 4.5):
INÍCIO → PDF → REVISÃO → HORÁRIO → PLANO → (PROGRESSO → EXPORTAR no Sprint 3)
"""

from __future__ import annotations

import sys
from datetime import date, time, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # permite `streamlit run` a partir da raiz

from app.config import get_settings, today
from app.ui.api_client import ApiClient, ApiError

PAGES = ["Início", "Novo projeto", "Revisão", "Horário", "Plano"]
WEEKDAYS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
KIND_LABEL = {"aula": "Aula", "livre": "Livre", "indisponivel": "Indisp."}
PRIORITY_ICON = {"Alta": "🔴 Alta", "Média": "🟠 Média", "Baixa": "🟢 Baixa", None: "—"}
STATUS_LABEL = {
    "novo": "Novo",
    "documento_carregado": "PDF carregado",
    "em_revisao": "Em revisão",
    "planeado": "Planeado",
}

st.set_page_config(page_title="StudyPilot", page_icon="🧭", layout="wide")


@st.cache_resource
def api() -> ApiClient:
    return ApiClient(get_settings().api_base_url)


def go(page: str) -> None:
    """Muda de página no próximo ciclo (o valor do widget de navegação não pode ser
    alterado depois de criado)."""
    st.session_state.nav_target = page
    st.rerun()


def call(fn, *args, success: str | None = None, **kwargs):
    """Executa um pedido à API e mostra erros compreensíveis (NF01)."""
    try:
        result = fn(*args, **kwargs)
    except ApiError as exc:
        st.error(exc.detail)
        return None
    if success:
        st.toast(success, icon="✅")
    return result


def fmt_date(value: str | None) -> str:
    return date.fromisoformat(value).strftime("%d-%m-%Y") if value else "—"


def select_project(label: str = "Projeto") -> dict | None:
    projects = call(api().projects) or []
    if not projects:
        st.info("Ainda não há projetos. Comece por carregar um enunciado em «Novo projeto».")
        if st.button("Novo projeto", type="primary"):
            go("Novo projeto")
        return None
    ids = [p["id"] for p in projects]
    current = st.session_state.get("project_id")
    index = ids.index(current) if current in ids else len(ids) - 1
    chosen = st.selectbox(
        label,
        projects,
        index=index,
        format_func=lambda p: f"{p['title']} · {p['course_name']}",
    )
    st.session_state.project_id = chosen["id"]
    return chosen


# ---------------------------------------------------------------------------
def page_home() -> None:
    st.title("Início")
    st.caption("Visão geral dos projetos e próximos prazos.")
    projects = call(api().projects) or []
    upcoming = sorted((p for p in projects if p["next_deadline"]), key=lambda p: p["next_deadline"])
    planned = sum(1 for p in projects if p["active_plan_id"])
    c1, c2, c3 = st.columns(3)
    c1.metric("Projetos", len(projects))
    c2.metric("Com plano ativo", planned)
    c3.metric("Próximo prazo", fmt_date(upcoming[0]["next_deadline"]) if upcoming else "—")

    if not projects:
        st.info("Carregue o primeiro enunciado para começar.")
    else:
        table = pd.DataFrame(
            [
                {
                    "Projeto": p["title"],
                    "Unidade curricular": p["course_name"],
                    "Estado": STATUS_LABEL.get(p["status"], p["status"]),
                    "Próximo prazo": fmt_date(p["next_deadline"]),
                    "Documentos": len(p["documents"]),
                }
                for p in projects
            ]
        )
        st.dataframe(table, hide_index=True, use_container_width=True)
    if st.button("➕ Novo projeto", type="primary"):
        go("Novo projeto")


# ---------------------------------------------------------------------------
def page_new_project() -> None:
    st.title("Novo projeto")
    st.caption("Seleção da unidade curricular e carregamento do enunciado em PDF (US01, US02).")
    courses = call(api().courses) or []

    with st.expander("Adicionar unidade curricular", expanded=not courses):
        with st.form("new_course", clear_on_submit=True):
            name = st.text_input("Nome da UC", placeholder="Laboratório de Programação")
            year = st.text_input("Ano letivo", value="2026/2027")
            if st.form_submit_button("Adicionar UC") and call(api().create_course, name, year, success="UC adicionada"):
                st.rerun()

    if not courses:
        return
    with st.form("new_project"):
        course = st.selectbox(
            "Unidade curricular", courses, format_func=lambda c: f"{c['name']} ({c['academic_year']})"
        )
        title = st.text_input("Título do projeto", placeholder="Sprint 2 — Codificação e testes")
        pdf = st.file_uploader("Enunciado (PDF, máx. 10 MB)", type=["pdf"])
        submitted = st.form_submit_button("Carregar e analisar", type="primary")

    if submitted:
        if pdf is None:
            st.error("Escolha o ficheiro PDF do enunciado.")
            return
        with st.status("A processar o enunciado…", expanded=True) as status:
            st.write("1/3 · A criar o projeto")
            project = call(api().create_project, course["id"], title)
            if not project:
                status.update(label="Falhou a criação do projeto", state="error")
                return
            st.write("2/3 · A ler o PDF")
            document = call(api().upload, project["id"], pdf.name, pdf.getvalue())
            if not document:
                status.update(label="O PDF foi rejeitado", state="error")
                return
            st.write(f"PDF lido: {document['page_count']} página(s).")
            st.write("3/3 · A extrair entregáveis, prazos e pesos")
            extraction = call(api().extract, document["id"])
            if not extraction:
                status.update(label="A extração falhou — pode tentar de novo na Revisão", state="error")
                st.session_state.project_id = project["id"]
                return
            status.update(
                label=f"Concluído: {len(extraction['deliverables'])} entregável(eis) encontrados", state="complete"
            )
        st.session_state.project_id = project["id"]
        st.session_state.document_id = document["id"]
        go("Revisão")


# ---------------------------------------------------------------------------
def _task_editor(deliverable: dict) -> None:
    original = {t["id"]: t for t in deliverable["tasks"]}
    frame = pd.DataFrame(
        [{"id": t["id"], "Tarefa": t["title"], "Minutos": t["estimated_minutes"]} for t in deliverable["tasks"]],
        columns=["id", "Tarefa", "Minutos"],
    )
    edited = st.data_editor(
        frame,
        key=f"tasks_{deliverable['id']}",
        num_rows="dynamic",
        hide_index=True,
        use_container_width=True,
        column_config={
            "id": None,
            "Tarefa": st.column_config.TextColumn(required=True, width="large"),
            "Minutos": st.column_config.NumberColumn(min_value=15, max_value=1200, step=15, required=True),
        },
    )
    if st.button("Guardar tarefas", key=f"save_tasks_{deliverable['id']}"):
        kept = set()
        ok = True
        for row in edited.to_dict("records"):
            task_id = row.get("id")
            title = str(row.get("Tarefa") or "").strip()
            minutes = int(row.get("Minutos") or 0)
            if pd.notna(task_id) and int(task_id) in original:
                task_id = int(task_id)
                kept.add(task_id)
                old = original[task_id]
                if title != old["title"] or minutes != old["estimated_minutes"]:
                    ok &= call(api().patch_task, task_id, title=title, estimated_minutes=minutes) is not None
            elif title:
                ok &= call(api().add_task, deliverable["id"], title, minutes) is not None
        for task_id in set(original) - kept:
            ok &= call(api().delete_task, task_id) is None and True
        if ok:
            st.toast("Tarefas guardadas", icon="✅")
            st.rerun()


def page_review() -> None:
    st.title("Revisão da extração")
    st.caption(
        "Confirme e corrija os dados extraídos antes de gerar o plano (US03). "
        "Nada entra no plano sem a sua confirmação."
    )
    project = select_project()
    if not project:
        return
    documents = project["documents"]
    if not documents:
        st.warning("Este projeto ainda não tem enunciado carregado.")
        return
    document = documents[-1]
    if not document["has_extraction"]:
        st.warning("O enunciado ainda não foi analisado.")
        if st.button("Extrair agora", type="primary") and call(
            api().extract, document["id"], success="Extração concluída"
        ):
            st.rerun()
        return

    extraction = call(api().extraction, document["id"])
    if not extraction:
        return
    c1, c2, c3 = st.columns([2, 1, 1])
    c1.markdown(f"**Documento:** {document['filename']} · {document['page_count']} pág.")
    c2.markdown(f"**Extrator:** `{extraction['provider']}`")
    c3.markdown(f"**Esquema JSON:** {'✅ válido' if extraction['validation_status'] == 'valida' else '❌ inválido'}")

    if extraction["validation_status"] != "valida":
        st.error("A última resposta do serviço de IA não respeitou o esquema e foi rejeitada.")
        if st.button("Tentar extrair de novo", type="primary") and call(api().extract, document["id"]):
            st.rerun()
        return

    if extraction["warnings"]:
        with st.container(border=True):
            st.markdown("**⚠️ Pontos a verificar**")
            for warning in extraction["warnings"]:
                st.markdown(f"- {warning}")

    deliverables = extraction["deliverables"]
    confirmed = sum(d["confirmed"] for d in deliverables)
    st.progress(
        confirmed / len(deliverables) if deliverables else 0.0, text=f"{confirmed} de {len(deliverables)} confirmados"
    )

    for deliverable in deliverables:
        icon = "✅" if deliverable["confirmed"] else "📝"
        header = f"{icon} {deliverable['title']} · prazo {fmt_date(deliverable['deadline'])} · peso " + (
            f"{deliverable['weight_percent']:g}%" if deliverable["weight_percent"] is not None else "—"
        )
        with st.expander(header, expanded=not deliverable["confirmed"]):
            if deliverable["evidence"]:
                st.caption(f"Evidência no enunciado: «{deliverable['evidence']}»")
            with st.form(f"deliverable_{deliverable['id']}"):
                title = st.text_input("Título", value=deliverable["title"])
                c1, c2 = st.columns(2)
                has_deadline = c1.checkbox("Tem prazo", value=deliverable["deadline"] is not None)
                deadline = c1.date_input(
                    "Prazo",
                    value=date.fromisoformat(deliverable["deadline"]) if deliverable["deadline"] else today(),
                    format="DD/MM/YYYY",
                )
                has_weight = c2.checkbox("Tem peso na nota", value=deliverable["weight_percent"] is not None)
                weight = c2.number_input(
                    "Peso (%)",
                    min_value=0.0,
                    max_value=100.0,
                    step=5.0,
                    value=float(deliverable["weight_percent"] or 0),
                )
                b1, b2, b3 = st.columns(3)
                save = b1.form_submit_button("Guardar")
                toggle = b2.form_submit_button(
                    "Anular confirmação" if deliverable["confirmed"] else "Guardar e confirmar", type="primary"
                )
                remove = b3.form_submit_button("Remover entregável")
            if save or toggle:
                fields = {
                    "title": title,
                    "deadline": deadline.isoformat() if has_deadline else None,
                    "weight_percent": weight if has_weight else None,
                }
                if toggle:
                    fields["confirmed"] = not deliverable["confirmed"]
                if call(api().patch_deliverable, deliverable["id"], **fields, success="Entregável atualizado"):
                    st.rerun()
            if remove and call(api().delete_deliverable, deliverable["id"]) is None:
                st.rerun()
            st.markdown("**Tarefas** (pode editar, acrescentar ou apagar linhas)")
            _task_editor(deliverable)

    with st.expander("➕ Adicionar entregável em falta"):
        with st.form("add_deliverable", clear_on_submit=True):
            title = st.text_input("Título")
            deadline = st.date_input("Prazo", value=today() + timedelta(days=14), format="DD/MM/YYYY")
            weight = st.number_input("Peso (%)", min_value=0.0, max_value=100.0, step=5.0)
            if st.form_submit_button("Adicionar") and call(
                api().add_deliverable,
                extraction["id"],
                title=title,
                deadline=deadline.isoformat(),
                weight_percent=weight,
            ):
                st.rerun()

    c1, c2 = st.columns(2)
    if c1.button("Confirmar todos os entregáveis"):
        for deliverable in deliverables:
            if not deliverable["confirmed"]:
                call(api().patch_deliverable, deliverable["id"], confirmed=True)
        st.rerun()
    if c2.button("Seguinte: horário →", type="primary", disabled=confirmed == 0):
        go("Horário")


# ---------------------------------------------------------------------------
def _availability_grid(periods: list[dict]) -> pd.DataFrame:
    """Grelha semanal igual ao wireframe 4 do Sprint 1."""
    rows = []
    for hour in range(8, 23):
        row = {"Hora": f"{hour:02d}–{hour + 1:02d}"}
        for weekday, label in enumerate(WEEKDAYS):
            cell = ""
            for p in periods:
                if p["weekday"] != weekday:
                    continue
                start = time.fromisoformat(p["start"])
                end = time.fromisoformat(p["end"])
                if start < time(hour + 1) and end > time(hour):
                    cell = KIND_LABEL[p["kind"]]
            row[label] = cell
        rows.append(row)
    return pd.DataFrame(rows)


def page_availability() -> None:
    st.title("Horário e disponibilidade")
    st.caption("Registe aulas, períodos livres para estudar e indisponibilidades (US04).")
    data = call(api().availability)
    if data is None:
        return
    periods = data["periods"]
    weekly = [p for p in periods if p["weekday"] is not None]
    dated = [p for p in periods if p["specific_date"] is not None]

    st.session_state.setdefault("daily_limit", data["daily_limit_minutes"])
    st.number_input(
        "Limite diário de estudo (minutos)",
        min_value=30,
        max_value=720,
        step=15,
        key="daily_limit",
        help="Usado ao gerar o plano; fica guardado no perfil quando o plano é gerado.",
    )

    def colour(value: str) -> str:
        return {
            "Aula": "background-color:#dbeafe",
            "Livre": "background-color:#dcfce7",
            "Indisp.": "background-color:#fee2e2",
        }.get(value, "")

    st.dataframe(
        _availability_grid(weekly).style.map(colour, subset=WEEKDAYS),
        hide_index=True,
        use_container_width=True,
        height=565,
    )

    with st.form("add_period", clear_on_submit=False):
        st.markdown("**+ Adicionar período**")
        st.caption("Semanal usa o «Dia da semana»; «Data específica» usa a «Data» (exceções pontuais).")
        c1, c2, c3, c4 = st.columns(4)
        kind = c1.selectbox("Tipo", list(KIND_LABEL), format_func=KIND_LABEL.get)
        mode = c2.radio("Repetição", ["Semanal", "Data específica"], horizontal=True)
        weekday = c2.selectbox("Dia da semana", range(7), format_func=lambda i: WEEKDAYS[i])
        specific = c2.date_input("Data", value=today(), format="DD/MM/YYYY")
        start = c3.time_input("Início", value=time(14, 0), step=timedelta(minutes=15))
        end = c4.time_input("Fim", value=time(16, 0), step=timedelta(minutes=15))
        if st.form_submit_button("Guardar período", type="primary"):
            payload = {"kind": kind, "start": start.isoformat(), "end": end.isoformat()}
            if mode == "Semanal":
                payload["weekday"] = weekday
            else:
                payload["specific_date"] = specific.isoformat()
            if call(api().add_availability, **payload, success="Período guardado"):
                st.rerun()

    if periods:
        st.markdown("**Períodos registados**")
        for p in weekly + dated:
            when = WEEKDAYS[p["weekday"]] if p["weekday"] is not None else fmt_date(p["specific_date"])
            c1, c2 = st.columns([5, 1])
            c1.write(f"{when} · {p['start'][:5]}–{p['end'][:5]} · {KIND_LABEL[p['kind']]}")
            if c2.button("Remover", key=f"del_{p['id']}") and call(api().delete_availability, p["id"]) is None:
                st.rerun()

    if st.button("Seguinte: gerar plano →", type="primary"):
        go("Plano")


# ---------------------------------------------------------------------------
def page_plan() -> None:
    st.title("Plano semanal")
    st.caption("Plano gerado por um algoritmo determinístico: mesmos dados → mesmo plano (US05, US06).")
    project = select_project()
    if not project:
        return
    limit_default = st.session_state.get("daily_limit") or (call(api().availability) or {}).get(
        "daily_limit_minutes", 180
    )
    c1, c2, c3 = st.columns([1, 1, 1])
    limit = c1.number_input("Limite diário (min)", min_value=30, max_value=720, step=15, value=int(limit_default))
    start = c2.date_input("Começar em", value=today(), format="DD/MM/YYYY")
    c3.write("")
    if c3.button("Gerar plano", type="primary", use_container_width=True):
        with st.spinner("A calcular o plano…"):
            if call(api().generate_plan, project["id"], int(limit), start.isoformat(), success="Plano gerado"):
                st.rerun()

    if not project["active_plan_id"]:
        st.info("Ainda não há plano para este projeto. Confirme os entregáveis na Revisão e registe o horário.")
        return
    plan = call(api().active_plan, project["id"])
    if not plan:
        return

    deliverables = call(api().project_deliverables, project["id"]) or []
    deadlines = [d["deadline"] for d in deliverables if d["confirmed"] and d["deadline"]]
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Versão do plano", plan["version"])
    m2.metric("Sessões", len(plan["sessions"]))
    m3.metric("Tempo planeado", f"{plan['total_minutes'] // 60} h {plan['total_minutes'] % 60:02d}")
    m4.metric("Prazo mais próximo", fmt_date(min(deadlines)) if deadlines else "—")

    for warning in plan["warnings"]:
        st.warning(warning)

    tab_week, tab_why = st.tabs(["📅 Calendário", "💡 Porquê esta ordem?"])
    with tab_week:
        sessions = plan["sessions"]
        if not sessions:
            st.info("Nenhuma sessão foi agendada. Veja os avisos acima.")
        weeks: dict[date, list[dict]] = {}
        for s in sessions:
            day = date.fromisoformat(s["day"])
            weeks.setdefault(day - timedelta(days=day.weekday()), []).append(s)
        for monday, items in sorted(weeks.items()):
            st.markdown(f"**Semana de {monday:%d-%m-%Y}**")
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Dia": f"{WEEKDAYS[date.fromisoformat(s['day']).weekday()]} {fmt_date(s['day'])}",
                            "Horário": f"{s['start'][:5]}–{s['end'][:5]}",
                            "Tarefa": s["task_title"],
                            "Entregável": s["deliverable_title"],
                            "Prioridade": PRIORITY_ICON.get(s["priority"], s["priority"]),
                        }
                        for s in items
                    ]
                ),
                hide_index=True,
                use_container_width=True,
            )
        st.button("Exportar .ics (Sprint 3 · US09)", disabled=True)
    with tab_why:
        st.markdown(
            "**Regra:** prioridade = peso na nota × urgência, com urgência = 1 / (1 + dias até ao prazo). "
            "A cada estimativa soma-se uma margem de 25% (falácia do planeamento) e o trabalho é repartido "
            "em sessões de no máximo 90 minutos, em dias diferentes sempre que possível (prática distribuída)."
        )
        explanations = sorted(plan["explanations"], key=lambda e: e["rank"])
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "#": e["rank"],
                        "Tarefa": e["task_title"],
                        "Entregável": e["deliverable_title"],
                        "Prioridade": PRIORITY_ICON.get(e["priority_label"]),
                        "Peso": f"{e['weight_used']:g}%" + (" *" if e["weight_missing"] else ""),
                        "Dias até ao prazo": e["days_left"],
                        "Urgência": round(e["urgency"], 3),
                        "Pontuação": round(e["score"], 4),
                        "Estimativa → com margem": f"{e['estimated_minutes']} → {e['buffered_minutes']} min",
                        "Sessões": e["sessions"],
                    }
                    for e in explanations
                ]
            ),
            hide_index=True,
            use_container_width=True,
        )
        if any(e["weight_missing"] for e in explanations):
            st.caption("* Peso em falta no enunciado: foi usado o valor neutro de 50%.")
        for e in explanations:
            st.markdown(f"- **{e['task_title']}** — {e['text']}")


# ---------------------------------------------------------------------------
def main() -> None:
    st.session_state.setdefault("page", "Início")
    if "nav_target" in st.session_state:
        st.session_state.page = st.session_state.pop("nav_target")
    with st.sidebar:
        st.markdown("## 🧭 StudyPilot")
        st.caption("Do enunciado ao plano semanal")
        st.radio("Navegação", PAGES, key="page", label_visibility="collapsed")
        st.divider()
        try:
            health = api().health()
            st.caption(f"API ligada · extrator: `{health['llm_provider']}`")
        except ApiError as exc:
            st.error(exc.detail)
            st.stop()
        st.caption("Progresso, replaneamento, exportação .ics e eliminação de dados: Sprint 3.")

    {
        "Início": page_home,
        "Novo projeto": page_new_project,
        "Revisão": page_review,
        "Horário": page_availability,
        "Plano": page_plan,
    }[st.session_state.page]()


main()
