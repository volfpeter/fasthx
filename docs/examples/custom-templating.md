# Custom Templating

If you're not into Jinja templating, the `hx()` and `page()` decorators give you all the flexibility you need: you can integrate any HTML rendering or templating engine into `fasthx` simply by implementing the `RenderFunction` protocol. Similarly to the Jinja case, `hx()` only triggers HTML rendering for HTMX requests, while `page()` unconditionally renders HTML. See the example code below:

```python
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Request
from fasthx import hx, page

# Create the app.
app = FastAPI()

# Create a dependency to see that its return value is available in the render function.
def get_random_number() -> int:
    return 4  # Chosen by fair dice roll.

DependsRandomNumber = Annotated[int, Depends(get_random_number)]

# Create the render methods: they must always have these three arguments.
# If you're using static type checkers, the type hint of `result` must match
# the return type annotation of the route on which this render method is used.
def render_index(result: Any, *, context: dict[str, Any], request: Request) -> str:
    return "<h1>Hello FastHX</h1>"

def render_user_list(result: list[dict[str, str]], *, context: dict[str, Any], request: Request) -> str:
    # The value of the `DependsRandomNumber` dependency is accessible with the same name as in the route.
    random_number = context["random_number"]
    lucky_number = f"<h1>{random_number}</h1>"
    users = "".join(("<ul>", *(f"<li>{u['name']}</li>" for u in result), "</ul>"))
    return f"{lucky_number}\n{users}"

@app.get("/")
@page(render_index)  # type: ignore[arg-type]
def index() -> None:
    ...

@app.get("/htmx-or-data")
@hx(render_user_list)  # type: ignore[arg-type]
def htmx_or_data(random_number: DependsRandomNumber) -> list[dict[str, str]]:
    return [{"name": "Joe"}]

@app.get("/htmx-only")
@hx(render_user_list, no_data=True)  # type: ignore[arg-type]
async def htmx_only(random_number: DependsRandomNumber) -> list[dict[str, str]]:
    return [{"name": "Joe"}]
```

## Return a status link for a report

When a report takes longer than a request, return `202 Accepted` and the URL where the client can check it. A FastAPI dependency can set both the status and the `Location` header. With `@hx`, an HTMX request gets a fragment and an ordinary request gets JSON. Both keep the dependency's response metadata.

The [forecast example](https://github.com/volfpeter/fasthx/blob/main/examples/custom-rendering/report_app.py) takes two functions from your app. `submit` saves a request and `read` checks it. The pending fragment contains a button with `hx-get`, so checking progress never repeats the POST. A `Location` header on a 202 response doesn't redirect the browser.

### Try it across a restart

For a local job, use the Python and SQLite forecast from Primitive's examples. This exercise uses one synthetic shop and HTTPX's in-process ASGI transport. It starts no listener. Use Python 3.11+, Git and uv. From the FastHX repository root, run the following in Bash or Zsh to create a temporary project. Setup downloads the pinned example and its dependencies.

```sh
example="$PWD/examples/custom-rendering/report_app.py"
workdir=$(mktemp -d) && cd "$workdir" &&
uvx --isolated --from 'git+https://github.com/primitivesystemsdev/examples.git@c31cb0210b67c2500e6a71ce2573a148209163d5#subdirectory=python' primitive-forecast-init report-demo &&
cp "$example" report-demo/ &&
cd report-demo && pwd
```

Save this as `check.py`. Only the `submit` command can request a job. The scaffold also prints instructions for running an API server. Skip that step here.

```python
import asyncio
from argparse import ArgumentParser
from contextlib import closing
from pathlib import Path

from httpx import ASGITransport, AsyncClient
from first_worker import local
from forecasts import connect, refresh, start
from report_app import create_app

parser = ArgumentParser()
parser.add_argument("action", choices=["submit", "work", "read"])
action = parser.parse_args().action

database = Path("first-worker.sqlite")
if not database.exists():
    local.init(database)
job = local.LocalJob(database)
with closing(connect(database)) as db:
    revision = db.execute("SELECT revision FROM stock WHERE owner=1 AND item=1").fetchone()[0]


def submit():
    with closing(connect(database)) as db:
        return start(db, job, 1, revision, retry_unconfirmed=False)


def read():
    with closing(connect(database)) as db:
        return refresh(db, job, 1, revision)


async def check():
    transport = ASGITransport(app=create_app(submit, read))
    async with AsyncClient(transport=transport, base_url="http://test", trust_env=False) as client:
        method = "POST" if action == "submit" else "GET"
        reply = await client.request(method, "/forecast", headers={"HX-Request": "true"})
        reply.raise_for_status()
        print(reply.status_code, reply.headers.get("Location", ""), reply.text)
        status = await client.get(reply.headers.get("Location", "/forecast"))
        print(status.raise_for_status().json())


if action == "work":
    local.work(database, revision)
else:
    asyncio.run(check())
```

Run each step in a separate Python process.

```sh
check_forecast() {
    uv run --with fasthx==3.2.4 --with httpx==0.29.0 python check.py "$@"
}
check_forecast submit
check_forecast work
check_forecast read
```

The first process prints `202 /forecast` with a **Check forecast** button, then the pending JSON. The worker simulates 100,000 months while the app is stopped. The last process reads the saved report and prints `Stockouts in 49415 of 100000 months.` Try `check_forecast read` again. Neither of its GET requests submits a job.

This example is for a single local user. In a shared app, authorize both operations for the current user and bind the status URL to that user's report.
