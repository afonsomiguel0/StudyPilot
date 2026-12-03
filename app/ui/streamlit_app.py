"""Interface Streamlit do StudyPilot.

Arranque (com a API já a correr):  streamlit run app/ui/streamlit_app.py
Ou, mais simples:                    python iniciar_studypilot.py

Fluxo guiado em 4 passos, pela ordem do mapa de navegação do Sprint 1 (secção 4.5):
1 Enunciado → 2 Rever → 3 Horário → 4 Plano. A barra lateral mostra o projeto
escolhido e o que já está feito em cada passo.

A interface não tem lógica de negócio: valida o mínimo para guiar o estudante e
envia tudo para a API, que é quem decide.
"""

from __future__ import annotations

import math
import sys
from datetime import date, time, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # permite `streamlit run` a partir da raiz

from app.config import get_settings, now_time, today
from app.ui.api_client import ApiClient, ApiError
from app.ui.task_changes import diff_tasks

HOME = "🏠 Início"
DAY = "📅 O meu dia"
STEP1 = "1 · Enunciado"
STEP2 = "2 · Rever"
STEP3 = "3 · Horário"
STEP4 = "4 · Plano"
PAGES = [HOME, DAY, STEP1, STEP2, STEP3, STEP4]
WEEKDAYS_LONG = ["Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira", "Sábado", "Domingo"]
MONTHS = [
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
]

WEEKDAYS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
KIND_LABEL = {"livre": "Livre", "aula": "Aula", "indisponivel": "Indisp."}
KIND_HELP = {
    "livre": "🟩 Livre (para estudar)",
    "aula": "🟦 Aula",
    "indisponivel": "🟥 Indisponível",
}
PRIORITY_ICON = {"Alta": "🔴 Alta", "Média": "🟠 Média", "Baixa": "🟢 Baixa", None: "—"}
NEW_COURSE = "➕ Nova unidade curricular…"

st.set_page_config(page_title="StudyPilot", page_icon="🧭", layout="wide")


# ---------------------------------------------------------------------------- utilitários
@st.cache_resource
def api() -> ApiClient:
    return ApiClient(get_settings().api_base_url)


def go(page: str) -> None:
    """Muda de página no próximo ciclo (o widget de navegação não pode ser alterado depois de criado)."""
    st.session_state.nav_target = page
    st.rerun()


def select_project(project_id: int) -> None:
    """Escolhe o projeto no próximo ciclo (a caixa da barra lateral já pode existir neste)."""
    st.session_state.pending_project_id = project_id


def flash(message: str, kind: str = "success") -> None:
    """Mensagem que sobrevive a um st.rerun (mostrada no topo da página seguinte)."""
    st.session_state.setdefault("flash", []).append((kind, message))


def show_flash() -> None:
    for kind, message in st.session_state.pop("flash", []):
        getattr(st, kind)(message)


def call(fn, *args, **kwargs):
    """Executa um pedido à API. Devolve None em caso de erro (e mostra a mensagem, NF01)."""
    try:
        return fn(*args, **kwargs)
    except ApiError as exc:
        st.error(exc.detail)
        return None


def fmt_date(value: str | None) -> str:
    return date.fromisoformat(value).strftime("%d-%m-%Y") if value else "—"


def fmt_minutes(minutes: int) -> str:
    hours, rest = divmod(int(minutes), 60)
    return f"{hours} h {rest:02d}" if hours else f"{rest} min"


def weekday_label(value: str) -> str:
    day = date.fromisoformat(value)
    return f"{WEEKDAYS[day.weekday()]} {day:%d-%m}"


def missing(deliverable: dict) -> list[str]:
    """O que impede um entregável de ser confirmado (o mesmo que a API verifica)."""
    problems = []
    if not deliverable["deadline"]:
        problems.append("falta o prazo")
    if not deliverable["tasks"]:
        problems.append("não tem tarefas")
    return problems


# ---------------------------------------------------------------------------- estado do projeto
def load_projects() -> list[dict]:
    return call(api().projects) or []


def current_project(projects: list[dict]) -> dict | None:
    ids = [p["id"] for p in projects]
    if not ids:
        st.session_state.pop("project_id", None)
        return None
    if st.session_state.get("project_id") not in ids:
        st.session_state.project_id = ids[-1]
    return next(p for p in projects if p["id"] == st.session_state.project_id)


def project_progress(project: dict | None) -> dict:
    """Estado de cada passo para o projeto escolhido (alimenta a barra lateral e os avisos)."""
    progress = {"pdf": False, "deliverables": 0, "confirmed": 0, "free": False, "plan": None}
    availability = call(api().availability) or {"periods": []}
    progress["free"] = any(p["kind"] == "livre" for p in availability["periods"])
    if not project:
        return progress
    progress["pdf"] = any(d["has_extraction"] for d in project["documents"])
    deliverables = call(api().project_deliverables, project["id"]) or []
    progress["deliverables"] = len(deliverables)
    progress["confirmed"] = sum(d["confirmed"] for d in deliverables)
    if project["active_plan_id"]:
        plan = call(api().active_plan, project["id"])
        progress["plan"] = plan["status"] if plan else None
    return progress


