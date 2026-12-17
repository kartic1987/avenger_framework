"""Shared theme synchronization and Reflex app/config helpers."""

from pathlib import Path
import reflex as rx
from reflex.plugins.sitemap import SitemapPlugin

SHARED_THEME_CSS = Path(__file__).resolve().parent / "theme" / "framework.css"


def sync_shared_theme(studio_root: str | Path) -> str:
    """Copy the shared framework CSS into `<studio_root>/assets/theme.css` only if changed."""
    assets_dir = Path(studio_root).resolve() / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    target_css = assets_dir / "theme.css"
    src_bytes = SHARED_THEME_CSS.read_bytes()
    if not target_css.is_file() or target_css.read_bytes() != src_bytes:
        target_css.write_bytes(src_bytes)
    return "/theme.css"


def default_reflex_theme(
    accent_color: str = "blue",
    gray_color: str = "slate",
    radius: str = "small",
    scaling: str = "90%",
) -> rx.Component:
    """Standard light Radix theme matched with the pastel-frosted stylesheet."""
    return rx.theme(
        appearance="light",
        accent_color=accent_color,
        gray_color=gray_color,
        radius=radius,
        scaling=scaling,
    )


def create_studio_config(
    app_name: str,
    frontend_port: int,
    backend_port: int,
    accent_color: str = "blue",
) -> rx.Config:
    """Create a standard `rx.Config` for any studio plugin."""
    return rx.Config(
        app_name=app_name,
        frontend_port=frontend_port,
        backend_port=backend_port,
        plugins=[
            rx.plugins.RadixThemesPlugin(theme=default_reflex_theme(accent_color=accent_color)),
        ],
        disable_plugins=[SitemapPlugin],
    )


def create_studio_app(
    studio_root: str | Path,
    extra_stylesheets: list[str] | None = None,
) -> rx.App:
    """Instantiate a themed `rx.App` linked to the synchronized framework stylesheet."""
    theme_url = sync_shared_theme(studio_root)
    sheets = [theme_url]
    if extra_stylesheets:
        sheets.extend(extra_stylesheets)
    return rx.App(stylesheets=sheets)
