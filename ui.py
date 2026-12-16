"""Look and feel: one stylesheet plus a few small HTML helpers.

The font (Plus Jakarta Sans) and the base colours come from .streamlit/config.toml.
This file adds the layout and finish: the colour variables below, the sidebar, the chat
bubbles, the login panel. Light and dark follow the browser's setting.

The only decorative idea is the meter-dial mark (see dial()). It is the logo, the
assistant's avatar colour scheme and the large faint shape on the login panel.
"""
import math
from html import escape
from urllib.parse import quote

import streamlit as st


def _dial_svg(tile: bool) -> str:
    """The logo: a meter dial with a needle, drawn as SVG text (no image file)."""
    cx = cy = 20
    ticks = "".join(
        f'<line x1="{cx + 8.6 * math.cos(math.radians(a)):.2f}" y1="{cy + 8.6 * math.sin(math.radians(a)):.2f}" '
        f'x2="{cx + 10.4 * math.cos(math.radians(a)):.2f}" y2="{cy + 10.4 * math.sin(math.radians(a)):.2f}"/>'
        for a in range(135, 406, 45)
    )
    tile_svg = (
        '<rect x=".5" y=".5" width="39" height="39" rx="11" fill="#12233B" stroke="#ffffff" stroke-opacity=".14"/>'
        if tile
        else ""
    )
    arc, tick, needle = ("#43C6B9", "#8FA6BC", "#F4A62A") if tile else ("#FFFFFF",) * 3
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40">'
        f"{tile_svg}"
        f'<path d="M11.16 28.84A12.5 12.5 0 1 1 28.84 28.84" fill="none" stroke="{arc}" '
        'stroke-width="2.6" stroke-linecap="round"/>'
        f'<g stroke="{tick}" stroke-width="1.3" stroke-linecap="round">{ticks}</g>'
        f'<line x1="20" y1="20" x2="25.8" y2="13.1" stroke="{needle}" stroke-width="2.6" stroke-linecap="round"/>'
        f'<circle cx="20" cy="20" r="2.7" fill="{needle}"/>'
        "</svg>"
    )


_DOC_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/>'
    '<path d="M14 3v5h5M9 13h6M9 17h6"/></svg>'
)


def _uri(svg: str) -> str:
    # st.html strips inline <svg>, but CSS images survive, so every picture is a CSS background.
    return "url(\"data:image/svg+xml;utf8," + quote(svg) + "\")"


