import reflex as rx
from reflex.plugins.sitemap import SitemapPlugin

config = rx.Config(
    app_name="retail_app",
    frontend_port=8505,
    backend_port=8506,
    disable_plugins=[SitemapPlugin],
)
