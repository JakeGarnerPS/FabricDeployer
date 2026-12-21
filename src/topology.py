"""Pure config validation and topology mapping; no network access."""
from uuid import UUID
LAYERS = ("bronze", "silver", "gold")

def validate(config):
    required = ("client", "environment", "topology", "capacity_id", "workspace_prefix", "lakehouses", "notebooks")
    for key in required:
        if not config.get(key):
            raise ValueError(f"Missing configuration: {key}")
    if config["topology"] not in ("single_workspace", "layer_workspaces"):
        raise ValueError("topology must be single_workspace or layer_workspaces")
    for key in ("lakehouses", "notebooks"):
        if set(config[key]) != set(LAYERS) or any(not str(v).strip() for v in config[key].values()):
            raise ValueError(f"{key} must specify nonempty bronze, silver and gold names")
    try:
        UUID(config["capacity_id"])
    except (ValueError, TypeError, AttributeError):
        raise ValueError("capacity_id must be a valid UUID") from None
    if config.get("deploy_pipeline", True) and not config.get("pipeline_name"):
        raise ValueError("pipeline_name required when deploy_pipeline is enabled")

def workspace_names(config):
    prefix = f"{config['workspace_prefix']}_{config['environment']}"
    if config["topology"] == "single_workspace":
        return {layer: prefix for layer in LAYERS}
    return {layer: f"{prefix}_{layer}" for layer in LAYERS}