_CSS = """
<style>
:root {
    --ink:#12233B; --muted:#5B6B7F; --teal:#0A7C78; --teal-strong:#08655F; --wash:#E6F3F1;
    --amber:#F4A62A; --line:#E1E6EC; --surface:#FFFFFF; --paper:#F4F6F8; --side:#EDF1F5;
    --bubble:#0A7C78; --bubble-ink:#FFFFFF; --panel:#12233B; --panel-ink:#E8F0F8;
    --panel-muted:#9DB2C7; --shadow:0 1px 2px rgba(18,35,59,.06), 0 10px 28px rgba(18,35,59,.07);
    --radius:16px;
}
@media (prefers-color-scheme: dark) {
    :root {
        --ink:#E7EEF6; --muted:#93A4B8; --teal:#43C6B9; --teal-strong:#6AD7CC; --wash:rgba(67,198,185,.10);
        --amber:#F6B74A; --line:#223245; --surface:#121E2C; --paper:#0B131D; --side:#0E1824;
        --bubble:#1B756F; --bubble-ink:#F4FBFA; --panel:#12304A; --panel-ink:#E8F0F8;
        --panel-muted:#A5BBD0; --shadow:0 1px 2px rgba(0,0,0,.35), 0 10px 28px rgba(0,0,0,.30);
    }
}

/* ---------- page chrome ---------- */
#MainMenu, footer,
[data-testid="stDecoration"], [data-testid="stStatusWidget"],
[data-testid="stToolbarActions"], [data-testid="stMainMenu"], .stDeployButton {
    display: none !important;
}
header[data-testid="stHeader"] { background: transparent; }
.block-container { max-width: 50rem; padding-top: 3.4rem; padding-bottom: 7rem; }
h1, h2, h3 { letter-spacing: -0.02em; }
:focus-visible { outline: 2px solid var(--teal); outline-offset: 2px; }

/* the logo (CSS image: inline SVG is stripped by st.html) */
.app-dial { display:inline-block; flex:none; width:34px; height:34px;
            background:/*DIAL_TILE*/ center/contain no-repeat; }
.app-dial-bare { background-image:/*DIAL_BARE*/; }

/* ---------- sidebar ---------- */
[data-testid="stSidebar"] { background: var(--side); border-right: 1px solid var(--line); }
[data-testid="stSidebarHeader"] { height:1.2rem; min-height:0; padding:0; }
[data-testid="stSidebarUserContent"] { padding-top:.2rem; }
.app-brand { display:flex; align-items:center; gap:.7rem; font-weight:700; font-size:1.08rem;
             letter-spacing:-0.01em; padding:.15rem .2rem 1rem; color:var(--ink); }
.app-brand small { display:block; font-size:.72rem; font-weight:500; color:var(--muted);
                   letter-spacing:0; margin-top:.05rem; }
.app-group { font-size:.78rem; font-weight:600; color:var(--muted); padding:1.1rem .7rem .3rem; }
.app-empty { color:var(--muted); font-size:.88rem; padding:.6rem .7rem; }

.st-key-app_new_chat button { font-weight:600; box-shadow:0 1px 2px rgba(10,124,120,.25); }
[data-testid="stSidebar"] [data-testid="stTextInput"] input { border-radius:12px; font-size:.9rem; }

/* chat rows (ChatGPT-style list) */
[class*="st-key-app_row"] { border-radius:12px; margin-bottom:.12rem; position:relative;
                            transition:background .12s, box-shadow .12s; }
[class*="st-key-app_row"]:hover { background:color-mix(in srgb, var(--ink) 7%, transparent); }
[class*="st-key-app_rowactive_"], [class*="st-key-app_rowactive_"]:hover {
    background:var(--surface); box-shadow:var(--shadow); }
[class*="st-key-app_rowactive_"]::before { content:""; position:absolute; left:0; top:22%; bottom:22%;
    width:3px; border-radius:3px; background:var(--amber); }
[class*="st-key-app_row"] [data-testid="stHorizontalBlock"] { gap:.1rem; flex-wrap:nowrap !important; }
[class*="st-key-app_row"] [data-testid="stColumn"] { min-width:0 !important; }
[class*="st-key-app_row"] button { border:0; background:transparent; box-shadow:none; }
[class*="st-key-app_row"] [data-testid="stButton"] button {
    justify-content:flex-start; text-align:left; width:100%;
    padding:.55rem .8rem; min-height:0; font-weight:500; font-size:.92rem;
}
[class*="st-key-app_row"] [data-testid="stTooltipHoverTarget"] { justify-content:flex-start !important; }
[class*="st-key-app_row"] [data-testid^="stBaseButton"] > div { width:100%; justify-content:flex-start; }
[class*="st-key-app_row"] [data-testid="stButton"] [data-testid="stMarkdownContainer"] {
    width:100%; text-align:left; overflow:hidden;
}
[class*="st-key-app_row"] [data-testid="stButton"] button p {
    overflow:hidden; text-overflow:ellipsis; white-space:nowrap; text-align:left; width:100%;
}
[class*="st-key-app_rowactive_"] [data-testid="stButton"] button { font-weight:650; }
/* the "..." menu appears on hover (always visible on touch screens) */
[class*="st-key-app_row"] [data-testid="stPopover"] { opacity:0; transition:opacity .12s; }
[class*="st-key-app_row"]:hover [data-testid="stPopover"],
[class*="st-key-app_row"] [data-testid="stPopover"]:focus-within { opacity:1; }
@media (hover: none) { [class*="st-key-app_row"] [data-testid="stPopover"] { opacity:1; } }

/* menu items inside popovers: left aligned like a normal menu */
[data-testid="stPopoverBody"] [data-testid^="stBaseButton-tertiary"] { justify-content:flex-start; }
[data-testid="stPopoverBody"] [data-testid^="stBaseButton-tertiary"] > div { justify-content:flex-start; }

/* ---------- top-right account menu ---------- */
.st-key-app_usermenu { position:fixed; top:.7rem; right:1.1rem; z-index:1000; width:auto; }
.st-key-app_usermenu button { border-radius:999px; background:var(--surface); border:1px solid var(--line);
                              box-shadow:0 1px 2px rgba(18,35,59,.06); font-weight:600; font-size:.88rem; }
.st-key-app_usermenu button:hover { border-color:var(--teal); }

/* ---------- headings and cards ---------- */
.app-hero { padding:1.6rem 0 1.6rem; }
.app-hero .hi { color:var(--teal); font-weight:650; font-size:.98rem; margin:0 0 .45rem; }
.app-hero h1 { font-size:2.15rem; line-height:1.15; font-weight:750; margin:0 0 .6rem; padding:0;
               max-width:30rem; color:var(--ink); }
.app-hero p { color:var(--muted); margin:0; font-size:1.02rem; max-width:34rem; line-height:1.55; }

.app-header { padding:.2rem 0 1.1rem; }
.app-header h2 { font-size:1.45rem; font-weight:720; margin:0 0 .55rem; padding:0; color:var(--ink);
                 overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.app-chip { display:inline-flex; align-items:center; gap:.4rem; max-width:100%; font-size:.8rem;
            font-weight:550; color:var(--muted); background:var(--wash); border-radius:999px;
            padding:.28rem .7rem .28rem .55rem; }
.app-chip i { flex:none; width:14px; height:14px; background:var(--teal);
              -webkit-mask:/*DOC*/ center/contain no-repeat; mask:/*DOC*/ center/contain no-repeat; }
.app-chip span { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }

.app-card-title { font-weight:680; font-size:1.02rem; margin-bottom:.15rem; color:var(--ink); }
.app-card-hint  { color:var(--muted); font-size:.86rem; margin-bottom:.7rem; }

[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"] > .stElementContainer .app-card-title) {
    border-radius:var(--radius); border-color:var(--line); background:var(--surface); box-shadow:var(--shadow);
}

/* upload: a real drop zone */
[data-testid="stFileUploaderDropzone"] {
    flex-direction:column; align-items:center; text-align:center; gap:.7rem; padding:1.7rem 1rem;
    border:1.6px dashed color-mix(in srgb, var(--teal) 55%, transparent); border-radius:14px;
    background:var(--wash); transition:border-color .12s, background .12s;
}
[data-testid="stFileUploaderDropzone"]:hover { border-color:var(--teal); }
[data-testid="stFileUploaderDropzoneInstructions"] { flex-direction:column; align-items:center; gap:.2rem; }
[data-testid="stFileUploaderDropzone"] button { border-radius:999px; font-weight:600; padding:.45rem 1.3rem; }

/* example questions on the home screen */
.app-examples { margin:1.6rem 0 0; }
.app-examples h3 { font-size:.95rem; font-weight:650; color:var(--ink); margin:0 0 .6rem; padding:0; }
.app-examples ul { list-style:none; margin:0; padding:0; display:flex; flex-wrap:wrap; gap:.55rem; }
.app-examples li { border:1px solid var(--line); border-radius:999px; padding:.4rem .9rem; font-size:.88rem;
                   color:var(--muted); background:var(--surface); }

/* ---------- chat ---------- */
[data-testid="stChatMessage"] { background:transparent; padding:.6rem 0; gap:.85rem; }
[data-testid="stChatMessage"] p, [data-testid="stChatMessage"] li { line-height:1.6; font-variant-numeric:tabular-nums; }
[data-testid="stChatMessage"] strong { font-weight:700; color:var(--ink); }
[data-testid="stChatMessage"] ul, [data-testid="stChatMessage"] ol { margin:.35rem 0 .1rem; }
/* the assistant's avatar: a navy disc with an amber spark, like the dial */
[data-testid="stChatMessage"]:has([aria-label="Chat message from assistant"]) [data-testid="stChatMessageAvatarCustom"] {
    background:var(--panel) !important; color:var(--amber) !important; border-radius:50% !important;
    width:2.1rem; height:2.1rem; flex:none; display:grid; place-items:center;
    box-shadow:0 0 0 1px rgba(255,255,255,.08);
}
[data-testid="stChatMessage"]:has([aria-label="Chat message from assistant"]) [data-testid="stChatMessageAvatarCustom"] * {
    color:var(--amber) !important; }
/* the user's messages: a right-aligned bubble, no avatar */
[data-testid="stChatMessage"]:has([aria-label="Chat message from user"]) {
    flex-direction:row-reverse; justify-content:flex-start; }
[data-testid="stChatMessage"]:has([aria-label="Chat message from user"]) [data-testid^="stChatMessageAvatar"] {
    display:none !important; }
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] {
    flex:0 1 auto; max-width:82%; margin:0 0 0 auto !important; background:var(--bubble); color:var(--bubble-ink);
    border-radius:18px 18px 5px 18px; padding:.65rem 1.05rem;
}
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] p,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] strong {
    color:var(--bubble-ink); }

.st-key-app_suggestions button { height:100%; justify-content:flex-start; text-align:left; font-weight:550;
    border-radius:14px; padding:.85rem 1.05rem; border:1px solid var(--line); background:var(--surface);
    box-shadow:0 1px 2px rgba(18,35,59,.04); transition:border-color .12s, background .12s, transform .12s; }
.st-key-app_suggestions button:hover { border-color:var(--teal); background:var(--wash); }
.st-key-app_suggestions button span[data-testid="stIconMaterial"] { color:var(--teal); }

[data-testid="stChatInput"] { border-radius:18px; border:1px solid var(--line); background:var(--surface);
                              box-shadow:var(--shadow); }
/* Use the outer rounded border as the single focus indicator. */
[data-testid="stChatInput"]:focus-within {
    border-color:var(--teal) !important;
    box-shadow:var(--shadow), 0 0 0 1px var(--teal);
}
/* The global :focus-visible rule must not draw a second rectangle
   around the textarea inside the chat composer. */
[data-testid="stChatInput"] textarea,
[data-testid="stChatInput"] textarea:focus-visible {
    outline:none !important;
    border:none !important;
    box-shadow:none !important;
}
[data-testid="stChatInput"] [data-baseweb="textarea"],
[data-testid="stChatInput"] [data-baseweb="base-input"] {
    border-color:transparent !important;
    box-shadow:none !important;
}
[data-testid="stBottom"] > div { background:transparent; }

/* ---------- login ---------- */
.block-container:has(.st-key-app_login) { max-width:62rem; padding-top:max(2.5rem, 9vh); }
.app-panel { position:relative; overflow:hidden; background:var(--panel); color:var(--panel-ink);
             border-radius:24px; padding:2.4rem 2.2rem 2.2rem; min-height:31rem;
             display:flex; flex-direction:column; }
.app-panel .app-dial-big { position:absolute; right:-7rem; bottom:-7rem; opacity:.09; pointer-events:none; }
.app-panel .app-dial-bare { width:300px; height:300px; }
.app-panel .app-brand { color:var(--panel-ink); padding-bottom:0; }
.app-panel h1 { color:#fff; font-size:2.05rem; line-height:1.14; font-weight:750; margin:2.6rem 0 .8rem;
                padding:0; max-width:21rem; }
.app-panel p { color:var(--panel-muted); margin:0; line-height:1.55; max-width:23rem; font-size:.98rem; }
.app-panel ul { list-style:none; margin:1.7rem 0 0; padding:0; display:grid; gap:.7rem; position:relative; }
.app-panel li { display:flex; align-items:center; gap:.65rem; font-size:.93rem; color:var(--panel-ink); }
.app-panel li::before { content:""; width:.55rem; height:.55rem; border-radius:50%; background:var(--amber);
                        flex:none; }
.st-key-app_login [data-testid="stTabs"] { max-width:27rem; margin:0 auto; padding-top:.6rem; }
.st-key-app_login [data-testid="stForm"] { border-radius:var(--radius); border-color:var(--line);
                                           background:var(--surface); box-shadow:var(--shadow); padding:1.5rem 1.4rem; }
.st-key-app_login [data-testid="stElementContainer"]:has([data-testid="stFormSubmitButton"]),
.st-key-app_login [data-testid="stFormSubmitButton"],
.st-key-app_login [data-testid="stFormSubmitButton"] > div { width:100% !important; }
.st-key-app_login [data-testid="stFormSubmitButton"] button { width:100%; font-weight:650; border-radius:12px;
    background:var(--teal); border-color:var(--teal); color:#fff; padding:.6rem 1rem; }
.st-key-app_login [data-testid="stFormSubmitButton"] button:hover { background:var(--teal-strong); border-color:var(--teal-strong); color:#fff; }
.st-key-app_login [data-testid="stFormSubmitButton"] button p { color:inherit; }

@media (max-width: 640px) {
    .block-container { padding-left:1rem; padding-right:1rem; padding-top:3.6rem; }
    .st-key-app_usermenu { right:.6rem; }
    .app-hero h1 { font-size:1.65rem; }
    .app-panel { min-height:0; padding:1.6rem 1.4rem; }
    .app-panel h1 { margin-top:1.6rem; font-size:1.6rem; }
    .app-panel ul { display:none; }
    [data-testid="stChatMessageContent"][aria-label="Chat message from user"] { max-width:90%; }
}
</style>
"""

