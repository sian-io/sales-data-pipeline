import os
import subprocess

from pipeline.config import PipelineConfig


def run_dbt(args: list[str], config: PipelineConfig | None = None) -> None:
    """Execute dbt in its isolated venv with writable target and log paths."""
    cfg = config or PipelineConfig.from_env()
    cmd = [
        cfg.dbt_bin,
        *args,
        "--project-dir",
        cfg.dbt_project_dir,
        "--profiles-dir",
        cfg.dbt_profiles_dir,
    ]
    env = os.environ.copy()
    env["DBT_TARGET_PATH"] = cfg.dbt_target_path
    env["DBT_LOG_PATH"] = cfg.dbt_log_path
    env["DBT_SEND_ANONYMOUS_USAGE_STATS"] = "false"
    subprocess.run(cmd, env=env, check=True)
