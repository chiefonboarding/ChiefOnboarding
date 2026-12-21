"""Container entrypoint for the ChiefOnboarding web process.

Replaces the `bash -c "..."` chain previously used in supervisord.conf so the
application can run inside a shell-less distroless container.
"""

import os
import sys

import django
from django.core.management import call_command
from django.db import connections
from gunicorn.app.wsgiapp import run as run_gunicorn


def main() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "back.settings")
    django.setup()

    call_command("createcachetable")
    call_command("migrate", interactive=False)
    connections.close_all()

    sys.argv = [
        "gunicorn",
        "--worker-tmp-dir",
        # trunk-ignore(bandit/B108): Gunicorn recommends /dev/shm for heartbeats.
        "/dev/shm",
        "--access-logfile",
        "-",
        "back.wsgi",
        "-b",
        "0.0.0.0:8000",
    ]
    run_gunicorn()


if __name__ == "__main__":
    main()