_HIDE_SIDEBAR = """
<style>
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="stExpandSidebarButton"] { display:none !important; }
</style>
"""



_LIGHT_VARS = (
    "--ink:#12233B; --muted:#5B6B7F; --teal:#0A7C78; --teal-strong:#08655F; --wash:#E6F3F1;"
    "--amber:#F4A62A; --line:#E1E6EC; --surface:#FFFFFF; --paper:#F4F6F8; --side:#EDF1F5;"
    "--bubble:#0A7C78; --bubble-ink:#FFFFFF; --panel:#12233B; --panel-ink:#E8F0F8;"
    "--panel-muted:#9DB2C7; --shadow:0 1px 2px rgba(18,35,59,.06), 0 10px 28px rgba(18,35,59,.07);"
)
_DARK_VARS = (
    "--ink:#E7EEF6; --muted:#93A4B8; --teal:#43C6B9; --teal-strong:#6AD7CC; --wash:rgba(67,198,185,.10);"
    "--amber:#F6B74A; --line:#223245; --surface:#121E2C; --paper:#0B131D; --side:#0E1824;"
    "--bubble:#1B756F; --bubble-ink:#F4FBFA; --panel:#12304A; --panel-ink:#E8F0F8;"
    "--panel-muted:#A5BBD0; --shadow:0 1px 2px rgba(0,0,0,.35), 0 10px 28px rgba(0,0,0,.30);"
)

