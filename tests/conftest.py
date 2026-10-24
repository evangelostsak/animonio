from hypothesis import HealthCheck, settings

# Exception: mutmut reruns tests in one process, a false differing_executors alarm.
settings.register_profile("mutation", suppress_health_check=[HealthCheck.differing_executors])
