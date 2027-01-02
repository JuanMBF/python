"""The panel's forms keep what the user typed when something is rejected, and are emptied on success.

Also covers what the user sees when the session expires while using the panel.
"""

import importlib
from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

DASHBOARD = Path(__file__).resolve().parent.parent / "dashboard"
LONG_TEXT = "La impresora del segundo piso muestra 'atasco de papel' y no hay ninguna hoja trabada."


class FakeApi:
    """Stands in for HelpDeskClient: rejects every write while `error` is set."""

    def __init__(self) -> None:
        self.error: Exception | None = None
        self.calls: list[dict] = []

    def _write(self, **payload) -> dict:
        if self.error:
            raise self.error
        self.calls.append(payload)
        return {"id": 7, "due_at": "2026-10-09T12:00:00+00:00", **payload}

    create_ticket = create_user = _write

    def add_comment(self, ticket_id: int, body: str, is_internal: bool) -> dict:
        return self._write(ticket_id=ticket_id, body=body, is_internal=is_internal)

    def list_users(self) -> list[dict]:
        created_at = "2026-10-08T12:00:00+00:00"
        user = {"id": 1, "full_name": "Ada Admin", "email": "ada@example.com", "role": "admin"}
        return [user | {"is_active": True, "created_at": created_at}]


@pytest.fixture
def panel(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    # The dashboard runs as a Streamlit script: its modules are imported by bare name.
    monkeypatch.syspath_prepend(str(DASHBOARD))
    api = FakeApi()
    monkeypatch.setattr(importlib.import_module("ui"), "client", lambda: api)
    rejected = importlib.import_module("api_client").ApiError(422, "Rechazado por la API")
    return SimpleNamespace(api=api, rejected=rejected)


def _new_ticket() -> None:
    from views import new_ticket

    new_ticket.render()


def _users() -> None:
    from views import users

    users.render()


def _conversation() -> None:
    from views import tickets

    tickets._conversation({"id": 7, "status": "open", "comments": []}, staff=False)


def _field(widgets, label: str):
    return next(widget for widget in widgets if widget.label == label)


def _submit(app: AppTest, label: str) -> None:
    _field(app.button, label).click()
    app.run()
    assert not app.exception


def test_new_ticket_keeps_the_text_until_the_ticket_is_created(panel) -> None:
    app = AppTest.from_function(_new_ticket).run()
    _field(app.text_input, "Asunto").input("La impresora no imprime")
    _field(app.text_area, "Descripción").input(LONG_TEXT)

    _submit(app, "Crear ticket")  # no category chosen: the whole description was lost
    assert [warning.value for warning in app.warning] == ["Elegí una categoría."]
    assert _field(app.text_input, "Asunto").value == "La impresora no imprime"
    assert _field(app.text_area, "Descripción").value == LONG_TEXT

    _field(app.selectbox, "Categoría").select("hardware")
    panel.api.error = panel.rejected
    _submit(app, "Crear ticket")
    assert [error.value for error in app.error] == ["Rechazado por la API"]
    assert _field(app.text_area, "Descripción").value == LONG_TEXT

    panel.api.error = None
    _submit(app, "Crear ticket")
    assert [call["description"] for call in panel.api.calls] == [LONG_TEXT]
    assert "#7" in app.success[0].value
    assert _field(app.text_input, "Asunto").value == ""
    assert _field(app.text_area, "Descripción").value == ""


def test_new_user_keeps_the_data_until_the_user_is_created(panel) -> None:
    app = AppTest.from_function(_users).run()
    _field(app.text_input, "Nombre completo").input("Ana Pérez")
    _field(app.text_input, "Email").input("ana@example.com")

    panel.api.error = panel.rejected
    _submit(app, "Crear usuario")
    assert _field(app.text_input, "Nombre completo").value == "Ana Pérez"
    assert _field(app.text_input, "Email").value == "ana@example.com"

    panel.api.error = None
    _submit(app, "Crear usuario")
    assert [call["email"] for call in panel.api.calls] == ["ana@example.com"]
    assert _field(app.text_input, "Nombre completo").value == ""
    assert _field(app.text_input, "Email").value == ""


def test_expired_session_goes_back_to_the_login_with_an_explanation(panel) -> None:
    # The warning was drawn right before st.rerun(), which discards it: the login appeared for no reason.
    def expired(days: int) -> dict:
        raise importlib.import_module("api_client").ApiError(401, "Credenciales inválidas o sesión expirada")

    panel.api.stats = expired
    app = AppTest.from_file(str(DASHBOARD / "app.py"))
    app.session_state["token"] = "expired"
    app.session_state["user"] = {"full_name": "Ada Admin", "email": "ada@example.com", "role": "admin"}

    app.run()

    assert not app.exception
    assert "token" not in app.session_state
    assert [field.label for field in app.text_input] == ["Email", "Contraseña"]
    assert [warning.value for warning in app.warning] == ["Tu sesión expiró. Volvé a iniciar sesión."]

    app.run()
    assert not app.warning  # only once: it is no longer news on the next interaction


def test_comment_keeps_the_text_until_it_is_sent(panel) -> None:
    app = AppTest.from_function(_conversation).run()
    _field(app.text_area, "Nuevo mensaje").input(LONG_TEXT)

    panel.api.error = panel.rejected
    _submit(app, "Enviar")
    assert _field(app.text_area, "Nuevo mensaje").value == LONG_TEXT

    panel.api.error = None
    _submit(app, "Enviar")
    assert [call["body"] for call in panel.api.calls] == [LONG_TEXT]
    assert _field(app.text_area, "Nuevo mensaje").value == ""
