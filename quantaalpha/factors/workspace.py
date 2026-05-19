"""
QuantaAlpha custom workspace.

Overrides rdagent QlibFBWorkspace: project-level factor_template overrides default YAML;
base files (read_exp_res.py, etc.) still from rdagent; init empty git repo in workspace to suppress qlib recorder git output.
"""

import os
import subprocess
from pathlib import Path

import pandas as pd
from rdagent.scenarios.qlib.experiment.workspace import QlibFBWorkspace as _RdagentQlibFBWorkspace
from rdagent.log import rdagent_logger as logger

_CUSTOM_TEMPLATE_DIR = Path(__file__).resolve().parent / "factor_template"


def _venv_env() -> dict:
    """Return os.environ with venv bin prepended to PATH."""
    python_bin = os.environ.get("FACTOR_CoSTEER_PYTHON_BIN", "")
    env = os.environ.copy()
    if python_bin:
        venv_bin = str(Path(python_bin).parent)
        env["PATH"] = venv_bin + os.pathsep + env.get("PATH", "")
    return env


class QlibFBWorkspace(_RdagentQlibFBWorkspace):
    """
    Override rdagent QlibFBWorkspace: inject project factor_template/ YAML over defaults;
    init empty git repo in workspace to avoid qlib recorder git help output.
    """

    def __init__(self, template_folder_path: Path, *args, **kwargs) -> None:
        super().__init__(template_folder_path, *args, **kwargs)
        if _CUSTOM_TEMPLATE_DIR.exists():
            self.inject_code_from_folder(_CUSTOM_TEMPLATE_DIR)
            logger.info(f"Overrode rdagent default config with project template: {_CUSTOM_TEMPLATE_DIR}")

    def before_execute(self) -> None:
        """Init empty git repo in workspace to suppress qlib recorder git warnings."""
        super().before_execute()
        git_dir = self.workspace_path / ".git"
        if not git_dir.exists():
            try:
                subprocess.run(
                    ["git", "init"],
                    cwd=str(self.workspace_path),
                    capture_output=True,
                    timeout=5,
                )
            except Exception:
                pass

    def execute(self, qlib_config_name: str = "conf.yaml", run_env: dict = {}, *args, **kwargs):
        """Run qrun and read_exp_res.py directly using the venv, bypassing rdagent's conda/docker."""
        env = _venv_env()
        env.update(run_env)
        ws = str(self.workspace_path)

        qrun_result = subprocess.run(
            ["qrun", qlib_config_name],
            cwd=ws,
            env=env,
            capture_output=True,
            text=True,
            timeout=3600,
        )
        execute_qlib_log = qrun_result.stdout + qrun_result.stderr
        logger.info(execute_qlib_log[:2000])

        subprocess.run(
            ["python", "read_exp_res.py"],
            cwd=ws,
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )

        ret_pkl = self.workspace_path / "ret.pkl"
        qlib_res_csv = self.workspace_path / "qlib_res.csv"

        if not ret_pkl.exists():
            logger.error("No result file found.")
            return None, execute_qlib_log

        if qlib_res_csv.exists():
            return pd.read_csv(qlib_res_csv, index_col=0).iloc[:, 0], execute_qlib_log

        logger.error(f"File {qlib_res_csv} does not exist.")
        return None, execute_qlib_log
