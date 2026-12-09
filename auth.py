"""Login / registration using streamlit-authenticator.

- Accounts live in auth_config.yaml (passwords are stored hashed, never plain text).
  The file is created on first run with a random cookie-signing key. Keep it private.
- require_login() shows Log in / Register tabs and stops the script until the user
  is logged in, then returns the internal user_id used for ALL stored data.
"""

import secrets
from pathlib import Path

import streamlit as st
import streamlit_authenticator as stauth
import yaml

import bill_store as store

CONFIG_PATH = Path(__file__).resolve().parent / "auth_config.yaml"


def _load_config() -> dict:
    if not CONFIG_PATH.exists():
        config = {
            "cookie": {
                "name": "ke_bill_bot_auth",
                "key": secrets.token_hex(32),  # signs the login cookie
                "expiry_days": 7,
            },
            "credentials": {"usernames": {}},
        }
        CONFIG_PATH.write_text(yaml.safe_dump(config), encoding="utf-8")
        try:
            CONFIG_PATH.chmod(0o600)
        except OSError:
            pass
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def _clear_app_state() -> None:
    """On logout, drop per-user UI state so nothing carries over to the next login."""
    for key in list(st.session_state.keys()):
        if key == "last_upload" or key.startswith(("selected_bill_", "uploader_")):
            del st.session_state[key]


def require_login() -> str:
    config = _load_config()
    cookie = config["cookie"]
    # Passing the file path lets the library save new registrations to it.
    authenticator = stauth.Authenticate(
        str(CONFIG_PATH),
        cookie["name"],
        cookie["key"],
        cookie["expiry_days"],
    )

    if not st.session_state.get("authentication_status"):
        tab_login, tab_register = st.tabs(["Log in", "Register"])

        with tab_login:
            authenticator.login(location="main", max_login_attempts=5)
            if st.session_state.get("authentication_status") is False:
                st.error("Username or password is incorrect.")
            else:
                st.caption("Log in to upload and chat about your bills.")

        with tab_register:
            try:
                email, username, _name = authenticator.register_user(
                    location="main",
                    captcha=False,
                    password_hint=False,
                    key="register_user",
                )
                if email:
                    st.success("Account created. Open the Log in tab to sign in.")
            except (
                Exception
            ) as e:  # library raises for weak password, duplicate user...
                st.error(str(e))

        if st.session_state.get("authentication_status"):
            st.rerun()  # logged in just now: redraw without the login tabs
        st.stop()

    username = st.session_state["username"]
    with st.sidebar:
        st.write(f"Logged in as **{st.session_state.get('name') or username}**")
        authenticator.logout(
            "Log out", "sidebar", callback=lambda _: _clear_app_state()
        )

    # Internal id derived from the exact authenticated username (see bill_store).
    return store.make_user_id(username)