def next_step(progress: dict) -> str:
    if not progress["pdf"]:
        return STEP1
    if not progress["confirmed"]:
        return STEP2
    if not progress["free"]:
        return STEP3
    return STEP4


# ---------------------------------------------------------------------------- Início
def page_home(projects: list[dict], progress: dict) -> None:
    st.title("🧭 StudyPilot")
    st.markdown(
        "**Do enunciado ao plano de estudo.** Carregue o PDF de um trabalho e receba um plano semanal "
        "que respeita as suas aulas e explica as prioridades."
    )

    steps = st.columns(4)
    for column, (title, text) in zip(
        steps,
        [
            ("1 · Enunciado", "Carregue o PDF. O StudyPilot encontra entregáveis, prazos e pesos."),
            ("2 · Rever", "Confirme ou corrija o que foi encontrado. Nada entra no plano sem a sua confirmação."),
            ("3 · Horário", "Marque aulas e os períodos livres em que aceita estudar."),
            ("4 · Plano", "Gere o plano semanal e veja porque cada tarefa tem aquela prioridade."),
        ],
        strict=True,
    ):
        with column.container(border=True):
            st.markdown(f"**{title}**")
            st.caption(text)

    if not projects:
        st.info("Ainda não tem projetos. Comece por carregar o enunciado de um trabalho.")
        if st.button("Começar: carregar enunciado →", type="primary"):
            go(STEP1)
        return

    _today_card()

    upcoming = sorted((p for p in projects if p["next_deadline"]), key=lambda p: p["next_deadline"])
    c1, c2, c3 = st.columns(3)
    c1.metric("Projetos", len(projects))
    c2.metric("Com plano", sum(1 for p in projects if p["active_plan_id"]))
    c3.metric("Próximo prazo", fmt_date(upcoming[0]["next_deadline"]) if upcoming else "—")

    st.subheader("Os seus projetos")
    for project in reversed(projects):
        with st.container(border=True):
            left, right = st.columns([4, 1], vertical_alignment="center")
            left.markdown(
                f"**{project['title']}**  \n{project['course_name']} · próximo prazo "
                f"{fmt_date(project['next_deadline'])}"
            )
            if right.button("Abrir", key=f"open_{project['id']}", width="stretch"):
                select_project(project["id"])
                go(next_step(project_progress(project)))
    if st.button("➕ Novo projeto"):
        st.session_state.new_project_mode = True
        go(STEP1)


def long_date(value: date) -> str:
    return f"{WEEKDAYS_LONG[value.weekday()]}, {value.day} de {MONTHS[value.month - 1]}"


def _today_card() -> None:
    """Resumo de hoje na página inicial."""
    agenda = call(api().agenda)
    if not agenda:
        return
    study = [i for i in agenda["items"] if i["kind"] == "estudo"]
    with st.container(border=True):
        left, right = st.columns([4, 1], vertical_alignment="center")
        if study:
            now = now_time().strftime("%H:%M")
            upcoming = [i for i in study if i["end"][:5] > now]
            nxt = upcoming[0] if upcoming else None
            text = f"**Hoje:** {len(study)} sessão(ões) de estudo · {fmt_minutes(agenda['study_minutes'])}"
            if nxt:
                text += f"  \nA seguir: **{nxt['start'][:5]}** {nxt['title']} ({nxt['project_title']})"
            else:
                text += "  \nJá terminou o estudo planeado para hoje. 🎉"
            left.markdown(text)
        elif agenda["next_session"]:
            n = agenda["next_session"]
            left.markdown(
                f"**Hoje** não tem estudo planeado.  \nPróxima sessão: "
                f"**{weekday_label(n['day'])} às {n['start'][:5]}** — {n['title']}"
            )
        else:
            left.markdown("**Hoje** não tem estudo planeado. Gere um plano para ver aqui o seu dia.")
        if right.button("Ver o meu dia", type="primary", width="stretch"):
            st.session_state.agenda_day = today()
            go(DAY)


# ---------------------------------------------------------------------------- O meu dia
KIND_STYLE = {
    "estudo": ("📚", "#1B6E5A"),
    "aula": ("🏫", "#2563eb"),
    "indisponivel": ("⛔", "#b91c1c"),
}


def _shift_day(delta: int) -> None:
    st.session_state.agenda_day = st.session_state.agenda_day + timedelta(days=delta)


def _go_to_day(value: str) -> None:
    st.session_state.agenda_day = date.fromisoformat(value)


def _set_today() -> None:
    st.session_state.agenda_day = today()


