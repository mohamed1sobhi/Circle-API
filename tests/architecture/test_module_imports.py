import ast
from collections.abc import Iterator
from importlib.util import resolve_name
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MODULES = ROOT / "app" / "modules"
COMPOSITION_ROOTS = ROOT / "app" / "shared" / "dependencies"

# The intra-module imports and dependency graph documented in docs/architecture.md.
LAYER_IMPORTS = {
	"api": "schemas.api_schemas",
	"clients": "schemas.public_schemas.responses",
	"public": "schemas.public_schemas.requests",
	"repositories": "models",
}
MODULE_DEPENDENCIES = {
	"users": set(),
	"admins": set(),
	"social_graph": {"users"},
	"communities": {"users"},
	"content": {"communities"},
	"notifications": {"communities", "users"},
}


def imports_in(path: Path) -> Iterator[tuple[int, str]]:
	relative_path = path.relative_to(ROOT)
	package = ".".join(relative_path.parts[:-1])
	tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(relative_path))
	for node in ast.walk(tree):
		if isinstance(node, ast.Import):
			for alias in node.names:
				yield node.lineno, alias.name
		elif isinstance(node, ast.ImportFrom):
			module = resolve_name("." * node.level + (node.module or ""), package)
			for alias in node.names:
				yield node.lineno, f"{module}.{alias.name}"


def test_module_layers_respect_import_boundaries() -> None:
	violations = []
	for path in sorted(MODULES.glob("*/*/**/*.py")):
		owner, layer, *_ = path.relative_to(MODULES).parts
		for line, name in imports_in(path):
			if name.startswith("app.modules."):
				_, _, target, *parts = name.split(".")
				target_layer = ".".join(parts)
				allowed = (layer, LAYER_IMPORTS.get(layer, layer))
				if target != owner or not any(
					target_layer == prefix or target_layer.startswith(f"{prefix}.") for prefix in allowed
				):
					violations.append(f"{path.relative_to(ROOT)}:{line} imports {name}")
			elif layer == "services" and name.split(".")[0] in {"fastapi", "pydantic", "sqlalchemy"}:
				violations.append(f"{path.relative_to(ROOT)}:{line} imports {name}")
	assert not violations, "\n".join(violations)


def test_composition_imports_follow_the_module_dependency_graph() -> None:
	violations = []
	for path in sorted((ROOT / "app").rglob("*.py")):
		for line, name in imports_in(path):
			is_provider = name.startswith("app.shared.dependencies.")
			if path.parent == COMPOSITION_ROOTS:
				owner = path.stem.removesuffix("_deps")
				if is_provider:
					target = name.split(".")[3].removesuffix("_deps")
					if target not in MODULE_DEPENDENCIES.get(owner, set()):
						violations.append(f"{path.relative_to(ROOT)}:{line} imports {name}")
				elif name.startswith("app.modules.") and name.split(".")[2] != owner:
					violations.append(f"{path.relative_to(ROOT)}:{line} imports {name}")
			elif is_provider and path != ROOT / "app" / "main.py":
				target = name.split(".")[3]
				parts = path.relative_to(ROOT).parts
				is_own_route = (
					len(parts) == 5 and parts[:2] == ("app", "modules") and parts[3] == "api"
					and path.name in {"admin_routes.py", "user_routes.py"} and target == f"{parts[2]}_deps"
				)
				if not is_own_route:
					violations.append(f"{path.relative_to(ROOT)}:{line} imports {name}")
	assert not violations, "\n".join(violations)
