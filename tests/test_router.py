import pytest

from penguin.model import ModelManifest, choose_model
from penguin.model.hardware import HardwareProfile
from penguin.model.router import ModelTooLargeError


def hardware(ram: float) -> HardwareProfile:
    return HardwareProfile(
        cpu_count=4, total_ram_gb=ram, available_ram_gb=ram, gpu_present=False, platform="linux"
    )


MODELS = [
    ModelManifest("tiny", 0.5),
    ModelManifest("small", 3.0),
    ModelManifest("medium", 8.0),
]


def test_the_largest_model_that_fits_is_chosen():
    # 5 GB gives a 4.5 GB budget: the 3B model (3.8 GB) fits, the 8B (6.8) does not.
    assert choose_model(MODELS, hardware(5)).name == "small"


def test_a_bigger_machine_gets_a_bigger_model():
    assert choose_model(MODELS, hardware(32)).name == "medium"


def test_too_little_ram_is_refused_with_the_numbers():
    with pytest.raises(ModelTooLargeError) as error:
        choose_model(MODELS, hardware(2))
    message = str(error.value)
    assert "2.0 GB of RAM is available" in message
    assert "needs 2.3 GB" in message


def test_required_ram_follows_the_documented_arithmetic():
    assert ModelManifest("x", 7).required_ram_gb == 6.2