def page_day() -> None:
    st.session_state.setdefault("agenda_day", today())
    c1, c2, c3, c4 = st.columns([1, 2, 1, 1], vertical_alignment="bottom")
    c1.button("◀ Dia anterior", on_click=_shift_day, args=(-1,), width="stretch")
    c2.date_input("Dia", key="agenda_day", format="DD/MM/YYYY", label_visibility="collapsed")
    c3.button("Dia seguinte ▶", on_click=_shift_day, args=(1,), width="stretch")
    c4.button("Hoje", on_click=_set_today, width="stretch", disabled=st.session_state.agenda_day == today())

    day: date = st.session_state.agenda_day
    is_today = day == today()
    st.title(("Hoje · " if is_today else "") + long_date(day))

    agenda = call(api().agenda, day.isoformat())
    if agenda is None:
        return
    for title in agenda["outdated_projects"]:
        st.warning(f"O plano de «{title}» está desatualizado: gere-o de novo no passo 4 para este dia ficar certo.")

    study = [i for i in agenda["items"] if i["kind"] == "estudo"]
    limit = agenda["daily_limit_minutes"]
    m1, m2, m3 = st.columns(3)
    m1.metric("Estudo planeado", fmt_minutes(agenda["study_minutes"]))
    m2.metric("Sessões", len(study))
    m3.metric("Limite diário", fmt_minutes(limit))
    if study:
        st.progress(min(agenda["study_minutes"] / limit, 1.0), text=f"{agenda['study_minutes']} de {limit} min")

    if not agenda["items"]:
        st.info("Nada marcado neste dia: sem aulas e sem estudo planeado.")
    now = now_time().strftime("%H:%M") if is_today else None
    flagged_next = False
    for item in agenda["items"]:
        icon, colour = KIND_STYLE[item["kind"]]
        start, end = item["start"][:5], item["end"][:5]
        badge = ""
        if now and item["kind"] == "estudo":
            if start <= now < end:
                badge = " · ⏰ **agora**"
            elif now < start and not flagged_next:
                badge = " · ➡️ **a seguir**"
                flagged_next = True
            elif end <= now:
                badge = " · ✔️ já passou"
        with st.container(border=True):
            left, right = st.columns([1, 5], vertical_alignment="center")
            left.markdown(
                f"<div style='font-size:1.1rem;font-weight:600;color:{colour}'>{start}–{end}</div>"
                f"<div style='color:gray;font-size:.85rem'>{fmt_minutes(item['minutes'])}</div>",
                unsafe_allow_html=True,
            )
            if item["kind"] == "estudo":
                priority = PRIORITY_ICON.get(item["priority"], "")
                deadline = f" · entrega {fmt_date(item['deadline'])}" if item["deadline"] else ""
                right.markdown(
                    f"{icon} **{item['title']}**{badge}  \n"
                    f"{item['project_title']} · {item['course_name']}{deadline} · {priority}"
                )
            else:
                right.markdown(f"{icon} **{item['title']}**")

    if not study:
        nxt = agenda["next_session"]
        if nxt and nxt["day"] != day.isoformat():
            st.info(
                f"Sem estudo planeado neste dia. Próxima sessão: **{long_date(date.fromisoformat(nxt['day']))} "
                f"às {nxt['start'][:5]}** — {nxt['title']} ({nxt['project_title']})."
            )
            st.button("Ir para esse dia", on_click=_go_to_day, args=(nxt["day"],))
        elif not nxt:
            st.info("Ainda não há planos gerados. Siga os passos 1 a 4 para criar o primeiro.")
    st.caption("Marcar sessões como feitas e replanear atrasos chega no Sprint 3 (US07 e US08).")


# ---------------------------------------------------------------------------- 1 · Enunciado
def _process_pdf(project_id: int, uploaded) -> bool:
    with st.status("A processar o enunciado…", expanded=True) as status:
        st.write("A ler o PDF…")
        document = call(api().upload, project_id, uploaded.name, uploaded.getvalue())
        if not document:
            status.update(label="O PDF foi rejeitado — veja a mensagem acima", state="error")
            return False
        st.write(f"PDF lido: {document['page_count']} página(s). A procurar entregáveis, prazos e pesos…")
        extraction = call(api().extract, document["id"])
        if not extraction:
            status.update(label="A análise falhou — pode tentar de novo no passo 2", state="error")
            return False
        found = len(extraction["deliverables"])
        status.update(label=f"Concluído: {found} entregável(eis) encontrado(s)", state="complete")
    flash(f"Enunciado analisado: {found} entregável(eis) encontrado(s). Confirme-os abaixo.")
    return True


