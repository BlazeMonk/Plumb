"""Pre-start capability negotiation for extensible executor requests."""

from dataclasses import dataclass

from plumb.contracts.executor import CapabilityRequest


@dataclass(frozen=True, slots=True)
class CapabilityNegotiation:
    missing_features: tuple[str, ...] = ()
    unsupported_parameters: tuple[str, ...] = ()
    transport_mismatch: bool = False
    profile_mismatch: bool = False

    @property
    def supported(self) -> bool:
        return not (self.missing_features or self.unsupported_parameters
                    or self.transport_mismatch or self.profile_mismatch)

    def diagnostics(self) -> dict:
        return {
            'missing_features': list(self.missing_features),
            'unsupported_parameters': list(self.unsupported_parameters),
            'transport_mismatch': self.transport_mismatch,
            'profile_mismatch': self.profile_mismatch,
        }


def negotiate(request: CapabilityRequest | None, receipt: dict) -> CapabilityNegotiation:
    """Compare a requested feature set with the observed receipt, before startup."""
    if request is None:
        return CapabilityNegotiation()
    observed_features = _names(receipt.get('features', ()))
    observed_parameters = _names(receipt.get('parameters', ()))
    required = set(request.features.required)
    missing = tuple(sorted(required - observed_features))
    unsupported = tuple(sorted(set(name for name, _ in request.features.parameters)
                               - observed_parameters))
    return CapabilityNegotiation(
        missing_features=missing,
        unsupported_parameters=unsupported,
        transport_mismatch=(request.transport is not None
                            and request.transport != receipt.get('transport')),
        profile_mismatch=(request.profile is not None
                          and request.profile != receipt.get('profile')),
    )


def _names(value) -> set[str]:
    if isinstance(value, dict):
        return {str(name) for name, enabled in value.items() if enabled is not False}
    return {str(name) for name in value if isinstance(name, str)}