# When the person picks Light or Dark in the account menu, these rules win over the browser
# setting. The variables restyle our own parts; the rest repaints Streamlit's built-in widgets.
_FORCE = """
<style>
:root { %(vars)s color-scheme: %(scheme)s; }
.stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"], [data-testid="stBottom"],
[data-testid="stBottom"] > div { background: %(page)s !important; color: var(--ink); }
[data-testid="stSidebar"], [data-testid="stSidebar"] > div { background: var(--side) !important; }
[data-testid="stMarkdownContainer"], [data-testid="stWidgetLabel"], [data-testid="stWidgetLabel"] p,
[data-testid="stHeading"], h1, h2, h3, h4 { color: var(--ink); }
[data-testid="stCaptionContainer"] { color: var(--muted); }
[data-baseweb="input"], [data-baseweb="base-input"], [data-baseweb="input"] input,
[data-baseweb="select"] > div, [data-baseweb="textarea"], textarea,
[data-testid="stTextInputRootElement"] { background: var(--surface) !important; color: var(--ink) !important;
    border-color: var(--line) !important; }
[data-testid="stTextInputRootElement"] input { background: transparent !important; color: var(--ink) !important; }
[data-testid="stChatInput"], [data-testid="stChatInput"] > div, [data-testid="stChatInput"] div[data-baseweb] {
    background: var(--surface) !important; color: var(--ink) !important; }
[data-testid="stChatInput"] { border-color: var(--line) !important; }
[data-testid="stChatInput"] button, [data-testid="stTextInputRootElement"] svg { color: var(--muted) !important; }
[data-testid="stChatInput"] textarea { background: transparent !important; color: var(--ink) !important; }
input::placeholder, textarea::placeholder { color: var(--muted) !important; opacity: 1 !important; }
[data-testid="stToast"], [data-testid="stToast"] > div, [data-testid="stToastContainer"] [role="alert"],
[data-testid="stToast"] * { background: var(--surface) !important; color: var(--ink) !important; }
[data-baseweb="popover"] > div, [data-baseweb="popover"] [data-testid="stPopoverBody"],
[data-baseweb="menu"], [data-baseweb="menu"] li, [role="dialog"], [role="dialog"] > div,
[data-testid="stDialog"] > div > div { background: var(--surface) !important; color: var(--ink) !important; }
button[kind="secondary"], button[kind="tertiary"], [data-testid="stBaseButton-secondary"],
[data-testid="stBaseButton-borderlessIcon"], [data-testid="stFileUploaderDropzone"] button {
    background: var(--surface); color: var(--ink); border-color: var(--line); }
[data-testid="stFileUploaderDropzone"] { background: var(--wash) !important; color: var(--ink); }
[data-testid="stFileUploaderDropzone"] small, [data-testid="stFileUploaderDropzone"] span { color: var(--muted); }
[data-testid="stTabs"] button, [data-testid="stTabs"] button p { color: var(--ink); }
[data-testid="stTabs"] button[aria-selected="true"], [data-testid="stTabs"] button[aria-selected="true"] p { color: var(--teal); }
[data-testid="stVerticalBlockBorderWrapper"], [data-testid="stVerticalBlockBorderWrapper"] > div,
[data-testid="stVerticalBlock"], [data-testid="stPopoverBody"] { border-color: var(--line) !important; }
[data-testid="stSidebar"], [data-testid="stSidebar"] > div { border-right-color: var(--line) !important; }
[data-testid="stSidebar"] > div:nth-child(2), [data-testid="stSidebar"] > div:nth-child(2)::before,
[data-testid="stSidebar"] > div:nth-child(2)::after,
[data-testid="stSidebar"] > div:nth-child(2) * { background: transparent !important; border-color: transparent !important; }
[data-testid="stBaseButton-primary"] *, button[kind="primary"] * { color: var(--bubble-ink) !important; }
[data-testid="stBaseButton-primary"], button[kind="primary"] { background: var(--bubble) !important;
    color: var(--bubble-ink) !important; border-color: var(--bubble) !important; }
button[data-variant="segmented_control"], button[data-variant="segmented_control"] p,
button[data-variant="segmented_control"] span {
    background: var(--surface) !important; color: var(--ink) !important; border-color: var(--line) !important; }
button[data-variant="segmented_control"][aria-checked="true"],
button[data-variant="segmented_control"][aria-checked="true"] p,
button[data-variant="segmented_control"][aria-checked="true"] span { background: var(--wash) !important; color: var(--teal) !important;
    border-color: var(--teal) !important; }
</style>
"""

