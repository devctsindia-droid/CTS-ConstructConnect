from main import app, conn, role, BASE
from fastapi.responses import FileResponse
from estates import install

def homepage():
    return FileResponse(BASE/"static"/"green.html", headers={"Cache-Control":"no-store"})

old_routes = list(app.router.routes)
app.router.routes.clear()
app.get("/", include_in_schema=False)(homepage)
app.get("/estates", include_in_schema=False)(homepage)
install(app, conn, role)
app.router.routes.extend(old_routes)
