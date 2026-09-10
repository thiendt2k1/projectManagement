# Backward-compat shim: tasks blueprint split by responsibility.
from backend.routes.tasks_crud import tasks_bp  # noqa: F401
from backend.routes.tasks_files import tasks_files_bp  # noqa: F401
from backend.routes.tasks_comments import tasks_comments_bp  # noqa: F401
from backend.routes.tasks_integrations import tasks_integrations_bp  # noqa: F401