def page_upload(project: dict | None) -> None:
    st.title("1 · Enunciado")
    new_mode = st.session_state.get("new_project_mode") or project is None

    # Projeto escolhido ainda sem enunciado (ex.: o upload anterior falhou): carregar aqui.
    if project and not project["documents"] and not new_mode:
        st.info(f"O projeto **{project['title']}** ainda não tem enunciado. Carregue o PDF.")
        uploaded = st.file_uploader("Enunciado em PDF (máx. 10 MB)", type=["pdf"], key="pdf_existing")
        if st.button("Analisar enunciado", type="primary", disabled=uploaded is None) and _process_pdf(
            project["id"], uploaded
        ):
            go(STEP2)
        if st.button("Criar outro projeto"):
            st.session_state.new_project_mode = True
            st.rerun()
        return

    if project and project["documents"] and not new_mode:
        document = project["documents"][-1]
        st.success(
            f"O projeto **{project['title']}** já tem o enunciado *{document['filename']}* "
            f"({document['page_count']} pág.)."
        )
        with st.expander("Ver início do texto extraído"):
            st.caption(document["text_preview"] + "…")
        c1, c2 = st.columns(2)
        if c1.button("Seguinte: rever →", type="primary"):
            go(STEP2)
        if c2.button("➕ Criar novo projeto"):
            st.session_state.new_project_mode = True
            st.rerun()
        return

    st.caption("Crie um projeto para o trabalho e carregue o enunciado em PDF.")
    courses = call(api().courses) or []
    options = [*courses, NEW_COURSE]
    course = st.selectbox(
        "Unidade curricular",
        options,
        index=0 if courses else len(options) - 1,
        format_func=lambda c: c if c == NEW_COURSE else f"{c['name']} ({c['academic_year']})",
    )
    new_course_name = ""
    if course == NEW_COURSE:
        c1, c2 = st.columns([3, 1])
        new_course_name = c1.text_input("Nome da nova UC", placeholder="Ex.: Laboratório de Programação")
        year = c2.text_input("Ano letivo", value="2026/2027")
    uploaded = st.file_uploader("Enunciado em PDF (máx. 10 MB)", type=["pdf"])
    default_title = Path(uploaded.name).stem.replace("_", " ") if uploaded else ""
    title = st.text_input(
        "Nome do projeto",
        value=default_title,
        placeholder="Ex.: Trabalho prático de SD",
        help="Se deixar o nome do ficheiro, pode alterá-lo mais tarde.",
    )

    ready = uploaded is not None and len(title.strip()) >= 3 and (course != NEW_COURSE or new_course_name.strip())
    cols = st.columns([1, 1, 3])
    submitted = cols[0].button("Carregar e analisar", type="primary", disabled=not ready)
    if project and cols[1].button("Cancelar"):
        st.session_state.new_project_mode = False
        st.rerun()
    if not ready:
        st.caption(
            "Para continuar: escolha o PDF, dê um nome ao projeto (3+ caracteres)"
            + (" e indique o nome da UC." if course == NEW_COURSE else ".")
        )
    if not submitted:
        return

    if course == NEW_COURSE:
        course = call(api().create_course, new_course_name, year)
        if not course:
            return
    created = call(api().create_project, course["id"], title)
    if not created:
        return
    select_project(created["id"])
    st.session_state.new_project_mode = False
    if _process_pdf(created["id"], uploaded):
        go(STEP2)
    st.warning("O projeto foi criado, mas ficou sem enunciado. Carregue outro PDF para ele neste passo.")
    if st.button("Carregar outro PDF para este projeto", type="primary"):
        st.rerun()


# ---------------------------------------------------------------------------- 2 · Rever
def _deliverable_card(deliverable: dict) -> None:
    problems = missing(deliverable)
    if deliverable["confirmed"]:
        status = "✅ Confirmado"
    elif problems:
        status = "⚠️ " + " e ".join(problems).capitalize()
    else:
        status = "📝 Por confirmar"
    weight = f"{deliverable['weight_percent']:g}%" if deliverable["weight_percent"] is not None else "—"
    header = f"{status} · **{deliverable['title']}** · prazo {fmt_date(deliverable['deadline'])} · peso {weight}"

    with st.expander(header, expanded=not deliverable["confirmed"] and bool(problems)):
        if deliverable["evidence"]:
            st.caption(f"No enunciado: «{deliverable['evidence']}»")
        with st.form(f"deliverable_{deliverable['id']}", border=False):
            title = st.text_input("Título", value=deliverable["title"])
            c1, c2 = st.columns(2)
            deadline = c1.date_input(
                "Prazo de entrega",
                value=date.fromisoformat(deliverable["deadline"]) if deliverable["deadline"] else None,
                format="DD/MM/YYYY",
                help="Obrigatório para confirmar. Deixe vazio se o enunciado não indicar.",
            )
            weight_value = c2.number_input(
                "Peso na nota (%)",
                min_value=0.0,
                max_value=100.0,
                step=5.0,
                value=float(deliverable["weight_percent"]) if deliverable["weight_percent"] is not None else None,
                placeholder="Desconhecido",
                format="%.1f",
                help="Opcional. Sem peso, o plano usa um valor neutro de 50%.",
            )
            b1, b2 = st.columns([1, 3])
            if deliverable["confirmed"]:
                primary = b1.form_submit_button("Guardar", type="primary")
                undo = b2.form_submit_button("↩️ Anular confirmação")
                confirm = False
            else:
                confirm = b1.form_submit_button("✅ Confirmar", type="primary")
                primary = b2.form_submit_button("Guardar sem confirmar")
                undo = False
        if primary or confirm or undo:
            fields = {
                "title": title,
                "deadline": deadline.isoformat() if deadline else None,
                "weight_percent": weight_value,
            }
            if confirm:
                fields["confirmed"] = True
            if undo:
                fields["confirmed"] = False
            if call(api().patch_deliverable, deliverable["id"], **fields):
                flash(f"«{title}» {'confirmado' if confirm else 'guardado'}.")
                st.rerun()

        _task_editor(deliverable)

        with st.popover("🗑️ Remover este entregável"):
            st.write(
                "Remove o entregável e as suas tarefas. Use quando a extração encontrou algo que não é um entregável."
            )
            if st.button("Sim, remover", key=f"del_d_{deliverable['id']}", type="primary") and call(
                api().delete_deliverable, deliverable["id"]
            ):
                flash(f"«{deliverable['title']}» removido.", "info")
                st.rerun()


