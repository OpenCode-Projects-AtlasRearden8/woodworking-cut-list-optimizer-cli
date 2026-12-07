"""woodcut: local cut-list optimizer for hobby woodworkers."""

__version__ = "1.1.0"

from .models import Board, Part, Project, ValidationError, load_project, project_from_mapping
from .optimizer import OptimizationResult, optimize

__all__ = [
    "Board",
    "OptimizationResult",
    "Part",
    "Project",
    "ValidationError",
    "__version__",
    "load_project",
    "optimize",
    "project_from_mapping",
]
