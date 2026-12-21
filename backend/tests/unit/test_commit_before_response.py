"""Unit: every request's database work is committed before the response is sent (REQ-REL-003, REQ-AGT-010).

FastAPI runs the teardown of a `yield` dependency after the response has gone out unless the dependency is
declared with scope="function". Our session dependencies commit in that teardown, so without it a page that
reloads right after a POST can read the state from before the write (seen as a flaky "Roll back" button)."""

import inspect

from fastapi.routing import APIRoute

from app.api import (
    agency,
    auth,
    demo,
    discovery,
    geo,
    insights,
    learning,
    network,
    personal,
    platform,
    settings,
    social,
)

ROUTERS = (auth.router, personal.router, personal.public, agency.router, settings.router, platform.router,
           insights.router, demo.router, learning.router, social.router, discovery.router, geo.router, network.router)


def _generator_deps(dependant, path=()):
    for d in dependant.dependencies:
        if inspect.isgeneratorfunction(d.call) or inspect.isasyncgenfunction(d.call):
            yield d
        yield from _generator_deps(d)


def test_session_dependencies_commit_before_the_response():
    routes = [r for router in ROUTERS for r in router.routes if isinstance(r, APIRoute)]
    late = [f"{sorted(r.methods)} {r.path} -> {d.call.__name__}"
            for r in routes for d in _generator_deps(r.dependant) if getattr(d, "scope", None) != "function"]
    assert routes, "no routes found"
    assert late == [], "declare these with Depends(..., scope=\"function\"):\n" + "\n".join(late)


def test_the_check_sees_the_session_dependencies():
    seen = {d.call.__name__ for router in ROUTERS for r in router.routes if isinstance(r, APIRoute)
            for d in _generator_deps(r.dependant)}
    assert {"personal_db", "staff_db", "admin_db"} <= seen