def _task_editor(deliverable: dict) -> None:
    original = {t["id"]: t for t in deliverable["tasks"]}
    total = sum(t["estimated_minutes"] for t in deliverable["tasks"])
    st.markdown(f"**Tarefas** · estimativa total {fmt_minutes(total)} (o plano acrescenta 25% de margem)")
    frame = pd.DataFrame(
        [{"id": t["id"], "Tarefa": t["title"], "Minutos": t["estimated_minutes"]} for t in deliverable["tasks"]],
        columns=["id", "Tarefa", "Minutos"],
    )
    with st.form(f"tasks_{deliverable['id']}", border=False):
        edited = st.data_editor(
            frame,
            key=f"editor_{deliverable['id']}",
            num_rows="dynamic",
            hide_index=True,
            width="stretch",
            column_config={
                "id": None,
                "Tarefa": st.column_config.TextColumn(width="large"),
                "Minutos": st.column_config.NumberColumn(min_value=15, max_value=1200, step=15, default=60),
            },
        )
        st.caption(
            "Edite diretamente na tabela; acrescente linhas no fim; para apagar, selecione a linha e use o "
            "caixote. Depois carregue em «Guardar tarefas»."
        )
        save = st.form_submit_button("Guardar tarefas")
    if not save:
        return

    changes = diff_tasks(original, edited.to_dict("records"))
    errors = list(changes.problems)
    if not errors:
        for task_id, title, minutes in changes.update:
            if not call(api().patch_task, task_id, title=title, estimated_minutes=minutes):
                errors.append(f"Não foi possível atualizar «{title}».")
        for title, minutes in changes.create:
            if not call(api().add_task, deliverable["id"], title, minutes):
                errors.append(f"Não foi possível acrescentar «{title}».")
        for task_id in changes.delete:
            if not call(api().delete_task, task_id):
                errors.append(f"Não foi possível remover «{original[task_id]['title']}».")
    if errors:
        for message in errors:
            st.warning(message)
    else:
        flash("Tarefas guardadas.")
        st.rerun()


def page_review(project: dict | None) -> None:
    st.title("2 · Rever")
    if not project:
        st.info("Ainda não há projetos.")
        if st.button("Ir para 1 · Enunciado", type="primary"):
            go(STEP1)
        return
    if not project["documents"]:
        st.warning("Este projeto ainda não tem enunciado.")
        if st.button("Carregar enunciado", type="primary"):
            go(STEP1)
        return
    document = project["documents"][-1]
    if not document["has_extraction"]:
        st.warning("O enunciado ainda não foi analisado.")
        if st.button("Analisar agora", type="primary") and call(api().extract, document["id"]):
            st.rerun()
        return

    extraction = call(api().extraction, document["id"])
    if not extraction:
        return
    if extraction["validation_status"] != "valida":
        st.error("A resposta do serviço de IA não respeitou o formato esperado e foi rejeitada.")
        if st.button("Analisar de novo", type="primary") and call(api().extract, document["id"]):
            st.rerun()
        return

    deliverables = extraction["deliverables"]
    confirmed = sum(d["confirmed"] for d in deliverables)
    attention = sum(1 for d in deliverables if not d["confirmed"] and missing(d))
    st.caption(
        f"Documento *{document['filename']}* · analisado por `{extraction['provider']}`. "
        "Confirme cada entregável; só os confirmados entram no plano."
    )
    c1, c2, c3 = st.columns(3)
    c1.metric("Entregáveis", len(deliverables))
    c2.metric("Confirmados", f"{confirmed} de {len(deliverables)}")
    c3.metric("Precisam de atenção", attention)

    c1, c2, c3 = st.columns([2, 2, 2])
    pending = [d for d in deliverables if not d["confirmed"]]
    complete = [d for d in pending if not missing(d)]
    if c1.button(f"✅ Confirmar os completos ({len(complete)})", disabled=not complete):
        failed = [d["title"] for d in complete if not call(api().patch_deliverable, d["id"], confirmed=True)]
        if not failed:
            skipped = len(pending) - len(complete)
            flash(
                f"{len(complete)} entregável(eis) confirmado(s)."
                + (f" {skipped} precisam de prazo ou tarefas antes de confirmar." if skipped else "")
            )
            st.rerun()
    with c2.popover("🔄 Analisar o PDF de novo"):
        st.write("Volta a extrair do enunciado e **substitui** as correções feitas aqui.")
        if st.button("Sim, analisar de novo", type="primary") and call(api().extract, document["id"]):
            flash("Enunciado analisado de novo.", "info")
            st.rerun()
    if c3.button("Seguinte: horário →", type="primary", disabled=confirmed == 0):
        go(STEP3)
    if confirmed == 0:
        st.caption("Confirme pelo menos um entregável para continuar.")

    if extraction["warnings"]:
        with st.expander(f"Avisos da análise automática ({len(extraction['warnings'])})"):
            st.caption("Valores que não constavam do enunciado foram removidos para não inventar datas nem pesos.")
            for warning in extraction["warnings"]:
                st.markdown(f"- {warning}")

    if not deliverables:
        st.info("Não foram encontrados entregáveis. Acrescente-os à mão abaixo.")
    st.caption("Abra um entregável para corrigir o título, o prazo, o peso ou as tarefas.")
    for deliverable in deliverables:
        _deliverable_card(deliverable)

    with st.expander("➕ Acrescentar um entregável que faltou"):
        with st.form("add_deliverable", clear_on_submit=True, border=False):
            title = st.text_input("Título")
            c1, c2 = st.columns(2)
            deadline = c1.date_input("Prazo de entrega", value=None, format="DD/MM/YYYY")
            weight = c2.number_input(
                "Peso na nota (%)", min_value=0.0, max_value=100.0, step=5.0, value=None, placeholder="Desconhecido"
            )
            if st.form_submit_button("Acrescentar") and call(
                api().add_deliverable,
                extraction["id"],
                title=title,
                deadline=deadline.isoformat() if deadline else None,
                weight_percent=weight,
            ):
                flash(f"«{title}» acrescentado. Junte-lhe tarefas e confirme-o.")
                st.rerun()


