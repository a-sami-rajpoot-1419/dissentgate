from pathlib import Path

import pytest

from dissentgate.models import ModelBundle, TrainingConfig
from dissentgate.pipeline import run_synthetic
from dissentgate.recorder import Registry

CONFIG = TrainingConfig(seed=1, threads=2, trees=40, epochs=8)


@pytest.fixture(scope="session")
def trained(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, str]:
    folder = tmp_path_factory.mktemp("trained")
    registry = Registry(folder / "registry.jsonl", folder)
    return folder, run_synthetic(registry, folder, 6000, CONFIG)


@pytest.fixture(scope="session")
def bundle(trained: tuple[Path, str]) -> ModelBundle:
    return ModelBundle.load(*trained)
