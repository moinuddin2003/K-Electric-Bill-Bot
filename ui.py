"""Look and feel: one stylesheet plus a few small HTML helpers.

Colours come from .streamlit/config.toml (light and dark themes). The CSS here only
adds layout and polish, using neutral translucent greys so it works in both themes.
"""

from html import escape

import streamlit as st

_CSS = """
<style>
/* ---------- page chrome ---------- */
#MainMenu, footer,
[data-testid="stDecoration"], [data-testid="stStatusWidget"],
[data-testid="stToolbarActions"], [data-testid="stMainMenu"], .stDeployButton {
    display: none !important;
}
header[data-testid="stHeader"] { background: transparent; }
.block-container { max-width: 50rem; padding-top: 3.2rem; padding-bottom: 7rem; }

/* ---------- sidebar ---------- */
[data-testid="stSidebar"] { border-right: 1px solid rgba(128,128,128,.18); }
[data-testid="stSidebarHeader"] { height:1.2rem; min-height:0; padding:0; }
[data-testid="stSidebarUserContent"] { padding-top: .2rem; }
.app-brand { display:flex; align-items:center; gap:.65rem; font-weight:700;
             font-size:1.05rem; padding:.15rem .25rem .9rem; }
.app-logo { width:2rem; height:2rem; border-radius:.6rem; display:grid; place-items:center;
            color:#fff; font-size:1.05rem;
            background:linear-gradient(135deg,#2F6FED 0%,#7C5CFF 100%); }
.app-group { font-size:.7rem; font-weight:600; text-transform:uppercase; letter-spacing:.07em;
             opacity:.55; padding:1rem .6rem .25rem; }
.app-empty { opacity:.55; font-size:.88rem; padding:.5rem .6rem; }

/* chat rows (ChatGPT-style list) */
[class*="st-key-app_row"] { border-radius:.7rem; margin-bottom:.1rem; }
[class*="st-key-app_row"]:hover { background:rgba(128,128,128,.12); }
[class*="st-key-app_rowactive_"] { background:rgba(47,111,237,.14); }
[class*="st-key-app_row"] [data-testid="stHorizontalBlock"] { gap:.1rem; flex-wrap:nowrap !important; }
[class*="st-key-app_row"] [data-testid="stColumn"] { min-width:0 !important; }
[class*="st-key-app_row"] button { border:0; background:transparent; box-shadow:none; }
[class*="st-key-app_row"] [data-testid="stButton"] button {
    justify-content:flex-start; text-align:left; width:100%;
    padding:.5rem .7rem; min-height:0; font-weight:400;
}
[class*="st-key-app_row"] [data-testid="stTooltipHoverTarget"] { justify-content:flex-start !important; }
[class*="st-key-app_row"] [data-testid^="stBaseButton"] > div { width:100%; justify-content:flex-start; }
[class*="st-key-app_row"] [data-testid="stButton"] [data-testid="stMarkdownContainer"] {
    width:100%; text-align:left; overflow:hidden;
}
[class*="st-key-app_row"] [data-testid="stButton"] button p {
    overflow:hidden; text-overflow:ellipsis; white-space:nowrap; text-align:left; width:100%;
}
[class*="st-key-app_rowactive_"] [data-testid="stButton"] button { font-weight:600; }
/* the "..." menu appears on hover (always visible on touch screens) */
[class*="st-key-app_row"] [data-testid="stPopover"] { opacity:0; transition:opacity .12s; }
[class*="st-key-app_row"]:hover [data-testid="stPopover"],
[class*="st-key-app_row"] [data-testid="stPopover"]:focus-within { opacity:1; }
@media (hover: none) { [class*="st-key-app_row"] [data-testid="stPopover"] { opacity:1; } }

/* menu items inside popovers: left aligned like a normal menu */
[data-testid="stPopoverBody"] [data-testid^="stBaseButton-tertiary"] { justify-content:flex-start; }
[data-testid="stPopoverBody"] [data-testid^="stBaseButton-tertiary"] > div { justify-content:flex-start; }

/* ---------- top-right user menu ---------- */
.st-key-app_usermenu { position:fixed; top:.65rem; right:1.1rem; z-index:1000; width:auto; }

/* ---------- headings ---------- */
.app-hero { text-align:center; padding:2.4rem 0 1.4rem; }
.app-hero h1 { font-size:2rem; font-weight:700; margin:0 0 .45rem; padding:0; }
.app-hero p  { opacity:.65; margin:0; font-size:1rem; }
.app-hero .app-logo { width:3rem; height:3rem; border-radius:.9rem; font-size:1.5rem;
                      margin:0 auto 1rem; }
.app-header h2 { font-size:1.35rem; font-weight:650; margin:0; padding:0;
                 overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.app-header p  { opacity:.6; font-size:.85rem; margin:.15rem 0 1rem; }
.app-card-title { font-weight:600; margin-bottom:.15rem; }
.app-card-hint  { opacity:.6; font-size:.85rem; margin-bottom:.6rem; }

/* ---------- chat ---------- */
[data-testid="stChatMessage"] { background:transparent; padding:.55rem 0; }
[data-testid="stChatMessage"]:has([aria-label="Chat message from user"]) {
    background:rgba(128,128,128,.11); border-radius:1rem; padding:.7rem 1rem;
}
.st-key-app_suggestions button { height:100%; justify-content:flex-start; text-align:left;
                                 border-radius:.9rem; padding:.8rem 1rem; }

/* ---------- login ---------- */
.st-key-app_login { max-width:26rem; margin:0 auto; }

@media (max-width: 640px) {
    .block-container { padding-left:1rem; padding-right:1rem; padding-top:3.6rem; }
    .st-key-app_usermenu { right:.6rem; }
    .app-hero h1 { font-size:1.6rem; }
}
</style>
"""

_HIDE_SIDEBAR = """
<style>
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] { display:none !important; }
</style>
"""


def apply_theme() -> None:
    st.html(_CSS)


def hide_sidebar() -> None:
    st.html(_HIDE_SIDEBAR)


def brand() -> str:
    return '<div class="app-brand"><span class="app-logo">⚡</span><span>KE Bill Bot</span></div>'


def hero(title: str, subtitle: str) -> str:
    return (
        '<div class="app-hero"><div class="app-logo">⚡</div>'
        f"<h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div>"
    )


def page_header(title: str, subtitle: str) -> str:
    return f'<div class="app-header"><h2>{escape(title)}</h2><p>{escape(subtitle)}</p></div>'


def card_title(title: str, hint: str = "") -> str:
    hint_html = f'<div class="app-card-hint">{escape(hint)}</div>' if hint else ""
    return f'<div class="app-card-title">{escape(title)}</div>{hint_html}'