# ---------------------------------------------------------------------------- 3 · Horário
def _availability_grid(periods: list[dict]) -> pd.DataFrame:
    """Grelha semanal igual ao wireframe 4 do Sprint 1 (só períodos semanais)."""
    hours = [p for p in periods if p["weekday"] is not None]
    first = min([8, *(time.fromisoformat(p["start"]).hour for p in hours)])
    last = max([20, *(math.ceil(_minutes(p["end"]) / 60) for p in hours)])
    rows = []
    for hour in range(first, last):
        row = {"Hora": f"{hour:02d}–{hour + 1:02d}"}
        for weekday, label in enumerate(WEEKDAYS):
            cell = ""
            for p in hours:
                if (
                    p["weekday"] == weekday
                    and _minutes(p["start"]) < (hour + 1) * 60
                    and _minutes(p["end"]) > hour * 60
                ):
                    cell = KIND_LABEL[p["kind"]]
            row[label] = cell
        rows.append(row)
    return pd.DataFrame(rows)


def _minutes(value: str) -> int:
    parsed = time.fromisoformat(value)
    return parsed.hour * 60 + parsed.minute


def _save_limit() -> None:
    if call(api().set_daily_limit, int(st.session_state.limit_input)):
        st.toast("Limite diário guardado", icon="✅")


def page_availability() -> None:
    st.title("3 · Horário")
    st.caption(
        "Marque as aulas e os períodos **livres** em que aceita estudar. O plano só usa tempo livre e nunca "
        "passa do limite diário."
    )
    data = call(api().availability)
    if data is None:
        return
    periods = data["periods"]
    weekly = [p for p in periods if p["weekday"] is not None]
    dated = sorted((p for p in periods if p["specific_date"] is not None), key=lambda p: p["specific_date"])

    st.number_input(
        "Limite diário de estudo (minutos)",
        min_value=30,
        max_value=720,
        step=15,
        value=data["daily_limit_minutes"],
        key="limit_input",
        on_change=_save_limit,
        help="Guardado automaticamente. Ex.: 180 = no máximo 3 horas de estudo por dia.",
    )

    if not any(p["kind"] == "livre" for p in periods):
        st.warning("Ainda não há períodos **Livre**: o plano precisa de pelo menos um para poder agendar estudo.")

    left, right = st.columns([3, 2], gap="large")
    with left:

        def colour(value: str) -> str:
            return {
                "Aula": "background-color:#dbeafe;color:#1e3a8a",
                "Livre": "background-color:#dcfce7;color:#14532d",
                "Indisp.": "background-color:#fee2e2;color:#7f1d1d",
            }.get(value, "")

        grid = _availability_grid(periods)
        st.dataframe(
            grid.style.map(colour, subset=WEEKDAYS), hide_index=True, width="stretch", height=36 * (len(grid) + 1) + 3
        )

    with right, st.container(border=True):
        st.markdown("**➕ Acrescentar período**")
        kind = st.selectbox(
            "Tipo",
            list(KIND_LABEL),
            format_func=KIND_HELP.get,
            help="Livre: tempo em que aceita estudar (o plano só usa estes). Aula: nunca é usado. "
            "Indisponível: trabalho, transportes, compromissos…",
        )
        repeat = st.segmented_control("Repete-se", ["Todas as semanas", "Só num dia"], default="Todas as semanas")
        if repeat == "Só num dia":
            specific = st.date_input("Dia", value=today(), min_value=today(), format="DD/MM/YYYY")
            days = []
        else:
            days = st.multiselect(
                "Dias da semana",
                list(range(7)),
                default=[0],
                format_func=lambda i: WEEKDAYS[i],
                placeholder="Escolha um ou mais dias",
            )
            specific = None
        c1, c2 = st.columns(2)
        start = c1.time_input("Das", value=time(14, 0), step=timedelta(minutes=15))
        end = c2.time_input("Até", value=time(18, 0), step=timedelta(minutes=15))
        can_add = repeat == "Só num dia" or bool(days)
        if st.button("Guardar período", type="primary", disabled=not can_add, width="stretch"):
            base = {"kind": kind, "start": start.isoformat(), "end": end.isoformat()}
            payloads = (
                [{**base, "specific_date": specific.isoformat()}]
                if specific
                else [{**base, "weekday": d} for d in sorted(days)]
            )
            saved = [p for p in payloads if call(api().add_availability, **p)]
            if len(saved) == len(payloads):
                flash(f"{len(saved)} período(s) guardado(s).")
                st.rerun()

    st.subheader("Períodos registados")
    if not periods:
        st.caption("Nenhum período ainda.")
    for p in weekly + dated:
        when = (
            WEEKDAYS[p["weekday"]] + " (todas as semanas)"
            if p["weekday"] is not None
            else (fmt_date(p["specific_date"]) + " (só nesse dia)")
        )
        c1, c2 = st.columns([6, 1], vertical_alignment="center")
        c1.write(f"{KIND_LABEL[p['kind']]} · {when} · {p['start'][:5]}–{p['end'][:5]}")
        if c2.button("🗑️", key=f"del_{p['id']}", help="Remover este período") and call(
            api().delete_availability, p["id"]
        ):
            flash("Período removido.", "info")
            st.rerun()

    if st.button("Seguinte: gerar plano →", type="primary"):
        go(STEP4)


