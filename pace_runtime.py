"""Start PACE from a dedicated Python virtual environment."""
import sys

LAUNCH = "Run pace_runtime.py with the dedicated environment's Python and -I -S -B."
if __name__ == "__main__" and not (sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode):
    raise SystemExit(LAUNCH)

import base64
import hashlib
import importlib
from importlib import machinery, metadata, util
import os
from pathlib import Path
import re
import sysconfig

ROOT = Path(__file__).resolve().parent
CERTIFI_MINIMUM = (2026, 10, 18)
DEPENDENCIES = {
    "certifi": "certifi",
    "dotenv": "python-dotenv",
    "httpx": "httpx",
    "openai": "openai",
    "telegram": "python-telegram-bot",
}
APP_MODULES = (
    "security", "config", "memory_service", "notion_service",
    "calculator_service", "ai_service", "bot",
)
_ready = False


def require_safe_runtime():
    if not _ready:
        raise RuntimeError(LAUNCH)


def _site_packages(executable):
    executable = Path(executable).absolute()
    environment = executable.parent.parent.resolve()
    if executable.is_relative_to(ROOT) or executable.resolve().is_relative_to(ROOT) or environment.is_relative_to(ROOT):
        raise RuntimeError("The environment and interpreter must be outside the PACE repository.")
    config = environment / "pyvenv.cfg"
    if not config.is_file() or config.is_symlink():
        raise RuntimeError("A dedicated Python virtual environment is required.")
    settings = {}
    for line in config.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep:
            settings[key.strip().lower()] = value.strip()
    if settings.get("include-system-site-packages", "").lower() != "false":
        raise RuntimeError("System site-packages must be disabled.")

    site = Path(sysconfig.get_path("purelib", vars={"base": str(environment), "platbase": str(environment)}))
    site = site.absolute()
    if not site.is_dir() or site.resolve() != site or not site.is_relative_to(environment):
        raise RuntimeError("The environment must own its site-packages directory.")
    for directory, subdirs, files in os.walk(site):
        for name in subdirs + files:
            path = Path(directory) / name
            if path.is_symlink() or path.is_junction():
                raise RuntimeError("Linked entries in runtime site-packages are unsupported.")
    return site


def _stdlib_path():
    base = Path(sys.base_prefix).resolve()
    exec_base = Path(sys.base_exec_prefix).resolve()
    standard = Path(sysconfig.get_path("stdlib", vars={"base": str(base), "platbase": str(exec_base)})).resolve()
    version = sys.version_info
    allowed = {standard, (standard / "lib-dynload").resolve()}
    for prefix in (base, exec_base):
        allowed.add((prefix / "DLLs").resolve())
        for directory in (prefix, prefix / sys.platlibdir):
            allowed.add((directory / f"python{version.major}{version.minor}.zip").resolve())

    clean = []
    for entry in sys.path:
        path = Path(entry).resolve()
        if not entry or path.is_relative_to(ROOT) or path not in allowed | {base, exec_base}:
            raise RuntimeError("Unexpected Python import search path.")
        if path in allowed:
            clean.append(str(path))
    if str(standard) not in clean:
        raise RuntimeError("The trusted Python standard library could not be located.")
    return clean


def _distribution_file(distribution, relative, site):
    entry = next((file for file in distribution.files or () if file.as_posix() == relative), None)
    if entry is None or entry.hash is None:
        raise RuntimeError(f"Missing installation record for {relative}.")
    path = Path(distribution.locate_file(entry)).resolve()
    if not path.is_relative_to(site) or not path.is_file():
        raise RuntimeError(f"Dependency file is outside the environment: {relative}.")
    digest = hashlib.new(entry.hash.mode, path.read_bytes()).digest()
    if base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii") != entry.hash.value:
        raise RuntimeError(f"Installation record does not match {relative}.")
    return path


def _check_certifi_version(version):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version) or tuple(map(int, version.split("."))) < CERTIFI_MINIMUM:
        raise RuntimeError("Install certifi >= 2026.10.18 in the dedicated environment.")


def _check_import(module, expected, search_path):
    if module in sys.modules:
        raise RuntimeError(f"{module} loaded before runtime validation.")
    spec = machinery.PathFinder.find_spec(module, search_path)
    if not isinstance(getattr(spec, "loader", None), machinery.SourceFileLoader) or Path(spec.origin).resolve() != expected:
        raise RuntimeError(f"Unexpected import origin for {module}.")


def _check_origins(site):
    origins = {}
    for module, name in DEPENDENCIES.items():
        distributions = list(metadata.distributions(name=name, path=[str(site)]))
        if len(distributions) != 1:
            raise RuntimeError(f"Expected exactly one installation of {name}.")
        distribution = distributions[0]
        if module == "certifi":
            _check_certifi_version(distribution.version)
        expected = _distribution_file(distribution, f"{module}/__init__.py", site)
        _check_import(module, expected, sys.path)
        origins[module] = expected
    return origins


def _load_app_module(name):
    # The repository is excluded from sys.path. Load only these explicit sources.
    path = ROOT / f"{name}.py"
    if path.resolve() != path or name in sys.modules:
        raise RuntimeError(f"Unexpected application module origin for {name}.")
    spec = util.spec_from_file_location(name, path)
    module = util.module_from_spec(spec)
    sys.modules[name] = module
    exec(compile(path.read_bytes(), str(path), "exec"), module.__dict__)
    return module


def launch():
    global _ready
    if not (sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode):
        raise RuntimeError(LAUNCH)
    if sys.version_info < (3, 12):
        raise RuntimeError("PACE requires Python 3.12 or a newer supported release.")
    site = _site_packages(sys.executable)
    sys.path[:] = [*_stdlib_path(), str(site)]
    origins = _check_origins(site)
    distribution, = metadata.distributions(name="certifi", path=[str(site)])
    certifi_core = _distribution_file(distribution, "certifi/core.py", site)
    bundle = _distribution_file(distribution, "certifi/cacert.pem", site)
    _check_import("certifi.core", certifi_core, [str(origins["certifi"].parent)])
    certifi = importlib.import_module("certifi")
    _check_certifi_version(certifi.__version__)
    if (certifi.__version__ != distribution.version
            or Path(certifi.__file__).resolve() != origins["certifi"]
            or Path(sys.modules["certifi.core"].__file__).resolve() != certifi_core
            or Path(certifi.where()).resolve() != bundle):
        raise RuntimeError("Loaded certifi does not match its verified installation.")

    # TLS clients must use the patched bundle rather than an ambient override.
    os.environ["SSL_CERT_FILE"] = str(bundle)
    os.environ.pop("SSL_CERT_DIR", None)
    sys.modules["pace_runtime"] = sys.modules[__name__]
    _ready = True
    try:
        for name in APP_MODULES:
            _load_app_module(name)
        for name, origin in origins.items():
            if Path(sys.modules[name].__file__).resolve() != origin:
                raise RuntimeError(f"Loaded {name} from an unexpected path.")
        sys.modules["bot"].main()
    finally:
        _ready = False


if __name__ == "__main__":
    try:
        launch()
    except (RuntimeError, OSError) as exc:
        raise SystemExit(f"PACE startup blocked: {exc}") from None