def apply_theme(mode: str = "Auto") -> None:
    css = (
        _CSS.replace("/*DIAL_TILE*/", _uri(_dial_svg(True)))
        .replace("/*DIAL_BARE*/", _uri(_dial_svg(False)))
        .replace("/*DOC*/", _uri(_DOC_SVG))
    )
    if mode == "Dark":
        css += _FORCE % {"vars": _DARK_VARS, "scheme": "dark", "page": "#0B131D"}
    elif mode == "Light":
        css += _FORCE % {"vars": _LIGHT_VARS, "scheme": "light", "page": "#FFFFFF"}
    st.html(css)


def hide_sidebar() -> None:
    st.html(_HIDE_SIDEBAR)


def brand() -> str:
    return (
        '<div class="app-brand"><span class="app-dial"></span>'
        '<div>KE Bill Bot<small>Your bill, explained</small></div></div>'
    )


def login_panel() -> str:
    """The navy panel beside the login form."""
    return (
        '<div class="app-panel">'
        '<div class="app-dial-big"><span class="app-dial app-dial-bare"></span></div>'
        '<div class="app-brand"><span class="app-dial"></span><div>KE Bill Bot</div></div>'
        "<h1>Your electricity bill, explained.</h1>"
        "<p>Upload a K-Electric bill and ask about amounts, due dates, units and charges, "
        "in English or Roman Urdu.</p>"
        "<ul><li>Works with a PDF or a photo of the bill</li>"
        "<li>Answers come from your own bill</li>"
        "<li>Only you can see your bills</li></ul>"
        "</div>"
    )


def home_hero(first_name: str, title: str, subtitle: str) -> str:
    return (
        f'<div class="app-hero"><div class="hi">Hi {escape(first_name)}</div>'
        f"<h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div>"
    )


def page_header(title: str, filename: str) -> str:
    return (
        f'<div class="app-header"><h2>{escape(title)}</h2>'
        f'<div class="app-chip"><i></i><span>{escape(filename)}</span></div></div>'
    )


def card_title(title: str, hint: str = "") -> str:
    hint_html = f'<div class="app-card-hint">{escape(hint)}</div>' if hint else ""
    return f'<div class="app-card-title">{escape(title)}</div>{hint_html}'


def examples(title: str, questions: list[str]) -> str:
    items = "".join(f"<li>{escape(q)}</li>" for q in questions)
    return f'<div class="app-examples"><h3>{escape(title)}</h3><ul>{items}</ul></div>'