# ---------------------------------------------------------------------------- 4 · Plano
def page_plan(project: dict | None, progress: dict) -> None:
    st.title("4 · Plano")
    if not project:
        st.info("Ainda não há projetos.")
        return
    if not progress["confirmed"]:
        st.warning("Ainda não há entregáveis confirmados: o plano só usa o que confirmou no passo 2.")
        if st.button("Ir para 2 · Rever", type="primary"):
            go(STEP2)
        return
    if not progress["free"]:
        st.warning("Ainda não há períodos livres no horário: o plano não tem onde colocar as sessões.")
        if st.button("Ir para 3 · Horário", type="primary"):
            go(STEP3)
        return

    unconfirmed = progress["deliverables"] - progress["confirmed"]
    if unconfirmed:
        st.info(f"{unconfirmed} entregável(eis) por confirmar não entram no plano.")

    limit = (call(api().availability) or {}).get("daily_limit_minutes", 180)
    plan = call(api().active_plan, project["id"]) if project["active_plan_id"] else None
    c1, c2, c3 = st.columns([1, 1, 1], vertical_alignment="bottom")
    start = c1.date_input("Começar em", value=today(), min_value=today(), format="DD/MM/YYYY")
    c2.metric("Limite diário", fmt_minutes(limit), help="Altere no passo 3 · Horário.")
    label = "Gerar plano" if not plan else "Gerar de novo"
    if c3.button(label, type="primary", width="stretch"):
        with st.spinner("A calcular o plano…"):
            if call(api().generate_plan, project["id"], int(limit), start.isoformat()):
                flash("Plano gerado.")
                st.rerun()

    if not plan:
        st.info("Carregue em «Gerar plano» para criar o seu plano semanal.")
        return
    if plan["status"] == "desatualizado":
        st.warning(
            "⚠️ Alterou entregáveis, tarefas ou o horário depois de gerar este plano. "
            "Carregue em «Gerar de novo» para o atualizar."
        )

    m1, m2, m3 = st.columns(3)
    m1.metric("Sessões", len(plan["sessions"]))
    m2.metric("Tempo planeado", fmt_minutes(plan["total_minutes"]))
    m3.metric("Versão", plan["version"], help=f"Gerado para começar em {fmt_date(plan['start_date'])}.")
    _plan_problems(plan)

    tab_week, tab_why = st.tabs(["📅 Agenda", "💡 Porquê esta ordem?"])
    with tab_week:
        sessions = plan["sessions"]
        if not sessions:
            st.info("Nenhuma sessão foi agendada. Veja os avisos acima.")
        by_week: dict[date, list[dict]] = {}
        for s in sessions:
            day = date.fromisoformat(s["day"])
            by_week.setdefault(day - timedelta(days=day.weekday()), []).append(s)
        for monday, items in sorted(by_week.items()):
            total = sum(s["minutes"] for s in items)
            st.markdown(f"**Semana de {monday:%d-%m-%Y}** · {fmt_minutes(total)}")
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Dia": weekday_label(s["day"]),
                            "Horário": f"{s['start'][:5]}–{s['end'][:5]}",
                            "Prioridade": PRIORITY_ICON.get(s["priority"], s["priority"]),
                            "Tarefa": s["task_title"],
                            "Entregável": s["deliverable_title"],
                        }
                        for s in items
                    ]
                ),
                hide_index=True,
                width="stretch",
                column_config={
                    "Dia": st.column_config.TextColumn(width=80),
                    "Horário": st.column_config.TextColumn(width=110),
                    "Prioridade": st.column_config.TextColumn(width=100),
                },
            )
        st.button("Exportar para o calendário (.ics) — Sprint 3", disabled=True)
    with tab_why:
        st.markdown(
            "**Como se decide a ordem:** prioridade = peso na nota × urgência, com urgência = 1 / (1 + dias até ao "
            "prazo). Cada estimativa leva +25% de margem (subestimamos sempre o tempo) e o trabalho é dividido em "
            "sessões de até 90 minutos, em dias diferentes sempre que possível (estudo espaçado)."
        )
        explanations = sorted(plan["explanations"], key=lambda e: e["rank"])
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "#": e["rank"],
                        "Prioridade": PRIORITY_ICON.get(e["priority_label"]),
                        "Tarefa": e["task_title"],
                        "Peso": f"{e['weight_used']:g}%" + (" *" if e["weight_missing"] else ""),
                        "Dias até ao prazo": e["days_left"],
                        "Pontuação": round(e["score"], 4),
                        "Tempo (c/ margem)": fmt_minutes(e["buffered_minutes"]),
                        "Sessões": e["sessions"],
                    }
                    for e in explanations
                ]
            ),
            hide_index=True,
            width="stretch",
        )
        if any(e["weight_missing"] for e in explanations):
            st.caption("* Peso em falta no enunciado: foi usado o valor neutro de 50%.")
        with st.expander("Explicação detalhada de cada tarefa"):
            for e in explanations:
                st.markdown(f"- **{e['task_title']}** — {e['text']}")


