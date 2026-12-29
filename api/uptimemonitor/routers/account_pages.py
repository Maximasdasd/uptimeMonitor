from fastapi import APIRouter
from fastapi.responses import HTMLResponse

pages = APIRouter(include_in_schema=False)


@pages.get("/verify-email")
async def verify_page() -> HTMLResponse:
    return HTMLResponse(
        """<!doctype html>
<html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Подтвердить почту · UptimeMonitor</title>
<style>
body {font:17px system-ui;max-width:28rem;margin:10vh auto;padding:1rem;color:#182843}
button {display:block;box-sizing:border-box;width:100%;padding:.8rem;margin:.5rem 0 1rem;font:inherit}
button {border:0;border-radius:6px;color:white;background:#2355a8;cursor:pointer}
</style>
<main><strong>UptimeMonitor</strong><h1>Подтвердить почту</h1>
<form method="post"><button>Подтвердить почту</button></form>
<p role="status"></p></main>
<script>
const token = new URLSearchParams(location.hash.slice(1)).get("token");
history.replaceState(null, "", location.pathname);
const form = document.querySelector("form");
const statusLine = document.querySelector("[role=status]");
if (!token) {
    form.hidden = true;
    statusLine.textContent = "Открой ссылку из письма.";
}
form.onsubmit = async event => {
    event.preventDefault();
    const button = form.querySelector("button");
    button.disabled = true;
    try {
        const response = await fetch("/api/v1/auth/verify-email", {
            method: "POST", headers: {"Content-Type":"application/json"},
            body: JSON.stringify({token}), credentials:"omit"
        });
        if (response.ok) {
            form.reset();
            form.hidden = true;
            statusLine.textContent = "Почта подтверждена.";
        } else {
            statusLine.textContent = (await response.json()).error.message;
        }
    } catch {
        statusLine.textContent = "Ошибка соединения. Повтори попытку.";
    } finally {
        button.disabled = false;
    }
};
</script></html>""",
        headers={
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store",
            "X-Robots-Tag": "noindex",
            "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; form-action 'none'",
        },
    )
