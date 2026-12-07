"""Model routing: fit the machine, not the wish.

The arithmetic here is the one in ``docs/HARDWARE_REQUIREMENTS.md``: a 4-bit
model needs about 0.6 GB per billion parameters for weights, plus 2 GB for the
runtime, the KV cache and the application. A model that does not fit is refused
*before* it is loaded, and the refusal names the numbers.
"""

from __future__ import annotations

from dataclasses import dataclass

from .hardware import HardwareProfile

GB_PER_BILLION_PARAMS_Q4 = 0.6
RUNTIME_OVERHEAD_GB = 2.0
# Leave headroom: filling RAM to the last megabyte makes a machine swap.
SAFETY_MARGIN = 0.9


@dataclass(frozen=True)
class ModelManifest:
    name: str
    parameter_billions: float
    context_tokens: int = 4096
    quantisation: str = "q4_k_m"

    @property
    def required_ram_gb(self) -> float:
        return round(
            self.parameter_billions * GB_PER_BILLION_PARAMS_Q4 + RUNTIME_OVERHEAD_GB, 1
        )

    def as_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "parameter_billions": self.parameter_billions,
            "context_tokens": self.context_tokens,
            "quantisation": self.quantisation,
            "required_ram_gb": self.required_ram_gb,
        }


class ModelTooLargeError(RuntimeError):
    """No model in the list fits this machine."""


def choose_model(
    manifests: list[ModelManifest], hardware: HardwareProfile
) -> ModelManifest:
    """The largest model that fits, or a refusal that names the hardware."""
    budget = hardware.available_ram_gb * SAFETY_MARGIN
    fitting = [m for m in manifests if m.required_ram_gb <= budget]
    if not fitting:
        smallest = min(manifests, key=lambda m: m.required_ram_gb) if manifests else None
        need = smallest.required_ram_gb if smallest else 0
        raise ModelTooLargeError(
            "No configured model fits this machine: "
            f"{hardware.available_ram_gb:.1f} GB of RAM is available, and the "
            f"smallest model needs {need} GB. Use a smaller model or add RAM."
        )
    return max(fitting, key=lambda m: m.parameter_billions)
