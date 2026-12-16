from shared_ui import create_studio_config

config = create_studio_config(
    app_name="legacy_app",
    frontend_port=8502,
    backend_port=8503,
)