def _plan_problems(plan: dict) -> None:
    """Resume o que não coube no plano num só aviso, com o que fazer a seguir."""
    explanations = plan["explanations"]
    late = [e for e in explanations if e["days_left"] <= 0]
    short = [e for e in explanations if e["days_left"] > 0 and e["unscheduled_minutes"] > 0]
    if not late and not short:
        if explanations:
            st.success("Todas as tarefas cabem antes dos prazos.")
        return
    if short:
        missing_total = sum(e["unscheduled_minutes"] for e in short)
        st.warning(
            f"**Não há tempo livre suficiente antes do prazo** para {len(short)} tarefa(s): "
            f"faltam {fmt_minutes(missing_total)}. Pode acrescentar períodos livres, aumentar o limite diário "
            "(passo 3) ou reduzir as estimativas das tarefas (passo 2)."
        )
    if late:
        st.error(f"{len(late)} tarefa(s) têm o prazo hoje ou já passado e não foram agendadas.")
    with st.expander("Ver as tarefas afetadas"):
        for e in short:
            st.markdown(
                f"- **{e['task_title']}** — faltam {fmt_minutes(e['unscheduled_minutes'])} "
                f"(prazo {fmt_date(e['deadline'])})"
            )
        for e in late:
            st.markdown(f"- **{e['task_title']}** — prazo {fmt_date(e['deadline'])}")
    c1, c2, _ = st.columns([1, 1, 2])
    if c1.button("Ajustar o horário"):
        go(STEP3)
    if c2.button("Rever estimativas"):
        go(STEP2)


# ---------------------------------------------------------------------------- estrutura
def sidebar(projects: list[dict], project: dict | None, progress: dict) -> None:
    with st.sidebar:
        st.markdown("## 🧭 StudyPilot")
        try:
            health = api().health()
        except ApiError as exc:
            st.error(exc.detail)
            st.caption("Arranque a API com `python iniciar_studypilot.py`.")
            st.stop()

        if projects:
            ids = [p["id"] for p in projects]
            st.selectbox(
                "Projeto",
                ids,
                format_func=lambda i: next(f"{p['title']} · {p['course_name']}" for p in projects if p["id"] == i),
                key="project_id",
            )

        st.radio("Navegação", PAGES, key="page", label_visibility="collapsed")

        if project:
            st.markdown("**Progresso**")
            plan_state = {
                None: "⬜ Plano por gerar",
                "ativo": "✅ Plano gerado",
                "desatualizado": "⚠️ Plano desatualizado",
            }[progress["plan"]]
            st.markdown(
                f"{'✅' if progress['pdf'] else '⬜'} Enunciado analisado  \n"
                f"{'✅' if progress['confirmed'] else '⬜'} Entregáveis confirmados "
                f"({progress['confirmed']}/{progress['deliverables']})  \n"
                f"{'✅' if progress['free'] else '⬜'} Horário com tempo livre  \n"
                f"{plan_state}"
            )
            target = next_step(progress)
            if st.session_state.page != target and progress["plan"] != "ativo":
                if st.button(f"Próximo passo: {target} →", width="stretch"):
                    go(target)
        st.divider()
        st.caption(f"API ligada · extrator `{health['llm_provider']}`")
        st.caption("Progresso das tarefas, replaneamento, exportação .ics e eliminação de dados: Sprint 3.")


def main() -> None:
    st.session_state.setdefault("page", HOME)
    if "nav_target" in st.session_state:
        st.session_state.page = st.session_state.pop("nav_target")
    if "pending_project_id" in st.session_state:
        st.session_state.project_id = st.session_state.pop("pending_project_id")

    projects = load_projects()
    project = current_project(projects)
    progress = project_progress(project)
    sidebar(projects, project, progress)

    show_flash()
    page = st.session_state.page
    if page == HOME:
        page_home(projects, progress)
    elif page == DAY:
        page_day()
    elif page == STEP1:
        page_upload(project)
    elif page == STEP2:
        page_review(project)
    elif page == STEP3:
        page_availability()
    else:
        page_plan(project, progress)


main()
