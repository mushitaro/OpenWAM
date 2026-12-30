"""Offline replay of a zero-initial-state Turner bench boundary at the trumpet lips.

Order: round inlet, mouths 1..6. A positive mouth flow enters the box.
The inlet volume source equals 2*A*p_incident/(rho*c), in parallel with A/(rho*c).
The upstream duct is included in the response. The six trumpet bores are external.
"""
import numpy as np
from scipy.signal import fftconvolve


PORTS = ("inlet", *(f"mouth{i}" for i in range(1, 7)))


def convolve_flows(kernel, flows):
    flows = np.asarray(flows, dtype=float)
    if (flows.ndim != 2 or flows.shape[1] != 7 or len(flows) == 0 or
            kernel.ndim != 3 or kernel.shape[1:] != (7,7) or len(kernel) == 0 or
            not np.isfinite(flows).all() or not np.isfinite(kernel).all()):
        raise ValueError("Expected finite flows [sample, port] and kernel [lag, receiver, source]")
    pressure = np.zeros_like(flows)
    for source in range(7):
        if np.any(flows[:, source]):
            pressure += fftconvolve(flows[:, source, None],kernel[:, :, source],
                                    mode="full",axes=0)[:len(flows)]
    return pressure


def replay_boundary(path, time_s, flows_m3s):
    """Pa relative to rest, sampled AFTER each input interval (first time = dt).

    Reject unverified histories beyond the FIR duration. Long periodic engine
    use needs an independently validated tail or a stable state-space boundary.
    """
    time = np.asarray(time_s, dtype=float)
    with np.load(path, allow_pickle=False) as pack:
        dt = float(pack["dt_s"])
        kernel = pack["kernel"]
        if tuple(pack["ports"].tolist()) != PORTS:
            raise ValueError("Port order differs from the Turner boundary")
    if (time.ndim != 1 or len(time) != len(flows_m3s) or len(time) > len(kernel)
            or not np.allclose(time, dt * np.arange(1, len(time)+1),rtol=1e-9,atol=1e-12)):
        raise ValueError("Time must start at dt and match the identified sample interval and history")
    return convolve_flows(kernel, flows_m3s)
