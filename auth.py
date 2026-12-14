"""Login / registration using streamlit-authenticator.

- Accounts live in auth_config.yaml (passwords are stored hashed, never plain text).
  The file is created on first run with a random cookie-signing key. Keep it private.
- require_login() shows a Log in / Register page and stops the script until the user
  is logged in. Then it draws the account menu (top right, with Log out) and returns
  the internal user_id used for ALL stored data.
"""

import secrets
import time
from pathlib import Path

import streamlit as st
import streamlit_authenticator as stauth
import yaml
from streamlit_authenticator.utilities import exceptions as st_exceptions

import bill_store as store
import ui

CONFIG_PATH = Path(__file__).resolve().parent / "auth_config.yaml"

# The library sets / deletes its login cookie with a small browser component. That
# component only runs if the page stays alive for a moment, so we wait before rerunning.
COOKIE_SETTLE_SECONDS = 1.0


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
    """On logout, drop all per-user UI state (every app key starts with "app_")."""
    for key in list(st.session_state.keys()):
        if key.startswith("app_"):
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
        ui.hide_sidebar()
        with st.container(key="app_login"):
            panel_col, form_col = st.columns([1.1, 1], gap="large")
            panel_col.html(ui.login_panel())
            with form_col:
                tab_login, tab_register = st.tabs(["Log in", "Create account"])

                with tab_login:
                    authenticator.login(
                        location="main",
                        max_login_attempts=5,
                        fields={"Form name": "Welcome back", "Login": "Log in"},
                    )
                    if st.session_state.get("authentication_status") is False:
                        st.error("Username or password is incorrect.")

                with tab_register:
                    try:
                        email, username, _name = authenticator.register_user(
                            location="main",
                            captcha=False,
                            password_hint=False,
                            key="register_user",
                            fields={"Form name": "Create your account"},
                        )
                        if email:
                            st.success(
                                "Account created. Open the Log in tab to sign in."
                            )
                    except (
                        st_exceptions.RegisterError
                    ) as e:  # weak password, duplicate user...
                        st.error(str(e))

        if st.session_state.get("authentication_status"):
            with st.spinner("Signing you in..."):
                time.sleep(
                    COOKIE_SETTLE_SECONDS
                )  # lets the browser store the login cookie
            st.rerun()  # logged in just now: redraw without the login page
        st.stop()

    username = st.session_state["username"]
    display_name = st.session_state.get("name") or username

    # Account menu, pinned to the top-right corner (see .st-key-app_usermenu in ui.py)
    with (
        st.container(key="app_usermenu"),
        st.popover(display_name, icon=":material/account_circle:"),
    ):
        st.markdown(f"**{display_name}**")
        st.caption(f"@{username}")
        st.segmented_control(
            "Theme",
            ["Auto", "Light", "Dark"],
            default="Auto",
            key="app_theme",
            label_visibility="collapsed",
            width="stretch",
        )
        authenticator.logout(
            "Log out",
            "main",
            key="app_logout",
            use_container_width=True,
            callback=lambda _: _clear_app_state(),
        )
    if not st.session_state.get("authentication_status"):
        _clear_app_state()
        with st.spinner("Logging out..."):
            time.sleep(
                COOKIE_SETTLE_SECONDS
            )  # lets the browser delete the login cookie
        st.rerun()  # the Log out button was just pressed

    # Internal id derived from the exact authenticated username (see bill_store).
    return store.make_user_id(username)
