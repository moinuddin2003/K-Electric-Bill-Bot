"""Login / registration flow tests. Run:  pytest -q test_auth_flow.py"""

import yaml
import pytest
import streamlit_authenticator as stauth
from streamlit.testing.v1 import AppTest

import auth
import bill_store as store

PASSWORD = "Passw0rd!x"


def app():
    import streamlit as st
    from auth import require_login

    uid = require_login()
    st.write("UID=" + uid)


@pytest.fixture
def config_path(tmp_path, monkeypatch):
    path = tmp_path / "auth_config.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "cookie": {"name": "t", "key": "k" * 32, "expiry_days": 1},
                "credentials": {
                    "usernames": {
                        "alice": {
                            "email": "a@x.com",
                            "first_name": "Alice",
                            "last_name": "A",
                            "password": stauth.Hasher.hash(PASSWORD),
                            "roles": None,
                            "logged_in": False,
                        }
                    }
                },
            }
        )
    )
    monkeypatch.setattr(auth, "CONFIG_PATH", path)
    return path


def run_app():
    return AppTest.from_function(app, default_timeout=30).run()


def test_not_logged_in_shows_login_and_no_user_id(config_path):
    at = run_app()
    assert not at.exception
    assert [t.label for t in at.tabs] == ["Log in", "Create account"]
    assert not any("UID=" in m.value for m in at.markdown)


def test_wrong_password_rejected(config_path):
    at = run_app()
    at.text_input[0].set_value("alice")
    at.text_input[1].set_value("wrong-password")
    at.button[0].click().run()
    assert not any("UID=" in m.value for m in at.markdown)
    assert at.session_state["authentication_status"] is False


def test_login_gives_hashed_user_id(config_path):
    at = run_app()
    at.text_input[0].set_value("alice")
    at.text_input[1].set_value(PASSWORD)
    at.button[0].click().run()
    assert not at.exception
    assert any(m.value == "UID=" + store.make_user_id("alice") for m in at.markdown)


def test_register_stores_hashed_password(config_path):
    at = run_app()
    # Register form fields, in page order after the 2 login inputs
    at.text_input[2].set_value("Bob")  # First name
    at.text_input[3].set_value("bob@x.com")  # Email
    at.text_input[4].set_value("Builder")  # Last name
    at.text_input[5].set_value("bob")  # Username
    at.text_input[6].set_value(PASSWORD)  # Password
    at.text_input[7].set_value(PASSWORD)  # Repeat password
    at.button[1].click().run()
    saved = yaml.safe_load(config_path.read_text())["credentials"]["usernames"]
    assert "bob" in saved
    assert saved["bob"]["password"] != PASSWORD and saved["bob"]["password"].startswith(
        "$2"
    )
